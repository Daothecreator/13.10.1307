#!/usr/bin/env python3
"""Deterministic Self-Verifying Forensic Evidence Archive Compiler (`.zip` & `.tar.gz`).

Produces for every query:
- `evidence_archive_<query_id>_<YYYYMMDDTHHMMSSZ>.zip`
- `evidence_archive_<query_id>_<YYYYMMDDTHHMMSSZ>.tar.gz`

Containing:
- `00_symmetric_access_receipt.json`
- `01_canonical_query.json`
- `02_spatiotemporal_cylinder.json`
- `raw_captures/<connector_id>_meta.json` + `<connector_id>_raw.bin`
- `projections/normalized_observations.json` + `projections/cylinder_observations.parquet`
- `graph/{nodes.json, edges.json, multihop_paths.json, corpus_13101307_matches.json, global_archive_catalog_matches.json}`
- `analysis/{gap_analysis.json, scm_counterfactual.json, spectral_dsp.json, edge_enclave_attestation.json}`
- `hpc/sovereign_hpc_aip_manifest.json`
- `manifest.json` (Dual-Signed with `Ed25519` + `SPHINCS+-SHA3-256`, Merkle Root & inclusion proof)
- `verify_archive.py` (Zero-dependency offline cryptographic verifier)
"""

from __future__ import annotations

import datetime as dt
import gzip
import io
import json
import tarfile
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from core.crypto.bica_seal import (
    AUTHOR_DID,
    AUTHOR_EMAIL,
    AUTHOR_IDENTITY,
    BICA_VERSION,
    POLICY_ANCHOR,
    PROTOCOL_ID,
    DualSigner,
    build_merkle_proof,
    cidv1_blake2b_256,
    compute_merkle_root_from_leaves,
    merkle_leaf_hash,
    sha256_hex,
    sha3_256_hex,
)
from ingest.base_connector import RawCaptureRecord
from orchestrator.verifier_bundle import VERIFIER_SCRIPT_SOURCE, get_verifier_script_bytes


def _pretty_json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


class ArchiveBuilder:
    """Compiles deterministic content-addressed `.zip` and `.tar.gz` forensic evidence bundles."""

    def __init__(self, archives_dir: Path, signer: DualSigner):
        self.archives_dir = archives_dir
        self.archives_dir.mkdir(parents=True, exist_ok=True)
        self.signer = signer

    def build_archives(
        self,
        query_id: str,
        timestamp_utc_ns: int,
        symmetric_receipt: dict[str, Any],
        canonical_query: dict[str, Any],
        cylinder_bundle: dict[str, Any],
        raw_captures: list[RawCaptureRecord],
        normalized_observations: list[dict[str, Any]],
        parquet_bytes: bytes,
        graph_bundle: dict[str, Any],
        corpus_matches: dict[str, Any],
        gap_analysis: dict[str, Any],
        scm_counterfactual: dict[str, Any],
        spectral_dsp: dict[str, Any],
        edge_attestation: dict[str, Any],
        global_archive_matches: dict[str, Any] | None = None,
        sovereign_hpc_aip: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ts_dt = dt.datetime.fromtimestamp(timestamp_utc_ns / 1e9, tz=dt.timezone.utc)
        ts_compact = ts_dt.strftime("%Y%m%dT%H%M%SZ")
        archive_stem = f"evidence_archive_{query_id}_{ts_compact}"

        # Assemble virtual POSIX file map (excluding manifest.json & verify_archive.py)
        payload_files: dict[str, bytes] = {
            "00_symmetric_access_receipt.json": _pretty_json_bytes(symmetric_receipt),
            "01_canonical_query.json": _pretty_json_bytes(canonical_query),
            "02_spatiotemporal_cylinder.json": _pretty_json_bytes(cylinder_bundle),
            "projections/normalized_observations.json": _pretty_json_bytes(normalized_observations),
            "projections/cylinder_observations.parquet": parquet_bytes,
            "graph/nodes.json": _pretty_json_bytes(graph_bundle.get("nodes", [])),
            "graph/edges.json": _pretty_json_bytes(graph_bundle.get("edges", [])),
            "graph/multihop_paths.json": _pretty_json_bytes(graph_bundle.get("multihop_paths", [])),
            "graph/corpus_13101307_matches.json": _pretty_json_bytes(corpus_matches),
            "analysis/gap_analysis.json": _pretty_json_bytes(gap_analysis),
            "analysis/scm_counterfactual.json": _pretty_json_bytes(scm_counterfactual),
            "analysis/spectral_dsp.json": _pretty_json_bytes(spectral_dsp),
            "analysis/edge_enclave_attestation.json": _pretty_json_bytes(edge_attestation),
        }
        if global_archive_matches is not None:
            gac_serializable = {k: v for k, v in global_archive_matches.items() if k != "live_captures"}
            payload_files["graph/global_archive_catalog_matches.json"] = _pretty_json_bytes(gac_serializable)
        if sovereign_hpc_aip is not None:
            payload_files["hpc/sovereign_hpc_aip_manifest.json"] = _pretty_json_bytes(sovereign_hpc_aip)

        for cap in raw_captures:
            safe_id = "".join(ch if (ch.isalnum() or ch in ("_", "-", ".")) else "_" for ch in cap.connector_id)
            payload_files[f"raw_captures/{safe_id}_meta.json"] = _pretty_json_bytes(cap.metadata_dict())
            payload_files[f"raw_captures/{safe_id}_raw.bin"] = cap.raw_bytes

        sorted_paths = sorted(payload_files.keys())
        file_entries: list[dict[str, Any]] = []
        leaf_digests: list[bytes] = []

        for rel_path in sorted_paths:
            raw = payload_files[rel_path]
            leaf = merkle_leaf_hash(raw)
            leaf_digests.append(leaf)
            file_entries.append(
                {
                    "path": rel_path,
                    "size_bytes": len(raw),
                    "sha256": sha256_hex(raw),
                    "sha3_256": sha3_256_hex(raw),
                    "cid_blake2b": cidv1_blake2b_256(raw),
                    "merkle_leaf_sha256": leaf.hex(),
                }
            )

        merkle_root = compute_merkle_root_from_leaves(leaf_digests)
        receipt_inclusion_proof = build_merkle_proof(leaf_digests, 0)  # index 0 is 00_symmetric_access_receipt.json

        manifest_body = {
            "archive_id": archive_stem,
            "query_id": query_id,
            "created_utc": ts_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "protocol_id": PROTOCOL_ID,
            "policy_anchor": POLICY_ANCHOR,
            "bica_version": BICA_VERSION,
            "author_attribution": {
                "author": AUTHOR_IDENTITY,
                "email": AUTHOR_EMAIL,
                "did": AUTHOR_DID,
            },
            "file_count": len(file_entries),
            "merkle_root_sha256": merkle_root,
            "symmetric_receipt_merkle_proof": receipt_inclusion_proof,
            "files": file_entries,
        }
        _, dual_seal = self.signer.sign_jcs(manifest_body)
        manifest_doc = {
            "manifest_body": manifest_body,
            "dual_seal": dual_seal.to_dict(),
        }
        manifest_bytes = _pretty_json_bytes(manifest_doc)
        verifier_bytes = get_verifier_script_bytes()

        all_archive_entries: list[tuple[str, bytes, int]] = [
            (rel, payload_files[rel], 0o644) for rel in sorted_paths
        ] + [
            ("manifest.json", manifest_bytes, 0o644),
            ("verify_archive.py", verifier_bytes, 0o755),
        ]

        zip_path = self.archives_dir / f"{archive_stem}.zip"
        targz_path = self.archives_dir / f"{archive_stem}.tar.gz"
        zip_dt = (ts_dt.year, ts_dt.month, ts_dt.day, ts_dt.hour, ts_dt.minute, ts_dt.second)
        unix_mtime = int(ts_dt.timestamp())

        # 1. Write deterministic .zip archive
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for rel_path, content, mode in all_archive_entries:
                zi = zipfile.ZipInfo(filename=rel_path, date_time=zip_dt)
                zi.compress_type = zipfile.ZIP_DEFLATED
                zi.external_attr = (mode & 0xFFFF) << 16
                zf.writestr(zi, content)

        # 2. Write deterministic .tar.gz archive
        tar_buf = io.BytesIO()
        with tarfile.open(fileobj=tar_buf, mode="w") as tf:
            for rel_path, content, mode in all_archive_entries:
                ti = tarfile.TarInfo(name=f"{archive_stem}/{rel_path}")
                ti.size = len(content)
                ti.mtime = unix_mtime
                ti.mode = mode
                ti.uid = 0
                ti.gid = 0
                ti.uname = "forensic"
                ti.gname = "forensic"
                tf.addfile(ti, io.BytesIO(content))

        with open(targz_path, "wb") as raw_fp:
            with gzip.GzipFile(filename=f"{archive_stem}.tar", mode="wb", fileobj=raw_fp, mtime=unix_mtime) as gz_fp:
                gz_fp.write(tar_buf.getvalue())

        # 3. Execute embedded zero-dependency verifier against extracted temporary directory to guarantee 100% pass
        ns: dict[str, Any] = {}
        exec(compile(VERIFIER_SCRIPT_SOURCE, "verify_archive.py", "exec"), ns)
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(tmp_root)
            self_verified, self_report = ns["verify_archive_directory"](tmp_root)

        if not self_verified:
            raise RuntimeError(f"Generated forensic archive failed immediate self-verification: {self_report}")

        zip_raw = zip_path.read_bytes()
        targz_raw = targz_path.read_bytes()
        return {
            "archive_id": archive_stem,
            "zip_filename": zip_path.name,
            "zip_path": str(zip_path),
            "zip_size_bytes": len(zip_raw),
            "zip_sha256": sha256_hex(zip_raw),
            "zip_cid_blake2b": cidv1_blake2b_256(zip_raw),
            "targz_filename": targz_path.name,
            "targz_path": str(targz_path),
            "targz_size_bytes": len(targz_raw),
            "targz_sha256": sha256_hex(targz_raw),
            "targz_cid_blake2b": cidv1_blake2b_256(targz_raw),
            "merkle_root_sha256": merkle_root,
            "manifest_dual_seal": dual_seal.to_dict(),
            "self_verification_report": self_report,
        }
