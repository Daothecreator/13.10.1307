#!/usr/bin/env python3
"""Comprehensive Integration, Cryptographic Tamper & Live Protocol Test Suite.

Verifies every subsystem of `reality-verification-engine/` under strict
Zero Simulation · Zero Mock · 100% Real Protocol Execution invariants.
"""

from __future__ import annotations

from http.server import ThreadingHTTPServer
import inspect
import json
import math
from pathlib import Path
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile

ENGINE_ROOT = Path(__file__).resolve().parents[1]
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))

from audit.symmetric_access import SymmetricAccessGate, SymmetricAuditViolationError
from ingest.base_connector import BaseRealConnector, STATUS_OK_DATA, STATUS_UPSTREAM_ERROR
from core.crypto.absolute_vault_bridge import (
    AbsoluteVaultBridge,
    bip39_24_to_entropy,
    entropy_to_bip39_24,
    shamir_reconstruct_secret,
    shamir_split_secret,
)
from core.crypto.bica_seal import (
    DualSigner,
    PROTOCOL_ID,
    build_merkle_proof,
    cidv1_blake2b_256,
    compute_merkle_root_from_leaves,
    jcs_canonicalize,
    merkle_leaf_hash,
    verify_dual_seal,
    verify_merkle_proof,
)
from core.dsp.precision_spectral import PrecisionDdsGenerator, SpectralModalAnalyzer, splitmix64_reference_vector
from core.spatiotemporal.chronometry import (
    ChronometryEngine,
    GPS_MINUS_UTC_NS,
    TAI_MINUS_UTC_NS,
    build_rfc3161_timestamp_req_der,
    propagate_tle_subpoint,
)
from core.spatiotemporal.cylinder_engine import CylinderEngine, haversine_distance_m
from core.spatiotemporal.dggs_index import (
    DggsSpatialNormalizer,
    decode_plus_code,
    encode_plus_code,
    latlon_to_mgrs,
    mgrs_to_latlon,
)
from edge.biometric_vector import BiometricVectorProcessor
from edge.ebpf_lsm_bridge import EbpfLsmAndTpmBridge
from edge.enclave_ringbuf import EnclaveEncryptedRingBuffer
from edge.zk_predicate import (
    AntiSurveillancePolicyError,
    ZkIncidentPredicateEngine,
    enforce_narrow_incident_scope,
)
from ingest.registries.corporate_ubo import validate_iso6346_container
from ingest.remote_sensing.subsea_bgp_optics import verify_optical_rtt_constraint
from ingest.remote_sensing.transponders_rf import evaluate_trajectory_kinematics, solve_tdoa_emitter_latlon
from modules.vaknain_bridge import BundleVerificationError, VaknainBundleBridge
from orchestrator.query_pipeline import RealityVerificationPipeline
from reality_terminal import create_request_handler
from storage.lakehouse_duckdb import DuckDbForensicLakehouse
from storage.worm_ledger import WormLedger


class TestSpatiotemporalAndChronometry(unittest.TestCase):
    def test_dggs_mgrs_olc_geojson_roundtrips(self) -> None:
        lat, lon = 36.8529, -75.9780
        anchor = DggsSpatialNormalizer.from_lat_lon(lat, lon)
        self.assertTrue(anchor.h3_res15_hex.startswith("8f"))
        self.assertTrue(anchor.h3_res9_hex.startswith("89"))
        self.assertGreater(anchor.s2_level30_u64, 0)

        # MGRS 1m precision roundtrip within < 2.0 meters
        mgrs = latlon_to_mgrs(lat, lon, precision=5)
        r_lat, r_lon = mgrs_to_latlon(mgrs)
        self.assertLess(haversine_distance_m(lat, lon, r_lat, r_lon), 2.0)

        # Plus Code 11-char roundtrip within < 4.0 meters
        olc = encode_plus_code(lat, lon, 11)
        o_lat, o_lon = decode_plus_code(olc)
        self.assertLess(haversine_distance_m(lat, lon, o_lat, o_lon), 4.0)

        # GeoJSON Polygon resolution
        poly = {
            "type": "Polygon",
            "coordinates": [[
                [-75.982, 36.850],
                [-75.974, 36.850],
                [-75.974, 36.856],
                [-75.982, 36.856],
                [-75.982, 36.850],
            ]],
        }
        poly_anchor, _ = DggsSpatialNormalizer.resolve(poly, allow_network_geocode=False)
        self.assertIsNotNone(poly_anchor)
        assert poly_anchor is not None
        self.assertGreaterEqual(len(poly_anchor.polygon_h3_res9_cover), 1)

    def test_chronometry_tle_and_co_movement(self) -> None:
        stamp = ChronometryEngine.capture_now(probe_network_ntp=False)
        self.assertEqual(stamp.tai_epoch_ns - stamp.utc_epoch_ns, TAI_MINUS_UTC_NS)
        self.assertEqual(stamp.gps_epoch_ns - stamp.utc_epoch_ns, GPS_MINUS_UTC_NS)

        der = build_rfc3161_timestamp_req_der(b"\x11" * 32)
        self.assertEqual(der[0], 0x30)  # ASN.1 SEQUENCE

        # Sentinel-1A TLE propagation sanity check
        l1 = "1 39634U 14016A   26335.50000000  .00000120  00000-0  30000-4 0  9991"
        l2 = "2 39634  98.1818 340.1200 0001350  90.1234 270.0100 14.59198000670001"
        orb = propagate_tle_subpoint(l1, l2, stamp.utc_epoch_ns)
        self.assertTrue(-90.0 <= orb["subpoint_lat"] <= 90.0)
        self.assertTrue(650.0 <= orb["altitude_km"] <= 740.0)

        # Co-movement STS rendezvous detection
        t0 = 1_760_000_000_000_000_000
        traj_a = [
            {"timestamp_utc_ns": t0, "lat": 36.8500, "lon": -75.9700},
            {"timestamp_utc_ns": t0 + 120_000_000_000, "lat": 36.8550, "lon": -75.9650},
            {"timestamp_utc_ns": t0 + 240_000_000_000, "lat": 36.8600, "lon": -75.9600},
        ]
        traj_b = [
            {"timestamp_utc_ns": t0 + 5_000_000_000, "lat": 36.8502, "lon": -75.9701},
            {"timestamp_utc_ns": t0 + 125_000_000_000, "lat": 36.8552, "lon": -75.9651},
            {"timestamp_utc_ns": t0 + 245_000_000_000, "lat": 36.8602, "lon": -75.9601},
        ]
        cm = CylinderEngine.co_movement_correlate(traj_a, traj_b)
        self.assertTrue(cm["co_moving"])
        self.assertGreater(cm["velocity_cosine"], 0.99)


class TestCryptoDualSealAndAbsoluteVault(unittest.TestCase):
    def test_dual_seal_ed25519_and_sphincs_sha3_256_tamper_detection(self) -> None:
        signer = DualSigner(key_seed_material=b"TEST_DETERMINISTIC_DUAL_SEED_" * 2 + b"12345678")
        doc = {"alpha": 1, "beta": [True, None, 42.5], "policy": "FLA-POL-2026-ZA01"}
        jcs_bytes, seal = signer.sign_jcs(doc)

        # Both OpenSSL Ed25519 + pure-Python RFC 8032 Ed25519 + NIST FIPS 205 SPHINCS+-SHA3-256 must pass
        res_fast = verify_dual_seal(jcs_bytes, seal, use_pure_ed25519=False)
        res_pure = verify_dual_seal(jcs_bytes, seal, use_pure_ed25519=True)
        self.assertTrue(res_fast["verified"])
        self.assertTrue(res_pure["verified"])

        # Flip 1 bit in SPHINCS+-SHA3-256 signature -> MUST FAIL even though Ed25519 is intact
        bad_pq = seal.to_dict()
        pq_bytes = bytearray.fromhex(bad_pq["sphincs_sig_hex"])
        pq_bytes[25] ^= 0x01
        bad_pq["sphincs_sig_hex"] = bytes(pq_bytes).hex()
        res_bad_pq = verify_dual_seal(jcs_bytes, bad_pq, use_pure_ed25519=True)
        self.assertTrue(res_bad_pq["ed25519_ok"])
        self.assertFalse(res_bad_pq["sphincs_sha3_256_ok"])
        self.assertFalse(res_bad_pq["verified"])

        # Flip 1 bit in Ed25519 signature -> MUST FAIL even though SPHINCS+-SHA3-256 is intact
        bad_ed = seal.to_dict()
        ed_bytes = bytearray.fromhex(bad_ed["ed25519_sig_hex"])
        ed_bytes[10] ^= 0x01
        bad_ed["ed25519_sig_hex"] = bytes(ed_bytes).hex()
        res_bad_ed = verify_dual_seal(jcs_bytes, bad_ed, use_pure_ed25519=True)
        self.assertFalse(res_bad_ed["ed25519_ok"])
        self.assertTrue(res_bad_ed["sphincs_sha3_256_ok"])
        self.assertFalse(res_bad_ed["verified"])

        # Merkle inclusion proof
        leaves = [merkle_leaf_hash(f"item-{i}".encode()) for i in range(5)]
        root = compute_merkle_root_from_leaves(leaves)
        proof = build_merkle_proof(leaves, 3)
        self.assertTrue(verify_merkle_proof(leaves[3].hex(), proof, root))

    def test_absolute_vault_argon2id_shamir_and_bip39(self) -> None:
        secret = b"ABSOLUTE_MASTER_VAULT_KEY_32BYTE"
        shares = shamir_split_secret(secret, threshold=3, num_shares=5, deterministic_seed=b"seed123")
        self.assertEqual(len(shares), 5)
        self.assertEqual(shamir_reconstruct_secret([shares[0], shares[2], shares[4]]), secret)
        self.assertEqual(shamir_reconstruct_secret([shares[1], shares[3], shares[4]]), secret)
        with self.assertRaises(ValueError):
            shamir_reconstruct_secret([shares[0], shares[1]])

        words = entropy_to_bip39_24(secret)
        self.assertEqual(len(words), 24)
        self.assertEqual(bip39_24_to_entropy(words), secret)

        vault = AbsoluteVaultBridge(memory_mib=8, iterations=1, parallelism=1)
        sealed = vault.seal_vault("SovereignPassphrase!2026", {"policies/current.json": b'{"enforce":true}'})
        unsealed = vault.unseal_vault("SovereignPassphrase!2026", sealed["vault_container"])
        self.assertEqual(unsealed["policies/current.json"], b'{"enforce":true}')


class TestDspPhysicsWormAndEdgeEnclave(unittest.TestCase):
    def test_precision_dds_64bit_and_physics_verifiers(self) -> None:
        dds = PrecisionDdsGenerator(sample_rate_hz=1000.0)
        self.assertLess(dds.frequency_resolution_hz, 1e-16)
        wave_12hz, _ = dds.synthesize(frequency_hz=12.5, num_samples=1024, amplitude=2.0)
        modal = SpectralModalAnalyzer.decompose_waveform(wave_12hz, sample_rate_hz=1000.0)
        self.assertAlmostEqual(modal["modes"][0]["frequency_hz"], 12.5, delta=1.0)
        self.assertGreater(modal["dds_fundamental_lock"]["coherent_amplitude"], 1.9)

        ref_a = splitmix64_reference_vector(424242, 64)
        ref_b = splitmix64_reference_vector(424242, 64)
        self.assertTrue((ref_a == ref_b).all())

        # ISO 6346 shipping container check digit
        self.assertTrue(validate_iso6346_container("CSQU3054383")["valid_check_digit"])
        self.assertFalse(validate_iso6346_container("CSQU3054389")["valid_check_digit"])

        # Optical fiber speed-of-light RTT impossibility check
        # NYC (40.71, -74.00) to Tokyo (35.68, 139.65) is ~10,850 km -> impossible in 10 ms RTT!
        rtt_bad = verify_optical_rtt_constraint(40.7128, -74.0060, 35.6762, 139.6503, measured_min_rtt_ms=10.0)
        self.assertFalse(rtt_bad["physically_possible"])

        # TDOA RF emitter multilateration
        true_lat, true_lon = 36.8550, -75.9800
        rxs = [
            {"lat": 36.8400, "lon": -75.9950},
            {"lat": 36.8700, "lon": -75.9950},
            {"lat": 36.8700, "lon": -75.9600},
            {"lat": 36.8400, "lon": -75.9600},
        ]
        c_m_ns = 0.299792458
        for r in rxs:
            d_m = haversine_distance_m(true_lat, true_lon, r["lat"], r["lon"])
            r["toa_ns"] = 1_000_000.0 + d_m / c_m_ns
        tdoa = solve_tdoa_emitter_latlon(rxs)
        self.assertTrue(tdoa["solved"])
        self.assertLess(haversine_distance_m(true_lat, true_lon, tdoa["estimated_lat"], tdoa["estimated_lon"]), 25.0)

        # Kinematic GNSS spoof detection
        spoof_track = [
            {"timestamp_utc_ns": 1_000_000_000, "lat": 36.0, "lon": -75.0},
            {"timestamp_utc_ns": 2_000_000_000, "lat": 37.0, "lon": -75.0},  # 111 km in 1 second!
        ]
        kin = evaluate_trajectory_kinematics(spoof_track, domain="MARITIME_AIS")
        self.assertEqual(len(kin["kinematic_spoofing_anomalies"]), 1)

    def test_bitemporal_worm_triggers_retroactive_diff_and_duckdb(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            signer = DualSigner(key_seed_material=(b"WORM_TEST_KEY_" * 5)[:64])
            ledger = WormLedger(tdir / "worm.sqlite3", signer=signer)

            r1 = ledger.append_fact(
                source_uri="registry://cadastre/parcel-77",
                payload_obj={"owner": "Entity Alpha LLC", "area_m2": 5000},
                valid_time_start="2026-01-01T00:00:00.000000000Z",
                valid_time_end="2026-12-31T23:59:59.000000000Z",
            )
            self.assertEqual(r1["prev_seal_hash"], PROTOCOL_ID)
            self.assertIsNone(r1["retroactive_mutation_diff"])

            # Retroactive historical rewrite for same source_uri & overlapping valid_time!
            r2 = ledger.append_fact(
                source_uri="registry://cadastre/parcel-77",
                payload_obj={"owner": "Backdated Shell Corp", "area_m2": 5000},
                valid_time_start="2026-06-01T00:00:00.000000000Z",
                valid_time_end="2026-12-31T23:59:59.000000000Z",
            )
            self.assertIsNotNone(r2["retroactive_mutation_diff"])
            diffs = r2["retroactive_mutation_diff"]["diff_details"]["field_diffs"]
            self.assertEqual(diffs[0]["field"], "owner")

            # Verify SQLite WORM triggers block UPDATE and DELETE
            conn = sqlite3.connect(str(tdir / "worm.sqlite3"))
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("UPDATE worm_facts SET source_uri = 'tampered' WHERE seq_id = 1")
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("DELETE FROM worm_facts WHERE seq_id = 1")
            conn.close()

            chain = ledger.verify_chain()
            self.assertTrue(chain["verified"])
            self.assertEqual(chain["total_records"], 3)  # r1 + r2 + RETROACTIVE_MUTATION_DIFF

            # DuckDB Parquet & recursive CTE verification
            lh = DuckDbForensicLakehouse()
            lh.ingest_query_projection(
                "q_test",
                1000,
                [
                    {"record_id": "o1", "source_layer": "SAR", "timestamp_utc_ns": 900, "lat": 36.85, "lon": -75.97, "h3_res9_u64": 617700169958293503, "h3_res9_hex": "892af6b692fffff"},
                    {"record_id": "o2", "source_layer": "CADASTRE", "timestamp_utc_ns": 950, "lat": 36.85, "lon": -75.97, "h3_res9_u64": 617700169958293503, "h3_res9_hex": "892af6b692fffff"},
                ],
                [
                    {"source": "A", "target": "B", "relation": "OWNS"},
                    {"source": "B", "target": "C", "relation": "CONTROLS"},
                    {"source": "C", "target": "D", "relation": "OPERATES"},
                ],
            )
            coloc = lh.sql_h3_colocation_summary("q_test")
            self.assertEqual(coloc[0]["distinct_layers"], 2)
            hops = lh.sql_recursive_hops("q_test", "A", max_hops=5)
            self.assertEqual(hops[0]["hop_depth"], 3)
            pq_path = tdir / "snap.parquet"
            lh.export_parquet_snapshot("q_test", pq_path)
            self.assertGreater(pq_path.stat().st_size, 100)
            lh.close()

    def test_edge_enclave_anti_surveillance_zk_and_bundle_tamper(self) -> None:
        # 1. Anti-surveillance gate rejects dragnet requests
        with self.assertRaises(AntiSurveillancePolicyError):
            enforce_narrow_incident_scope("Monitor all citizens continuously", "everyone")
        with self.assertRaises(AntiSurveillancePolicyError):
            enforce_narrow_incident_scope("Dump raw biometrics from enclave", "Target X")

        # 2. Unrectified 2D signed-velocity 8.0 Hz tremor DFT (must NOT double to 16 Hz!)
        fs = 200.0
        vx = [0.05 * math.cos(2.0 * math.pi * 8.0 * (i / fs)) for i in range(400)]
        vy = [0.05 * math.sin(2.0 * math.pi * 8.0 * (i / fs)) for i in range(400)]
        imu = BiometricVectorProcessor.compute_imu_tremor_and_shock(vx, vy, sample_rate_hz=fs)
        self.assertAlmostEqual(imu["dominant_tremor_hz"], 8.0, delta=0.6)

        # 3. Enclave encrypted ring buffer wrap & decryption
        rb = EnclaveEncryptedRingBuffer(capacity=4)
        for idx in range(6):
            rb.push_sample(1000 + idx, {"seq": idx, "ibi_ms": 600})
        win = rb.read_window_in_enclave(1000, 1010)
        self.assertEqual(len(win), 4)

        # 4. RFC 3526 2048-bit MODP Pedersen + 16-bit Schnorr-OR ZK Range Proof
        proof = ZkIncidentPredicateEngine.prove_threshold_predicate(
            "SHOCK_PREDICATE", "cyl_01", metric_value=5.42, threshold_value=2.0, scale=100
        )
        self.assertTrue(ZkIncidentPredicateEngine.verify_threshold_predicate(proof))
        # Tamper with one Schnorr OR scalar -> must fail
        bad_proof = json.loads(json.dumps(proof))
        bad_proof["bit_or_proofs"][7]["s0"] = "12345"
        self.assertFalse(ZkIncidentPredicateEngine.verify_threshold_predicate(bad_proof))

        # 5. TPM 2.0 PCR 16 quote verification
        ebpf = EbpfLsmAndTpmBridge(ENGINE_ROOT)
        quote = ebpf.build_and_sign_pcr16_quote("nonce_abc", ["a" * 64, "b" * 64])
        self.assertTrue(ebpf.verify_pcr16_quote(quote, "nonce_abc", ["a" * 64, "b" * 64]))
        self.assertFalse(ebpf.verify_pcr16_quote(quote, "wrong_nonce", ["a" * 64, "b" * 64]))

        # 6. VAKNAINSTARVERTHALOK-1.0.zip verified mount & tamper rejection
        with tempfile.TemporaryDirectory() as tmp:
            vb = VaknainBundleBridge(ENGINE_ROOT)
            vb.mount_dir = Path(tmp) / "mnt"
            rep = vb.verify_and_mount()
            self.assertGreaterEqual(rep["verified_file_count"], 4)

            # Corrupt a file inside a copy of VAKNAINSTARVERTHALOK-1.0.zip -> must raise BundleVerificationError
            bad_zip = Path(tmp) / "tampered.zip"
            with zipfile.ZipFile(vb.bundle_zip_path, "r") as zin, zipfile.ZipFile(bad_zip, "w") as zout:
                for item in zin.infolist():
                    data = zin.read(item.filename)
                    if item.filename.endswith(".py"):
                        data = data + b"\n# tampered\n"
                    zout.writestr(item, data)
            vb.bundle_zip_path = bad_zip
            with self.assertRaises(BundleVerificationError):
                vb.verify_and_mount()


class TestEndToEndLivePipelineAndOfflineArchiveVerification(unittest.TestCase):
    def test_live_http_pipeline_archive_download_and_isolated_stdlib_verifier(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rt_dir = Path(tmp) / "runtime"
            pipeline = RealityVerificationPipeline(engine_root=ENGINE_ROOT, runtime_dir=rt_dir)

            # 1. Verify 13.10.1307 Dim 06 Dead-End anti-hallucination behavior
            dead_res = pipeline.execute_query(
                event="Patent holding coordination audit",
                subject="IIXXMMXXI LLC",
                location="41.8668, -72.4612",
            )
            self.assertGreaterEqual(len(dead_res["corpus_13101307"]["verified_dead_end_flags"]), 1)

            # 2. Spin up standalone HTTP server on ephemeral port and run full live verification
            handler = create_request_handler(pipeline)
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            port = httpd.server_address[1]
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()

            try:
                base_url = f"http://127.0.0.1:{port}"
                # Check /api/status
                with urllib.request.urlopen(f"{base_url}/api/status", timeout=10) as r_st:
                    st_doc = json.loads(r_st.read().decode("utf-8"))
                    self.assertEqual(st_doc["status"], "READY")
                    self.assertTrue(st_doc["worm_chain"]["verified"])

                # Execute live query with enclave incident telemetry
                req_body = json.dumps(
                    {
                        "event": "Subsea cable MAREA landing station SAR/EO, BGP routing, and corporate filing audit",
                        "subject": "Microsoft Corporation",
                        "location": "36.8529, -75.9780",
                        "identifiers": "AS8075, microsoft.com, CSQU3054383",
                        "enclave_telemetry": {
                            "ibi_ms": [510.0, 505.0, 512.0, 508.0, 504.0],
                            "vx_m_s": [0.02 * math.cos(2 * math.pi * 8.0 * i / 200.0) for i in range(64)],
                            "vy_m_s": [0.02 * math.sin(2 * math.pi * 8.0 * i / 200.0) for i in range(64)],
                            "accel_xyz_m_s2": [(0.0, 0.0, 32.0)],
                            "pressure_hpa": 1009.5,
                        },
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    f"{base_url}/api/verify",
                    data=req_body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=45) as resp:
                    res = json.loads(resp.read().decode("utf-8"))

                self.assertGreater(len(res["connectors"]), 8)
                vis = res["gap_analysis"]["upstream_visibility_accounting"]
                ok_data_cnt = len(vis["ok_data_connectors"])
                err_cnt = len(vis.get("upstream_error_connectors", []))
                # Every connector must report a genuine real outcome (OK_DATA, OK_EMPTY, AUTH_REQUIRED, or UPSTREAM_ERROR)
                self.assertGreater(ok_data_cnt + err_cnt + len(vis.get("ok_empty_connectors", [])) + len(vis.get("auth_required_connectors", [])), 8)
                # Zero-Simulation invariant: if unreachable (air-gapped), connectors MUST emit UPSTREAM_ERROR with zero synthetic hits
                for c_rec in res["connectors"]:
                    if c_rec["status"] == STATUS_UPSTREAM_ERROR:
                        self.assertEqual(len(c_rec.get("records", [])), 0, f"Synthetic records leaked on {c_rec['connector_id']}")
                self.assertEqual(res["edge_attestation"]["zk_proof_count"], 2)

                # Download generated .zip and .tar.gz archives over HTTP
                zip_dl = f"{base_url}{res['archive']['download_zip_url']}"
                tgz_dl = f"{base_url}{res['archive']['download_targz_url']}"
                with urllib.request.urlopen(zip_dl, timeout=15) as rz:
                    zip_bytes = rz.read()
                with urllib.request.urlopen(tgz_dl, timeout=15) as rt:
                    tgz_bytes = rt.read()

                self.assertEqual(len(zip_bytes), res["archive"]["zip_size_bytes"])
                self.assertEqual(len(tgz_bytes), res["archive"]["targz_size_bytes"])

                # Extract .zip and run `python3 -I verify_archive.py` in isolated stdlib-only mode!
                extract_dir = Path(tmp) / "extracted_zip"
                extract_dir.mkdir()
                with zipfile.ZipFile(Path(res["archive"]["zip_path"]), "r") as zf:
                    zf.extractall(extract_dir)

                proc_ok = subprocess.run(
                    [sys.executable, "-I", str(extract_dir / "verify_archive.py")],
                    capture_output=True,
                    text=True,
                    timeout=20,
                    check=False,
                )
                self.assertEqual(proc_ok.returncode, 0, msg=proc_ok.stdout + proc_ok.stderr)
                v_out = json.loads(proc_ok.stdout)
                self.assertTrue(v_out["archive_verified"])
                self.assertTrue(v_out["ed25519_signature_ok"])
                self.assertTrue(v_out["sphincs_sha3_256_signature_ok"])
                self.assertTrue(v_out["merkle_root_ok"])
                self.assertTrue(v_out["symmetric_worm_receipt_ok"])

                # Also verify .tar.gz archive extracts cleanly
                tgz_extract = Path(tmp) / "extracted_tgz"
                tgz_extract.mkdir()
                with tarfile.open(Path(res["archive"]["targz_path"]), "r:gz") as tf:
                    tf.extractall(tgz_extract, filter="data") if "filter" in inspect.signature(tf.extractall).parameters else tf.extractall(tgz_extract)

                # Flip 1 byte in an extracted capture/evidence file -> `verify_archive.py` MUST exit 1!
                raw_bins = list((extract_dir / "raw_captures").glob("*_raw.bin"))
                some_bin = raw_bins[0] if raw_bins else (extract_dir / "00_symmetric_access_receipt.json")
                orig = bytearray(some_bin.read_bytes())
                orig[0] ^= 0xFF
                some_bin.write_bytes(bytes(orig))

                proc_tamper = subprocess.run(
                    [sys.executable, "-I", str(extract_dir / "verify_archive.py")],
                    capture_output=True,
                    text=True,
                    timeout=20,
                    check=False,
                )
                self.assertEqual(proc_tamper.returncode, 1)
                v_bad = json.loads(proc_tamper.stdout)
                self.assertFalse(v_bad["archive_verified"])

                # Check Symmetric WORM Access Receipts endpoint
                with urllib.request.urlopen(f"{base_url}/api/audit/receipts", timeout=10) as ra:
                    audit_doc = json.loads(ra.read().decode("utf-8"))
                    self.assertTrue(audit_doc["chain_verification"]["verified"])
                    self.assertGreaterEqual(len(audit_doc["receipts"]), 2)
            finally:
                httpd.shutdown()
                httpd.server_close()




class TestSymmetricPreconditionAndZeroRandomnessRealHttp(unittest.TestCase):
    def test_symmetric_access_precondition_abort(self) -> None:
        """Requirement 3: Missing or mismatched WORM symmetric access receipt MUST raise hard precondition abort."""
        with self.assertRaises(SymmetricAuditViolationError):
            SymmetricAccessGate.assert_receipt_valid(None, "q_expected_123")
        with self.assertRaises(SymmetricAuditViolationError):
            SymmetricAccessGate.assert_receipt_valid({"receipt_committed": False}, "q_expected_123")
        with self.assertRaises(SymmetricAuditViolationError):
            SymmetricAccessGate.assert_receipt_valid(
                {
                    "receipt_committed": True,
                    "worm_seal_hash": "abc",
                    "receipt_payload": {"query_id": "q_wrong_999"},
                },
                "q_expected_123",
            )

    def test_real_http_capture_and_unreachable_upstream_error(self) -> None:
        """Requirement 1: Real HTTP server capture records verbatim bytes & status; unreachable port emits UPSTREAM_ERROR."""
        from http.server import BaseHTTPRequestHandler

        payload = b'{"verified_real_http":true,"source":"local_loopback_probe"}'

        class ProbeHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), ProbeHandler)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            cap_ok = BaseRealConnector.http_fetch(connector_id="real_loopback_probe", source_name="LocalLoopback", source_layer="TEST_PROBE", url=f"http://127.0.0.1:{port}/probe")
            self.assertIn(cap_ok.status, (STATUS_OK_DATA, "OK_EMPTY"))
            self.assertEqual(cap_ok.http_status, 200)
            self.assertEqual(cap_ok.raw_bytes, payload)
            self.assertGreaterEqual(cap_ok.latency_ms, 0.0)
        finally:
            srv.shutdown()
            srv.server_close()

        # Now hit the closed port -> MUST emit UPSTREAM_ERROR with zero fabricated bytes
        cap_err = BaseRealConnector.http_fetch(connector_id="closed_port_probe", source_name="ClosedPort", source_layer="TEST_PROBE", url=f"http://127.0.0.1:{port}/probe")
        self.assertEqual(cap_err.status, STATUS_UPSTREAM_ERROR)
        self.assertEqual(cap_err.http_status, 0)




class TestGlobalArchiveCatalogAndSovereignHpcAip(unittest.TestCase):
    def test_global_archive_catalog_all_7_categories_and_dggs(self) -> None:
        from ingest.registries.global_archives_connector import GlobalArchivesCatalogConnector, STATUS_BOUNDARY_AIR_GAPPED

        conn = GlobalArchivesCatalogConnector(ENGINE_ROOT)
        cat = conn.load_catalog()
        self.assertEqual(cat["total_categories"], 7)
        self.assertEqual(cat["total_entries"], 136)
        self.assertEqual(cat["geolocated_facility_count"], 130)
        self.assertEqual(cat["total_coordinate_anchors"], 214)

        # Query an air-gapped facility (Pine Gap) -> MUST disclose boundary honesty, never fake network hits
        res_pg = conn.query_catalog(event="Satellite ground station audit", subject="Pine Gap", probe_public_apis=True)
        self.assertGreaterEqual(res_pg["matched_count"], 1)
        self.assertTrue(
            any(b["status"] == STATUS_BOUNDARY_AIR_GAPPED for b in res_pg["boundary_honesty_disclosures"])
        )

        # Query an AUTH_REQUIRED commercial API (Wolfram Alpha) -> MUST emit honest AUTH_REQUIRED record
        res_auth = conn.query_catalog(event="Computational symbolic query", subject="Wolfram Alpha Backend", probe_public_apis=True)
        self.assertTrue(any(c.status == "AUTH_REQUIRED" for c in res_auth["live_captures"]))

        # Query live PUBLIC_API archives (CERN Open Data / NARA JFK) -> executes real HTTP probes
        res_pub = conn.query_catalog(
            event="High energy physics & declassified archive check",
            subject="CERN JFK Assassination Records",
            probe_public_apis=True,
            max_live_probes=2,
        )
        self.assertTrue(any(m["access_boundary"] == "PUBLIC_API" for m in res_pub["matched_entries"]))
        self.assertGreaterEqual(len(res_pub["live_captures"]), 1)

    def test_sovereign_hpc_7_fabrics_and_foundry_osv2(self) -> None:
        from hpc.sovereign_hpc_aip_bridge import export_hpc_and_aip_bundle

        with tempfile.TemporaryDirectory() as tmp:
            rep = export_hpc_and_aip_bundle(ENGINE_ROOT, Path(tmp))
            self.assertEqual(rep["hpc_fabric_count"], 7)
            self.assertEqual(len(rep["artifacts"]), 8)
            lumi_txt = (Path(tmp) / "jobs" / "lumi_mi250x.slurm").read_text(encoding="utf-8")
            self.assertIn("--cpu-bind=map_cpu:49,57,17,25,1,9,33,41", lumi_txt)
            elcap_txt = (Path(tmp) / "jobs" / "el_capitan_mi300a.flux").read_text(encoding="utf-8")
            self.assertIn("flux run", elcap_txt)
            self.assertIn("HSA_XNACK=1", elcap_txt)
            aurora_txt = (Path(tmp) / "jobs" / "aurora_pvc_pbs_daos.pbs").read_text(encoding="utf-8")
            self.assertIn("libpil4dfs.so", aurora_txt)
            osv2 = json.loads((Path(tmp) / "foundry_aip" / "foundry_osv2_ontology.json").read_text(encoding="utf-8"))
            self.assertEqual(osv2["policy_anchor"], "FLA-POL-2026-ZA01")
            self.assertEqual(len(osv2["object_types"]), 3)
            self.assertEqual(osv2["catalog_provenance"]["total_entries"], 136)

    def test_zafla_liability_gate_and_http_catalog_hpc_endpoints(self) -> None:
        from hpc.zafla_liability_gate import evaluate_gate

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            ev_dir = tdir / "evidence"
            ev_dir.mkdir()
            (ev_dir / "catalog_snapshot.json").write_text(
                (ENGINE_ROOT / "data" / "global_archive_catalog.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            manifest = {
                "subject_name": "Davyd Kochuhur (Zero Azimuth)",
                "subject_did": "did:web:github.com:daothecreator:vaknainstarverthalok",
                "orcid": "0000-0002-1825-0097",
                "cryptographic_anchors": {
                    "x509_root_ca_sha256": "a" * 64,
                    "openpgp_fingerprint": "b" * 64,
                    "ed25519_public_key": "c" * 64,
                    "ebpf_lsm_sha256": "d" * 64,
                    "ebpf_worm_merkle_root": "e" * 64,
                    "evm_registry_contract": "0x" + "1" * 40,
                },
                "liability_declaration": {
                    "policy_id": "FLA-POL-2026-ZA01",
                    "liability_mode": "FULL_NON_DELEGABLE",
                    "full_responsibility_accepted": True,
                    "knowledge_of_system_risks_confirmed": True,
                },
                "constructive_outcomes": [
                    {"title": "Global Archive Catalog", "verifiable_reference": "data/global_archive_catalog.json"},
                    {"title": "Sovereign HPC 7-Fabric Dispatch", "verifiable_reference": "hpc/sovereign_hpc_aip_bridge.py"},
                    {"title": "Palantir Foundry OSv2 Spec", "verifiable_reference": "hpc/generated/foundry_aip/foundry_osv2_ontology.json"},
                ],
            }
            code, receipt = evaluate_gate(manifest, ev_dir, tdir / "zafla_worm_gate.db")
            self.assertEqual(code, 0)
            self.assertEqual(receipt["verdict"], "GATE_PASS_AUTHORIZED")
            self.assertTrue(receipt["worm_ledger_receipt"]["worm_trigger_verified"])

            # Verify HTTP /api/catalog and /api/hpc endpoints
            pipeline = RealityVerificationPipeline(engine_root=ENGINE_ROOT, runtime_dir=tdir / "rt")
            srv = ThreadingHTTPServer(("127.0.0.1", 0), create_request_handler(pipeline))
            port = srv.server_address[1]
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/catalog?category=1", timeout=10) as rc:
                    cdoc = json.loads(rc.read().decode("utf-8"))
                    self.assertEqual(cdoc["total_entries"], 136)
                    self.assertEqual(cdoc["returned_count"], 25)
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/hpc", timeout=10) as rh:
                    hdoc = json.loads(rh.read().decode("utf-8"))
                    self.assertEqual(hdoc["hpc_export_summary"]["hpc_fabric_count"], 7)
                    self.assertEqual(hdoc["zafla_liability_gate"]["verdict"], "GATE_PASS_AUTHORIZED")
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
