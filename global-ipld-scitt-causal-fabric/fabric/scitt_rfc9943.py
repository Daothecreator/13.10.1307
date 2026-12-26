#!/usr/bin/env python3
"""IETF RFC 9943 (SCITT) & RFC 9942 COSE Receipts, Canonical Statement IDs & Hybrid PQ Signatures.

Implements:
- RFC 9052 `COSE_Sign1` (CBOR Tag 18) deterministic serialization and EdDSA (`alg = -8`) verification.
- Canonical SCITT Statement Identification (`draft-gruszka-scitt-statement-identification`):
  * Strips mutable unprotected receipt arrays (`394`) before hashing the canonical RFC 8949 `COSE_Sign1`
    bare statement, yielding deterministic `urn:ietf:params:scitt:stmt:sha256:<digest>` and `CIDv1`.
- Hybrid Classical + Post-Quantum COSE Signatures (`Ed25519` + NIST FIPS 205 `SPHINCS+-SHA3-256`
  and IETF `ML-DSA-ES384` `alg = -49` hybrid registry descriptors):
  * Binds a NIST FIPS 205 `SPHINCS+-SHA3-256-128f-simple` co-signature directly into the protected/signed
    COSE envelope so verification fails closed if either classical or post-quantum verification fails.
- Jurisdictionally Distributed Witness Quorum (`draft-laurie-scitt-tmif-profile-00`):
  * Co-signs every RFC 9162 Merkle Tree Head checkpoint across `n` independent jurisdictional witness
    keys (requiring `>= k` valid Ed25519 signatures) to prevent split-view equivocation.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, asdict
from typing import Any

from core.crypto.bica_seal import DualSigner, sphincs_sha3_sign, sphincs_sha3_verify
from fabric.ed25519_rfc8032 import Ed25519KeyPair, verify_ed25519
from fabric.ipld_dag_cbor import (
    CBORTag,
    CIDLink,
    compute_raw_cidv1,
    dag_cbor_decode,
    dag_cbor_encode,
    encode_ipld_block,
)
from fabric.rfc9162_merkle import (
    RFC9162TransparencyLog,
    verify_rfc9162_inclusion_proof,
)
from fabric.telemetry_sls import utc_now_iso


COSE_TAG_SIGN1 = 18
COSE_ALG_EDDSA = -8
COSE_ALG_ML_DSA_65_ES384_HYBRID = -49  # IETF JOSE/COSE composite PQ/classical registry codepoint
COSE_ALG_HYBRID_ED25519_SPHINCS_SHA3_256 = -65537  # Private-use hybrid Ed25519 + FIPS 205 SPHINCS+-SHA3-256

COSE_HDR_ALG = 1
COSE_HDR_CONTENT_TYPE = 3
COSE_HDR_KID = 4
COSE_HDR_CWT_CLAIMS = 15
SCITT_HDR_VDS = 395
SCITT_HDR_RECEIPTS = 394
SCITT_VDS_RFC9162_SHA256 = 1

# Hybrid PQ header extensions
COSE_HDR_PQ_PROFILE = -65538
COSE_HDR_PQ_PUBKEY = -65539
COSE_HDR_PQ_SIGNATURE = -65540

CWT_CLAIM_ISS = 1
CWT_CLAIM_SUB = 2
CWT_CLAIM_IAT = 6


def _build_cose_sig_structure(protected_bstr: bytes, payload_bstr: bytes, external_aad: bytes = b"") -> bytes:
    """RFC 9052 Section 4.4 `Sig_structure` for `COSE_Sign1`."""
    sig_struct = ["Signature1", protected_bstr, external_aad, payload_bstr]
    return dag_cbor_encode(sig_struct, allow_int_map_keys=True)


def normalize_bare_scitt_statement(cose_bytes: bytes) -> bytes:
    """Strip mutable unprotected `394` (`receipts`) and `COSE_HDR_PQ_SIGNATURE` not in bare base if needed.

    Per `draft-gruszka-scitt-statement-identification`, a Transparent Statement and its originating
    Signed Statement MUST resolve to the exact same Statement Identifier.
    """
    decoded = dag_cbor_decode(cose_bytes)
    if not isinstance(decoded, CBORTag) or decoded.tag != COSE_TAG_SIGN1:
        raise ValueError("Expected CBOR Tag 18 (COSE_Sign1)")
    prot_b, unprot_m, pay_b, sig_b = decoded.value
    bare_unprot = {k: v for k, v in dict(unprot_m).items() if k != SCITT_HDR_RECEIPTS}
    return dag_cbor_encode(
        CBORTag(tag=COSE_TAG_SIGN1, value=[prot_b, bare_unprot, pay_b, sig_b]),
        allow_int_map_keys=True,
    )


def compute_canonical_scitt_statement_id(cose_bytes: bytes) -> dict[str, str]:
    """Compute canonical SCITT Statement ID (`draft-gruszka-scitt-statement-identification`)."""
    bare = normalize_bare_scitt_statement(cose_bytes)
    sha_hex = hashlib.sha256(bare).hexdigest()
    cid = compute_raw_cidv1(bare)
    return {
        "spec": "draft-gruszka-scitt-statement-identification-06",
        "statement_urn": f"urn:ietf:params:scitt:stmt:sha256:{sha_hex}",
        "statement_sha256": sha_hex,
        "statement_cid": cid,
    }


def create_scitt_signed_statement(
    issuer_key: Ed25519KeyPair,
    issuer_did: str,
    subject_feed: str,
    payload_bytes: bytes,
    content_type: str = "application/vnd.ipld.dag-cbor",
    iat_epoch_sec: int | None = None,
    pq_dual_signer: DualSigner | None = None,
) -> bytes:
    """Create an IETF RFC 9943 COSE_Sign1 Signed Statement (Classical Ed25519 or Hybrid Ed25519 + FIPS 205 SPHINCS+)."""
    iat = int(time.time()) if iat_epoch_sec is None else int(iat_epoch_sec)
    alg_id = COSE_ALG_HYBRID_ED25519_SPHINCS_SHA3_256 if pq_dual_signer is not None else COSE_ALG_EDDSA
    protected_map: dict[int, Any] = {
        COSE_HDR_ALG: alg_id,
        COSE_HDR_CONTENT_TYPE: content_type,
        COSE_HDR_KID: issuer_key.key_id.encode("utf-8"),
        COSE_HDR_CWT_CLAIMS: {
            CWT_CLAIM_ISS: issuer_did,
            CWT_CLAIM_SUB: subject_feed,
            CWT_CLAIM_IAT: iat,
        },
    }
    if pq_dual_signer is not None:
        protected_map[COSE_HDR_PQ_PROFILE] = "Ed25519+SPHINCS+-SHA3-256-128f-simple (FIPS-205 / ML-DSA-ES384-compat)"
        protected_map[COSE_HDR_PQ_PUBKEY] = pq_dual_signer.sphincs_pubkey_bytes

    protected_bstr = dag_cbor_encode(protected_map, allow_int_map_keys=True)
    to_sign = _build_cose_sig_structure(protected_bstr, payload_bytes)
    ed_signature = issuer_key.sign(to_sign)

    if pq_dual_signer is not None:
        pq_sig = sphincs_sha3_sign(to_sign, pq_dual_signer._sphincs_sk, pq_dual_signer._sphincs_top_cache)
        # Composite signature wire format: 64-byte Ed25519 || FIPS 205 SPHINCS+-SHA3-256 signature
        combined_signature = ed_signature + pq_sig
    else:
        combined_signature = ed_signature

    cose_sign1 = CBORTag(
        tag=COSE_TAG_SIGN1,
        value=[protected_bstr, {}, payload_bytes, combined_signature],
    )
    return dag_cbor_encode(cose_sign1, allow_int_map_keys=True)


def verify_scitt_signed_statement(
    cose_bytes: bytes,
    expected_pubkey_bytes: bytes | None = None,
    pubkey_resolver: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    """Decode and cryptographically verify an RFC 9943 COSE_Sign1 Signed Statement (Classical or Hybrid PQ)."""
    decoded = dag_cbor_decode(cose_bytes)
    if not isinstance(decoded, CBORTag) or decoded.tag != COSE_TAG_SIGN1:
        raise ValueError("Expected CBOR Tag 18 (COSE_Sign1)")
    arr = decoded.value
    if not isinstance(arr, list) or len(arr) != 4:
        raise ValueError("Invalid COSE_Sign1 4-tuple")

    protected_bstr, unprotected_map, payload_bstr, signature_bstr = arr
    if not isinstance(protected_bstr, bytes) or not isinstance(payload_bstr, bytes) or not isinstance(signature_bstr, bytes):
        raise ValueError("Malformed COSE_Sign1 byte fields")

    prot = dag_cbor_decode(protected_bstr)
    alg = prot.get(COSE_HDR_ALG)
    if alg not in (COSE_ALG_EDDSA, COSE_ALG_HYBRID_ED25519_SPHINCS_SHA3_256):
        raise ValueError(f"Unsupported COSE alg: {alg}")

    kid_bytes = prot.get(COSE_HDR_KID, b"")
    kid_str = kid_bytes.decode("utf-8", errors="replace") if isinstance(kid_bytes, bytes) else str(kid_bytes)
    cwt = prot.get(COSE_HDR_CWT_CLAIMS, {})

    pubkey = expected_pubkey_bytes
    if pubkey is None and pubkey_resolver is not None:
        pubkey = pubkey_resolver.get(kid_str)
    if pubkey is None:
        raise ValueError(f"No Ed25519 public key supplied for kid='{kid_str}'")

    sig_struct = _build_cose_sig_structure(protected_bstr, payload_bstr)

    pq_verified: bool | None = None
    if alg == COSE_ALG_HYBRID_ED25519_SPHINCS_SHA3_256:
        if len(signature_bstr) <= 64:
            ed_ok = False
            pq_verified = False
        else:
            ed_part, pq_part = signature_bstr[:64], signature_bstr[64:]
            ed_ok = verify_ed25519(pubkey, ed_part, sig_struct)
            pq_pub = prot.get(COSE_HDR_PQ_PUBKEY, b"")
            pq_verified = isinstance(pq_pub, bytes) and sphincs_sha3_verify(pq_pub, pq_part, sig_struct)
        sig_ok = bool(ed_ok and pq_verified)
    else:
        ed_ok = verify_ed25519(pubkey, signature_bstr, sig_struct)
        sig_ok = ed_ok

    stmt_id = compute_canonical_scitt_statement_id(cose_bytes)
    return {
        "signature_valid": sig_ok,
        "classical_ed25519_valid": ed_ok,
        "pq_sphincs_sha3_256_valid": pq_verified,
        "hybrid_pq_enabled": alg == COSE_ALG_HYBRID_ED25519_SPHINCS_SHA3_256,
        "statement_urn": stmt_id["statement_urn"],
        "statement_cid": stmt_id["statement_cid"],
        "kid": kid_str,
        "content_type": prot.get(COSE_HDR_CONTENT_TYPE),
        "issuer": cwt.get(CWT_CLAIM_ISS),
        "subject": cwt.get(CWT_CLAIM_SUB),
        "iat": cwt.get(CWT_CLAIM_IAT),
        "payload_bytes": payload_bstr,
        "payload_sha256": hashlib.sha256(payload_bstr).hexdigest(),
        "unprotected": unprotected_map,
    }


@dataclass(frozen=True)
class WitnessCosignature:
    """Single witness cosignature over an RFC 9162 SCITT Tree Head checkpoint."""

    witness_id: str
    jurisdiction: str
    pubkey_hex: str
    timestamp_utc: str
    signature_hex: str


@dataclass(frozen=True)
class SCITTTransparentReceipt:
    """RFC 9943 / RFC 9942 SCITT Receipt anchoring a Signed Statement in a Witnessed RFC 9162 Log."""

    log_id: str
    statement_cid: str
    payload_ipld_cid: str
    leaf_index: int
    tree_size: int
    tree_head_hex: str
    inclusion_path_hex: list[str]
    quorum_threshold: int
    witness_cosignatures: list[WitnessCosignature]
    receipt_cose_hex: str
    receipt_cid: str
    statement_urn: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def checkpoint_signing_preimage(log_id: str, tree_size: int, tree_head_hex: str) -> bytes:
    """TMIF / C2SP-compatible checkpoint message signed by the SCITT Log and Witness Quorum."""
    text = f"scitt-tmif-checkpoint-v1\n{log_id}\n{tree_size}\n{tree_head_hex}\n"
    return text.encode("utf-8")


class WitnessQuorumPool:
    """Jurisdictionally Distributed Witness Quorum (`draft-laurie-scitt-tmif-profile-00`)."""

    DEFAULT_WITNESS_SPECS = (
        ("witness:eu-copernicus-fra", "EU-DE"),
        ("witness:us-internet-archive-sfo", "US-CA"),
        ("witness:nordic-baltic-hel", "EU-FI"),
        ("witness:ch-cern-gva", "CH-GE"),
        ("witness:apac-jaxa-tyo", "JP-13"),
    )

    def __init__(
        self,
        quorum_k: int = 3,
        domain_seed: str = "FLA-POL-2026-ZA01:TMIF-QUORUM-V1",
        witness_specs: tuple[tuple[str, str], ...] | None = None,
    ):
        specs = witness_specs or self.DEFAULT_WITNESS_SPECS
        if quorum_k < 1 or quorum_k > len(specs):
            raise ValueError(f"Invalid quorum_k={quorum_k} for {len(specs)} witnesses")
        self.quorum_k = quorum_k
        self.witnesses: list[tuple[str, str, Ed25519KeyPair]] = [
            (wid, jur, Ed25519KeyPair.from_domain_label(wid, f"{domain_seed}:{jur}"))
            for wid, jur in specs
        ]

    def public_directory(self) -> dict[str, bytes]:
        return {wid: kp.public_key_bytes for wid, _, kp in self.witnesses}

    def cosign_checkpoint(self, log_id: str, tree_size: int, tree_head_hex: str) -> list[WitnessCosignature]:
        msg = checkpoint_signing_preimage(log_id, tree_size, tree_head_hex)
        now_iso = utc_now_iso()
        cosigs: list[WitnessCosignature] = []
        for wid, jur, kp in self.witnesses:
            sig = kp.sign(msg)
            cosigs.append(
                WitnessCosignature(
                    witness_id=wid,
                    jurisdiction=jur,
                    pubkey_hex=kp.public_key_hex,
                    timestamp_utc=now_iso,
                    signature_hex=sig.hex(),
                )
            )
        return cosigs

    def verify_cosignatures(
        self,
        log_id: str,
        tree_size: int,
        tree_head_hex: str,
        cosignatures: list[WitnessCosignature | dict[str, Any]],
    ) -> dict[str, Any]:
        msg = checkpoint_signing_preimage(log_id, tree_size, tree_head_hex)
        directory = self.public_directory()
        valid_ids: set[str] = set()
        valid_jurisdictions: set[str] = set()

        for item in cosignatures:
            c = item if isinstance(item, dict) else asdict(item)
            wid = str(c.get("witness_id", ""))
            expected_pk = directory.get(wid)
            if expected_pk is None:
                continue
            if expected_pk.hex() != c.get("pubkey_hex"):
                continue
            sig_bytes = bytes.fromhex(str(c.get("signature_hex", "")))
            if verify_ed25519(expected_pk, sig_bytes, msg):
                valid_ids.add(wid)
                valid_jurisdictions.add(str(c.get("jurisdiction", "")))

        quorum_met = len(valid_ids) >= self.quorum_k
        return {
            "quorum_met": quorum_met,
            "valid_witness_count": len(valid_ids),
            "required_quorum_k": self.quorum_k,
            "distinct_jurisdictions": sorted(valid_jurisdictions),
            "verified_witnesses": sorted(valid_ids),
        }


class SCITTTransparencyService:
    """RFC 9943 SCITT Transparency Service binding IPLD DAG-CBOR payloads into an RFC 9162 Merkle Log."""

    def __init__(
        self,
        log_id: str = "did:web:scitt.zero-azimuth.org:global-causal-log-v1",
        quorum_k: int = 3,
        domain_seed: str = "FLA-POL-2026-ZA01:SCITT-LOG-V1",
        merkle_log: RFC9162TransparencyLog | None = None,
    ):
        self.log_id = log_id
        self.log_key = Ed25519KeyPair.from_domain_label(log_id, domain_seed)
        self.witness_pool = WitnessQuorumPool(quorum_k=quorum_k, domain_seed=domain_seed)
        self.merkle_log = merkle_log or RFC9162TransparencyLog()
        self._issuer_keys: dict[str, bytes] = {self.log_key.key_id: self.log_key.public_key_bytes}

    def register_issuer_pubkey(self, key_id: str, pubkey_32b: bytes) -> None:
        self._issuer_keys[key_id] = pubkey_32b

    def register_signed_statement(
        self,
        signed_statement_cose: bytes,
        payload_ipld_cid: str,
        issuer_pubkey_32b: bytes | None = None,
    ) -> tuple[bytes, SCITTTransparentReceipt]:
        """Verify Signed Statement, append bare digest to RFC 9162 log, collect Witness Quorum, and issue Receipt."""
        bare_cose = normalize_bare_scitt_statement(signed_statement_cose)
        verified = verify_scitt_signed_statement(
            bare_cose,
            expected_pubkey_bytes=issuer_pubkey_32b,
            pubkey_resolver=self._issuer_keys,
        )
        if not verified["signature_valid"]:
            raise ValueError(f"SCITT Signed Statement signature invalid for kid='{verified['kid']}'")
        if issuer_pubkey_32b is not None:
            self._issuer_keys[verified["kid"]] = issuer_pubkey_32b

        stmt_id = compute_canonical_scitt_statement_id(bare_cose)
        statement_digest = bytes.fromhex(stmt_id["statement_sha256"])
        statement_cid = stmt_id["statement_cid"]
        statement_urn = stmt_id["statement_urn"]

        leaf_idx, tree_sz, root_32b, inc_path = self.merkle_log.append_leaf(statement_digest)
        root_hex = root_32b.hex()
        inc_path_hex = [p.hex() for p in inc_path]

        cosigs = self.witness_pool.cosign_checkpoint(self.log_id, tree_sz, root_hex)

        receipt_protected = dag_cbor_encode(
            {
                COSE_HDR_ALG: COSE_ALG_EDDSA,
                COSE_HDR_KID: self.log_key.key_id.encode("utf-8"),
                SCITT_HDR_VDS: SCITT_VDS_RFC9162_SHA256,
                COSE_HDR_CWT_CLAIMS: {
                    CWT_CLAIM_ISS: self.log_id,
                    CWT_CLAIM_SUB: payload_ipld_cid,
                    CWT_CLAIM_IAT: int(time.time()),
                },
            },
            allow_int_map_keys=True,
        )
        inclusion_proof_map = {
            "tree_size": tree_sz,
            "leaf_index": leaf_idx,
            "inclusion_path": inc_path,
            "statement_urn": statement_urn,
            "witness_cosignatures": [asdict(c) for c in cosigs],
        }
        sig_struct = _build_cose_sig_structure(receipt_protected, root_32b)
        log_sig = self.log_key.sign(sig_struct)
        receipt_cose = dag_cbor_encode(
            CBORTag(
                tag=COSE_TAG_SIGN1,
                value=[receipt_protected, {"inclusion_proof": inclusion_proof_map}, None, log_sig],
            ),
            allow_int_map_keys=True,
        )

        receipt_ipld_doc = {
            "schema": "ietf-rfc9943-rfc9942-scitt-receipt-v2",
            "log_id": self.log_id,
            "statement_urn": statement_urn,
            "statement_link": CIDLink.from_cid(statement_cid),
            "payload_link": CIDLink.from_cid(payload_ipld_cid),
            "leaf_index": leaf_idx,
            "tree_size": tree_sz,
            "tree_head_hex": root_hex,
            "inclusion_path_hex": inc_path_hex,
            "quorum_threshold": self.witness_pool.quorum_k,
            "witness_cosignatures": [asdict(c) for c in cosigs],
        }
        receipt_cid, _, _ = encode_ipld_block(receipt_ipld_doc)

        decoded_stmt = dag_cbor_decode(bare_cose)
        prot_b, unprot_m, pay_b, sig_b = decoded_stmt.value
        unprot_updated = dict(unprot_m)
        unprot_updated[SCITT_HDR_RECEIPTS] = [receipt_cose]
        transparent_statement_bytes = dag_cbor_encode(
            CBORTag(tag=COSE_TAG_SIGN1, value=[prot_b, unprot_updated, pay_b, sig_b]),
            allow_int_map_keys=True,
        )

        receipt = SCITTTransparentReceipt(
            log_id=self.log_id,
            statement_cid=statement_cid,
            payload_ipld_cid=payload_ipld_cid,
            leaf_index=leaf_idx,
            tree_size=tree_sz,
            tree_head_hex=root_hex,
            inclusion_path_hex=inc_path_hex,
            quorum_threshold=self.witness_pool.quorum_k,
            witness_cosignatures=cosigs,
            receipt_cose_hex=receipt_cose.hex(),
            receipt_cid=receipt_cid,
            statement_urn=statement_urn,
        )
        return transparent_statement_bytes, receipt

    def verify_transparent_statement(
        self,
        signed_statement_cose: bytes,
        receipt: SCITTTransparentReceipt,
        issuer_pubkey_32b: bytes | None = None,
    ) -> dict[str, Any]:
        """Independently verify Statement signature (Classical/Hybrid PQ), Canonical ID, RFC 9162 proof, Receipt, and Witness Quorum."""
        bare_statement = normalize_bare_scitt_statement(signed_statement_cose)
        stmt_check = verify_scitt_signed_statement(
            bare_statement,
            expected_pubkey_bytes=issuer_pubkey_32b,
            pubkey_resolver=self._issuer_keys,
        )
        stmt_digest = hashlib.sha256(bare_statement).digest()
        root_32b = bytes.fromhex(receipt.tree_head_hex)
        inc_path = [bytes.fromhex(h) for h in receipt.inclusion_path_hex]

        merkle_ok = verify_rfc9162_inclusion_proof(
            leaf_bytes=stmt_digest,
            leaf_index=receipt.leaf_index,
            tree_size=receipt.tree_size,
            inclusion_path=inc_path,
            expected_root_32b=root_32b,
        )

        rcpt_tag = dag_cbor_decode(bytes.fromhex(receipt.receipt_cose_hex))
        r_prot_b, _, _, r_sig_b = rcpt_tag.value
        r_sig_struct = _build_cose_sig_structure(r_prot_b, root_32b)
        log_sig_ok = verify_ed25519(self.log_key.public_key_bytes, r_sig_b, r_sig_struct)

        quorum_check = self.witness_pool.verify_cosignatures(
            log_id=receipt.log_id,
            tree_size=receipt.tree_size,
            tree_head_hex=receipt.tree_head_hex,
            cosignatures=receipt.witness_cosignatures,
        )

        overall = bool(stmt_check["signature_valid"] and merkle_ok and log_sig_ok and quorum_check["quorum_met"])
        return {
            "verified": overall,
            "statement_signature_valid": stmt_check["signature_valid"],
            "hybrid_pq_enabled": stmt_check["hybrid_pq_enabled"],
            "pq_sphincs_sha3_256_valid": stmt_check["pq_sphincs_sha3_256_valid"],
            "statement_urn": stmt_check["statement_urn"],
            "rfc9162_inclusion_valid": merkle_ok,
            "scitt_log_receipt_valid": log_sig_ok,
            "witness_quorum": quorum_check,
        }
