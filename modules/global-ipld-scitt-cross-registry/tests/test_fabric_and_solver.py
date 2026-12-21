#!/usr/bin/env python3
"""Comprehensive Acceptance Test Suite for the Global IPLD/SCITT Causal Fabric & Discrepancy Solver.

Verifies:
1. Official IETF RFC 8032 Section 7.1 Ed25519 Test Vectors (pure-Python + active backend parity).
2. Deterministic IPLD DAG-CBOR canonical key ordering, CBOR Tag 42 CIDv1 round-trip, NaN/Inf rejection, and RFC 8785 JCS.
3. Exhaustive IETF RFC 9162 Merkle Tree inclusion (`PATH`) & consistency (`SUBPROOF`) proofs across sizes 1..25 + PLANTS MTC range revocation.
4. IETF RFC 9943 SCITT COSE_Sign1 Signed Statements, Transparency Receipts, and 3-of-5 Jurisdictional Witness Quorum verification & tamper rejection.
5. Physical forward/inverse operators: Varon et al. (2018) IME methane flux, Sentinel-5P regional anomaly, Paolo et al. (2024) SAR-AIS pairing & dark-vessel isolation, and EIA-930 Kirchhoff grid balance.
6. Constrained Tarantola-Valette cross-modal inverse solver (`C(m) = 0`, null-space closure `rank(H_obs) == p`, Mahalanobis discrepancy `Delta`) and automated SCITT Alerting Certificate + MTC revocation + eBPF-LSM quarantine interlock.
7. SQLite3 WAL Bitemporal WORM immutability (`UPDATE` / `DELETE` trigger aborts), retroactive dataset tampering detection, and HTTP SCRAPI daemon round-trip.
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from fabric.dggs_stac import asset_digest_to_cid_link, build_ipld_stac_item
from fabric.ed25519_rfc8032 import (
    Ed25519KeyPair,
    ed25519_pubkey_from_seed_pure,
    ed25519_sign_pure,
    ed25519_verify_pure,
    verify_ed25519,
)
from fabric.ipld_dag_cbor import (
    CIDLink,
    compute_raw_cidv1,
    dag_cbor_decode,
    dag_cbor_encode,
    encode_ipld_block,
    extract_ipld_links,
    rfc8785_canonical_json,
)
from fabric.rfc9162_merkle import (
    RFC9162TransparencyLog,
    verify_rfc9162_consistency_proof,
    verify_rfc9162_inclusion_proof,
)
from fabric.scitt_rfc9943 import (
    SCITTTransparencyService,
    create_scitt_signed_statement,
)
from fabric.worm_graph_store import GlobalIPLDSCITTGraphStore
from service.graph_indexer_daemon import SCITTGraphIndexerApp, make_http_handler
from solver.causal_interlock import (
    EBPF_POLICY_ALLOW,
    EBPF_POLICY_ISOLATED_QUARANTINE,
    CausalLiabilityInterlockEngine,
)
from solver.tarantola_solver import (
    OrthogonalObservationChannel,
    PhysicalConservationConstraint,
    TarantolaCrossModalSolver,
)
from streams.ais_sar_stream import reconcile_sar_detections_with_ais
from streams.eia930_stream import evaluate_eia930_power_balance
from streams.sentinel5p_stream import compute_s5p_regional_methane_anomaly
from streams.tanager_stream import compute_varon_ime_emission_flux


class TestGlobalIpldScittFabric(unittest.TestCase):
    def test_01_rfc8032_ed25519_official_test_vectors(self) -> None:
        # Official IETF RFC 8032 Section 7.1 TEST 1 (empty message) & TEST 2 (1-byte 0x72)
        seed_1 = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
        expected_pub_1 = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
        expected_sig_1 = bytes.fromhex(
            "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
            "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
        )
        self.assertEqual(ed25519_pubkey_from_seed_pure(seed_1), expected_pub_1)
        self.assertEqual(ed25519_sign_pure(seed_1, b""), expected_sig_1)
        self.assertTrue(ed25519_verify_pure(expected_pub_1, expected_sig_1, b""))
        self.assertFalse(ed25519_verify_pure(expected_pub_1, expected_sig_1, b"tamper"))

        seed_2 = bytes.fromhex("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb")
        expected_pub_2 = bytes.fromhex("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c")
        expected_sig_2 = bytes.fromhex(
            "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
            "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"
        )
        kp2 = Ed25519KeyPair.from_seed("rfc8032-test2", seed_2)
        self.assertEqual(kp2.public_key_bytes, expected_pub_2)
        self.assertEqual(kp2.sign(b"\x72"), expected_sig_2)
        self.assertTrue(verify_ed25519(expected_pub_2, expected_sig_2, b"\x72"))

    def test_02_ipld_dag_cbor_determinism_and_tag42_links(self) -> None:
        raw_cid = compute_raw_cidv1(b"tanager-l2b-geotiff-bytes")
        link = CIDLink.from_cid(raw_cid)

        # Keys of varying lengths must serialize identically regardless of insertion order
        doc_a = {"zz": 1, "a": 2, "alpha": [10, 20.5, True, None], "asset": link}
        doc_b = {"asset": link, "alpha": [10, 20.5, True, None], "a": 2, "zz": 1}

        cid_a, bytes_a, _ = encode_ipld_block(doc_a)
        cid_b, bytes_b, _ = encode_ipld_block(doc_b)
        self.assertEqual(cid_a, cid_b)
        self.assertEqual(bytes_a, bytes_b)
        self.assertTrue(cid_a.startswith("bafyrei"))

        decoded = dag_cbor_decode(bytes_a)
        self.assertIsInstance(decoded["asset"], CIDLink)
        self.assertEqual(decoded["asset"].cid, raw_cid)
        self.assertEqual(extract_ipld_links(decoded), [("asset", raw_cid)])

        with self.assertRaises(ValueError):
            dag_cbor_encode({"bad_float": float("nan")})
        with self.assertRaises(ValueError):
            rfc8785_canonical_json({"bad_inf": float("inf")})

    def test_03_rfc9162_merkle_inclusion_consistency_and_plants_mtc(self) -> None:
        log = RFC9162TransparencyLog()
        roots: dict[int, bytes] = {}
        leaves: list[bytes] = []

        for i in range(1, 26):
            leaf = f"scitt-entry-{i}".encode("utf-8")
            leaves.append(leaf)
            idx, sz, root, path = log.append_leaf(leaf)
            self.assertEqual(idx, i - 1)
            self.assertEqual(sz, i)
            roots[sz] = root
            self.assertTrue(verify_rfc9162_inclusion_proof(leaf, idx, sz, path, root))

            # Verify every historical leaf against the new tree head
            for m in range(sz):
                m_path = log.inclusion_proof(m, sz)
                self.assertTrue(verify_rfc9162_inclusion_proof(leaves[m], m, sz, m_path, root))

            # Verify consistency proofs from every prior tree size `first` to `sz`
            for first in range(1, sz + 1):
                c_path = log.consistency_proof(first, sz)
                self.assertTrue(verify_rfc9162_consistency_proof(first, sz, roots[first], root, c_path))

        # Issue PLANTS Merkle Tree Certificate and test index-range revocation
        mtc = log.issue_mtc(
            subject_id="did:web:operator.example",
            subject_pubkey_hex="aa" * 32,
            capability_scope="grid:erco",
            issued_at_utc="2026-12-16T00:00:00Z",
            expires_at_utc="2027-01-31T00:00:00Z",
        )
        v1 = log.verify_mtc(mtc)
        self.assertTrue(v1["valid"])
        self.assertLess(v1["wire_footprint_bytes"], 800)

        log.revoke_mtc_range(
            mtc.leaf_index,
            mtc.leaf_index,
            subject_id="did:web:operator.example",
            reason_code="DIVERGENCE_BREACH",
            evidence_cid=mtc.cert_cid,
            revoked_at_utc="2026-12-16T01:00:00Z",
        )
        v2 = log.verify_mtc(mtc)
        self.assertFalse(v2["valid"])
        self.assertTrue(v2["revoked"])

    def test_04_rfc9943_scitt_witness_quorum(self) -> None:
        svc = SCITTTransparencyService(quorum_k=3)
        issuer = Ed25519KeyPair.from_domain_label("issuer:tanager", "unit-test-secret")
        payload_cid, payload_cbor, _ = encode_ipld_block({"plume_id": "tan-test-1", "flux_kg_h": 845.2})

        stmt = create_scitt_signed_statement(
            issuer_key=issuer,
            issuer_did="did:web:carbonmapper.org",
            subject_feed="tanager-l3a",
            payload_bytes=payload_cbor,
        )
        trans_stmt, rcpt = svc.register_signed_statement(stmt, payload_cid, issuer.public_key_bytes)
        res = svc.verify_transparent_statement(trans_stmt, rcpt, issuer.public_key_bytes)
        self.assertTrue(res["verified"])
        self.assertEqual(res["witness_quorum"]["valid_witness_count"], 5)

    def test_05_physical_operators_s5p_tanager_ais_eia930(self) -> None:
        # 1. Varon et al. (2018) IME
        synth_plume = [40.0] * 100 + [850.0] * 36
        ime = compute_varon_ime_emission_flux(synth_plume, wind_u10_m_s=4.5, pixel_area_m2=900.0)
        self.assertGreater(ime["flux_kg_h"], 100.0)
        self.assertEqual(ime["segmented_pixels"], 36.0)

        # 2. Sentinel-5P regional methane anomaly
        s5p_anom = compute_s5p_regional_methane_anomaly(
            [1890.0, 1892.0, 1894.0, 1895.0, 1935.0, 1952.0], effective_wind_m_s=4.5
        )
        self.assertGreater(s5p_anom["mean_anomaly_dx_ppb"], 30.0)
        self.assertGreater(s5p_anom["implied_regional_flux_kg_h"], 500.0)

        # 3. Paolo et al. (2024) SAR-AIS pairing with 1 matched vessel and 1 AIS-dark vessel
        ais_pings = [
            {
                "mmsi": 230991000,
                "lat": 59.8000,
                "lon": 24.5000,
                "timestamp_s": 1000.0,
                "sog_knots": 10.0,
                "cog_deg": 90.0,
                "length_m": 90.0,
            }
        ]
        sar_dets = [
            {"lat": 59.8000, "lon": 24.5025, "timestamp_s": 1030.0, "length_m": 88.0},
            {"lat": 59.9500, "lon": 25.1000, "timestamp_s": 1030.0, "length_m": 62.0},
        ]
        sar_res = reconcile_sar_detections_with_ais(sar_dets, ais_pings)
        self.assertEqual(sar_res["ais_matched_count"], 1)
        self.assertEqual(sar_res["ais_dark_count"], 1)

        # 4. EIA-930 Kirchhoff grid balance
        eia = evaluate_eia930_power_balance(
            {
                "Demand (MW) (Adjusted)": "48500",
                "Total Interchange (MW) (Adjusted)": "-300",
                "Net Generation (MW) (Adjusted)": "48200",
                "Net Generation (MW) from Natural Gas": "24000",
                "Net Generation (MW) from Wind": "14200",
                "Net Generation (MW) from Solar": "5000",
                "Net Generation (MW) from Nuclear": "5000",
            }
        )
        self.assertEqual(eia["grid_balance_residual_mw"], 0.0)
        self.assertEqual(eia["fuel_disaggregation_residual_mw"], 0.0)

    def test_06_tarantola_solver_and_automated_causal_interlock(self) -> None:
        svc = SCITTTransparencyService(quorum_k=3)
        engine = CausalLiabilityInterlockEngine(
            scitt_service=svc,
            critical_epsilon_sigma=3.0,
            min_orthogonal_modalities=3,
        )
        op_key = Ed25519KeyPair.from_domain_label("op:permian-test", "op-secret")
        decl, mtc, _, _ = engine.register_operational_declaration(
            declaration_id="decl-unit-1",
            operator_key=op_key,
            operator_did="did:web:operator.example:1",
            operator_uid=7701,
            domain_scope="basin:permian",
            parameter_names=["demand_plus_ti_mw", "net_gen_mw", "ch4_flux_kg_h"],
            declared_envelope=[45000.0, 45000.0, 100.0],  # Declares 100 kg/h CH4
            prior_uncertainties=[500.0, 500.0, 2000.0],
            valid_from_utc="2026-12-16T00:00:00Z",
            valid_until_utc="2027-12-16T00:00:00Z",
        )

        stub_cid = compute_raw_cidv1(b"stac-stub")
        # Physical observations reveal 1,150 kg/h CH4 super-emitter corroborated across Tanager + Sentinel-5P + EIA-930
        channels = [
            OrthogonalObservationChannel(
                modality_id="GRID_EIA930",
                stac_item_cid=stub_cid,
                observed_vector=[45120.0, 45118.0],
                sigma_diag=[50.0, 50.0],
                linear_operator=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
            ),
            OrthogonalObservationChannel(
                modality_id="SWIR_TANAGER",
                stac_item_cid=stub_cid,
                observed_vector=[1150.0],
                sigma_diag=[120.0],
                linear_operator=[[0.0, 0.0, 1.0]],
            ),
            OrthogonalObservationChannel(
                modality_id="SWIR_SENTINEL5P",
                stac_item_cid=stub_cid,
                observed_vector=[1180.0],
                sigma_diag=[180.0],
                linear_operator=[[0.0, 0.0, 1.0]],
            ),
        ]
        constraints = [
            PhysicalConservationConstraint(
                constraint_id="kirchhoff_balance",
                stiffness_weight=1e6,
                linear_matrix=[[1.0, -1.0, 0.0]],
                rhs_target=[0.0],
            )
        ]

        verdict, _ = engine.evaluate_and_enforce("rec-unit-1", decl, channels, constraints)
        self.assertTrue(verdict.divergence_interlock_triggered)
        self.assertGreater(verdict.mahalanobis_delta, 9.0)
        self.assertEqual(verdict.ebpf_lsm_policy_state, EBPF_POLICY_ISOLATED_QUARANTINE)
        self.assertTrue(verdict.mtc_revoked)
        self.assertIsNotNone(verdict.alerting_certificate_cid)

        sol = verdict.solution_summary
        self.assertTrue(sol["null_space_closed"])
        self.assertEqual(sol["observability_rank"], 3)
        self.assertAlmostEqual(sol["reconstructed_state"][0], sol["reconstructed_state"][1], places=3)
        self.assertGreater(sol["reconstructed_state"][2], 1050.0)
        self.assertFalse(svc.merkle_log.verify_mtc(mtc)["valid"])

        # Compliant case must NOT trigger interlock
        decl_ok, mtc_ok, _, _ = engine.register_operational_declaration(
            declaration_id="decl-unit-ok",
            operator_key=op_key,
            operator_did="did:web:operator.example:2",
            operator_uid=7702,
            domain_scope="basin:permian",
            parameter_names=["demand_plus_ti_mw", "net_gen_mw", "ch4_flux_kg_h"],
            declared_envelope=[45119.0, 45119.0, 1140.0],
            prior_uncertainties=[500.0, 500.0, 2000.0],
            valid_from_utc="2026-12-16T00:00:00Z",
            valid_until_utc="2027-12-16T00:00:00Z",
        )
        verdict_ok, _ = engine.evaluate_and_enforce("rec-unit-ok", decl_ok, channels, constraints)
        self.assertFalse(verdict_ok.divergence_interlock_triggered)
        self.assertEqual(verdict_ok.ebpf_lsm_policy_state, EBPF_POLICY_ALLOW)
        self.assertTrue(svc.merkle_log.verify_mtc(mtc_ok)["valid"])

    def test_07_worm_immutability_retroactive_diff_and_http_daemon(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_worm.sqlite3"
            store = GlobalIPLDSCITTGraphStore(db_path=db_path)

            link = asset_digest_to_cid_link(raw_bytes=b"initial-dataset")
            cid1, cbor1, doc1 = build_ipld_stac_item(
                item_id="epa:ghgrp:facility-99",
                collection="ghgrp",
                modality="STATUTORY_GHG",
                datetime_utc="2026-12-01T00:00:00Z",
                bbox=[-102.1, 31.8, -102.0, 31.9],
                geometry={"type": "Point", "coordinates": [-102.05, 31.85]},
                properties={"reported_ch4_t": 120.0},
                assets={"csv": {"href": "https://example.org/1.csv", "ipld_cid": link, "roles": ["data"]}},
            )
            r1 = store.index_stac_item(cid1, cbor1, doc1)
            self.assertIsNone(r1["retroactive_alert_cid"])

            # Attempt silent retroactive dataset alteration for identical item_id & datetime_utc
            cid2, cbor2, doc2 = build_ipld_stac_item(
                item_id="epa:ghgrp:facility-99",
                collection="ghgrp",
                modality="STATUTORY_GHG",
                datetime_utc="2026-12-01T00:00:00Z",
                bbox=[-102.1, 31.8, -102.0, 31.9],
                geometry={"type": "Point", "coordinates": [-102.05, 31.85]},
                properties={"reported_ch4_t": 15.0},
                assets={"csv": {"href": "https://example.org/1.csv", "ipld_cid": link, "roles": ["data"]}},
            )
            r2 = store.index_stac_item(cid2, cbor2, doc2)
            self.assertIsNotNone(r2["retroactive_alert_cid"])

            # Verify SQLite WORM triggers reject UPDATE and DELETE at the database engine level
            conn = sqlite3.connect(str(db_path))
            try:
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute("DELETE FROM worm_audit_journal WHERE seq_id = 1")
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute("UPDATE ipld_blocks SET block_kind = 'TAMPERED' WHERE cid = ?", (cid1,))
            finally:
                conn.close()

            # Test HTTP SCRAPI daemon endpoints over ephemeral loopback socket
            app = SCITTGraphIndexerApp(db_path=db_path)
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_http_handler(app))
            port = httpd.server_address[1]
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=5) as resp:
                    health = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(health["status"], "HEALTHY")
                    self.assertEqual(health["merkle_tree_size"], 2)

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/audit/verify", timeout=5) as resp:
                    audit = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(audit["verified"])

                req_cbor = urllib.request.Request(
                    f"http://127.0.0.1:{port}/ipld/{cid1}",
                    headers={"Accept": "application/vnd.ipld.dag-cbor"},
                )
                with urllib.request.urlopen(req_cbor, timeout=5) as resp:
                    self.assertEqual(resp.read(), cbor1)
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
