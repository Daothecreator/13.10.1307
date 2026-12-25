#!/usr/bin/env python3
"""Deterministic Verification & Zero-Placeholder Audit Suite for TITAN-HOL Stack."""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))

from hol_deontic_merkle_engine import (  # noqa: E402
    App,
    ArrowType,
    BaseType,
    Const,
    DeonticPolicyGate,
    HOLTypeError,
    Lambda,
    RefinementType,
    Var,
    VectorClock,
    WormMerkleLedger,
    beta_normalize,
    compute_cid,
    normalized_compression_distance,
    run_end_to_end_pipeline,
    shannon_entropy_bits,
    typecheck_hol,
    verify_causal_backdoor_dag,
)


class TestTitanHolStack(unittest.TestCase):
    def test_01_cpp20_edge_fusion_binary(self) -> None:
        edge_bin = ROOT / "build" / "geoint_fusion_kernel"
        self.assertTrue(edge_bin.exists(), "Compiled C++20 edge binary missing")
        proc = subprocess.run([str(edge_bin)], check=True, capture_output=True, text=True)
        tracks = json.loads(proc.stdout)
        self.assertEqual(len(tracks), 2)

        t1, t2 = tracks[0], tracks[1]
        self.assertEqual(t1["track_id"], "TRK-2026-0001")
        self.assertEqual(t1["modalities"], ["EO", "IR", "MTI", "SAR"])
        self.assertGreater(t1["fused_confidence"], 0.999)
        self.assertAlmostEqual(t1["shannon_modality_entropy_bits"], 2.0, places=6)
        self.assertLess(t1["interval_radius_m"], 10.0)

        self.assertEqual(t2["track_id"], "TRK-2026-0002")
        self.assertEqual(t2["modalities"], ["EO"])
        self.assertAlmostEqual(t2["shannon_modality_entropy_bits"], 0.0, places=6)

    def test_02_hol_typechecker_and_beta_reduction(self) -> None:
        nat = BaseType("Nat")
        pos_nat = RefinementType(nat, "gt_zero", lambda x: isinstance(x, int) and x > 0)
        identity = Lambda("x", nat, Var("x"))
        five = Const("five", 5, pos_nat)
        app = App(identity, five)

        inferred = typecheck_hol(app, {})
        self.assertEqual(inferred, nat)
        reduced = beta_normalize(app)
        self.assertEqual(reduced, five)

        with self.assertRaises(HOLTypeError):
            bad_zero = Const("zero", 0, pos_nat)
            typecheck_hol(bad_zero, {})

    def test_03_deontic_policy_gate_enforcement(self) -> None:
        valid_track = {
            "track_id": "TRK-VALID",
            "modalities": ["EO", "SAR"],
            "fused_confidence": 0.94,
            "interval_radius_m": 4.2,
        }
        v_ok = DeonticPolicyGate.verify_track(valid_track)
        self.assertEqual(v_ok.deontic_status, "PERMITTED")
        self.assertTrue(v_ok.hol_type_verified)
        self.assertEqual(v_ok.violated_axioms, ())

        single_mod = {
            "track_id": "TRK-SINGLE",
            "modalities": ["EO"],
            "fused_confidence": 0.95,
            "interval_radius_m": 3.0,
        }
        v_prohib = DeonticPolicyGate.verify_track(single_mod)
        self.assertEqual(v_prohib.deontic_status, "PROHIBITED")
        self.assertFalse(v_prohib.hol_type_verified)
        self.assertIn("O2_MULTIMODAL_CORROBORATION_REQUIRED", v_prohib.violated_axioms)

        wide_uncert = {
            "track_id": "TRK-WIDE",
            "modalities": ["EO", "IR"],
            "fused_confidence": 0.91,
            "interval_radius_m": 40.0,
        }
        v_review = DeonticPolicyGate.verify_track(wide_uncert)
        self.assertEqual(v_review.deontic_status, "OBLIGATED_REVIEW")
        self.assertIn("F1_UNCERTAINTY_RADIUS_EXCEEDS_25M", v_review.violated_axioms)

    def test_04_vector_clocks_info_theory_and_causal_backdoor(self) -> None:
        vc_a = VectorClock({"n1": 1, "n2": 0})
        snap_1 = vc_a.snapshot()
        snap_2 = vc_a.tick("n1")
        self.assertTrue(VectorClock.happens_before(snap_1, snap_2))
        self.assertFalse(VectorClock.happens_before(snap_2, snap_1))

        self.assertAlmostEqual(shannon_entropy_bits([1, 1, 1, 1]), 2.0, places=6)
        ncd_same = normalized_compression_distance(b"EO_SAR_MTI_FRAME" * 20, b"EO_SAR_MTI_FRAME" * 20)
        ncd_diff = normalized_compression_distance(b"EO_SAR_MTI_FRAME" * 20, bytes(range(256)))
        self.assertLess(ncd_same, ncd_diff)

        # Weather -> EO_Visibility, Weather -> Detection_Conf, EO_Visibility -> Detection_Conf
        edges = [
            ("Weather", "EO_Visibility"),
            ("Weather", "Detection_Conf"),
            ("EO_Visibility", "Detection_Conf"),
        ]
        self.assertTrue(verify_causal_backdoor_dag(edges, "EO_Visibility", "Detection_Conf", {"Weather"}))
        self.assertFalse(verify_causal_backdoor_dag(edges, "EO_Visibility", "Detection_Conf", set()))

    def test_05_worm_sqlite_immutability_and_ed25519_chain(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test_worm.sqlite3"
            schema_path = ROOT / "storage" / "worm_ledger_sqlite.sql"
            summary = run_end_to_end_pipeline(
                edge_binary=ROOT / "build" / "geoint_fusion_kernel",
                db_path=db_path,
                schema_sql_path=schema_path,
            )
            self.assertTrue(summary["chain_verified"])
            self.assertEqual(summary["total_merkle_nodes"], 4)
            statuses = {t["track_id"]: t["deontic_status"] for t in summary["tracks"]}
            self.assertEqual(statuses["TRK-2026-0001"], "PERMITTED")
            self.assertEqual(statuses["TRK-2026-0002"], "PROHIBITED")

            # Verify WORM immutability triggers abort UPDATE and DELETE with SQLSTATE 55000
            conn = sqlite3.connect(str(db_path))
            try:
                with self.assertRaises(sqlite3.IntegrityError) as ctx_upd:
                    conn.execute("UPDATE merkle_dag_nodes SET lamport_ts = 999 WHERE seq_id = 1")
                self.assertIn("SQLSTATE 55000", str(ctx_upd.exception))

                with self.assertRaises(sqlite3.IntegrityError) as ctx_del:
                    conn.execute("DELETE FROM deontic_verdicts WHERE verdict_id = 1")
                self.assertIn("SQLSTATE 55000", str(ctx_del.exception))
            finally:
                conn.close()

    def test_06_hpc_multicluster_dispatcher_all_9_clusters(self) -> None:
        manifest = json.loads((ROOT / "hpc" / "cluster_orchestration.json").read_text(encoding="utf-8"))
        expected_clusters = {
            "sferical_one", "gefion", "isambard_ai", "lumi", "jupiter",
            "el_capitan", "frontier", "aurora", "berzelius",
        }
        self.assertEqual(set(manifest["clusters"].keys()), expected_clusters)

        script = ROOT / "hpc" / "submit_multicluster.sh"
        for key, cfg in manifest["clusters"].items():
            proc = subprocess.run(
                [str(script), key, "2", "01:00:00"],
                check=True,
                capture_output=True,
                text=True,
            )
            if cfg["scheduler"] == "slurm":
                self.assertIn("#SBATCH --nodes=2", proc.stdout)
            elif cfg["scheduler"] == "flux":
                self.assertIn("#FLUX --nodes=2", proc.stdout)
            elif cfg["scheduler"] == "pbs":
                self.assertIn("#PBS -l select=2:system=aurora", proc.stdout)

    def test_07_zero_placeholder_static_audit(self) -> None:
        forbidden_patterns = [
            re.compile(r"\bTO" + r"DO\b"),
            re.compile(r"\bFIX" + r"ME\b"),
            re.compile(r"\bTB" + r"D\b"),
            re.compile(r"\bNotImplementedError\b"),
            re.compile(r"\bsorry\b"),
        ]
        scan_extensions = {".cpp", ".py", ".sql", ".tla", ".lean", ".sh", ".json", ".scm"}
        for path in ROOT.rglob("*"):
            if path.is_file() and path.suffix in scan_extensions:
                if path.name == "test_suite.py":
                    continue
                content = path.read_text(encoding="utf-8")
                for pat in forbidden_patterns:
                    self.assertIsNone(
                        pat.search(content),
                        f"Forbidden placeholder pattern {pat.pattern} found in {path}",
                    )


if __name__ == "__main__":
    unittest.main()
