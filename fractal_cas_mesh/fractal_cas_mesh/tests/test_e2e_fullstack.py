from __future__ import annotations

import json
import sqlite3
import tempfile
import tracemalloc
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from fractal_cas_mesh.cas import (
    CASIntegrityError,
    MerkleNode,
    canonical_encode,
    reassemble_shards,
    shard_payload,
)
from fractal_cas_mesh.ontology import (
    InferenceEngine,
    commit_verified_universe,
    evolve_universe,
)
from fractal_cas_mesh.pipeline import run_bounded_pipeline
from fractal_cas_mesh.presets import get_builtin_universes
from fractal_cas_mesh.server import create_fullstack_node
from fractal_cas_mesh.storage import LocalCASStore
from fractal_cas_mesh.synthesis import (
    probe_coordinate,
    search_semantic_coordinate_space,
    synthesize_spatial_tile,
    unfold_semantic_node,
    unfold_semantic_subtree,
)


def _http_get(url: str):
    with urllib.request.urlopen(url, timeout=3.0) as r:
        return r.status, r.read()


def _http_post(url: str, obj: dict):
    req = urllib.request.Request(
        url,
        data=json.dumps(obj).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5.0) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


class FullStackE2ETest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_01_cas_integrity_and_sharding(self) -> None:
        n1 = MerkleNode(kind="axiom_bundle", body={"b": 2, "a": 1})
        n2 = MerkleNode(kind="axiom_bundle", body={"a": 1, "b": 2})
        self.assertEqual(n1.cid, n2.cid)

        raw = b"deterministic-fractal-payload-" * 80
        manifest, chunks = shard_payload(raw, chunk_size=300, original_codec="raw")
        self.assertGreater(len(chunks), 5)

        lookup = {cid: data for cid, data in chunks}
        self.assertEqual(reassemble_shards(manifest, lookup), raw)

        # Corrupt 1 byte in one chunk -> must fail cryptographic verification
        bad_cid, bad_bytes = chunks[0]
        lookup[bad_cid] = b"X" + bad_bytes[1:]
        with self.assertRaises(CASIntegrityError):
            reassemble_shards(manifest, lookup)

    def test_02_sqlite_wal_worm_and_crdt(self) -> None:
        db = self.tmp_dir / "worm.db"
        store = LocalCASStore(db, node_id="node-worm")
        mode = store._conn.execute("PRAGMA journal_mode;").fetchone()[0]
        self.assertEqual(mode.lower(), "wal")

        cid = store.put_raw_block(b"immutable-block", codec="raw", kind="raw_chunk")
        store.pin_root("universe/test", cid)

        # Direct SQL UPDATE/DELETE on WORM tables must abort
        with self.assertRaises(sqlite3.DatabaseError) as ctx1:
            store._conn.execute("UPDATE cas_blocks SET payload=X'00' WHERE cid=?", (cid,))
        self.assertIn("WORM_VIOLATION", str(ctx1.exception))

        with self.assertRaises(sqlite3.DatabaseError) as ctx2:
            store._conn.execute("DELETE FROM event_log")
        self.assertIn("WORM_VIOLATION", str(ctx2.exception))

        self.assertEqual(store.get_raw_block(cid)[2], b"immutable-block")

        # Offline CRDT merge convergence (higher lamport wins)
        merged = store.merge_crdt_pins(
            [{"pin_key": "universe/test", "cid": "cidv1-sha256-raw-" + "a" * 64, "lamport": 99, "origin_node": "node-remote"}]
        )
        self.assertEqual(merged, 1)
        self.assertEqual(store.list_pins()[0]["origin_node"], "node-remote")
        store.close()

    def test_03_four_pillar_inference_symbolic_and_rejection(self) -> None:
        engine = InferenceEngine()
        presets = get_builtin_universes()
        mandel_rep = engine.verify_universe(presets[0])
        self.assertTrue(mandel_rep.valid, mandel_rep.violations)
        self.assertTrue(mandel_rep.symbolic_proofs[0]["proved"])
        self.assertIn("fusion_ready(sensor_eo, sensor_sar)", mandel_rep.derived_facts)

        # Reject broken symbolic invariant
        bad_sym = json.loads(json.dumps(presets[0]))
        bad_sym["invariants"]["symbolic"][0]["invariant_expr"] = "x**2 + 3*y**2"
        rep_bad_sym = engine.verify_universe(bad_sym)
        self.assertFalse(rep_bad_sym.valid)
        self.assertTrue(any("Symbolic invariant" in v for v in rep_bad_sym.violations))

        # Reject non-contractive IFS operator (||A||_2 = 1.25 >= 1.0)
        bad_ifs = json.loads(json.dumps(presets[1]))
        bad_ifs["generative_principles"][0]["operators"][0]["matrix"] = [[1.25, 0.0], [0.0, 1.25]]
        rep_bad_ifs = engine.verify_universe(bad_ifs)
        self.assertFalse(rep_bad_ifs.valid)
        self.assertTrue(any("Non-contractive" in v for v in rep_bad_ifs.violations))

        # Reject deontic contradiction (obligatory + forbidden)
        bad_deontic = json.loads(json.dumps(presets[0]))
        bad_deontic["axioms"].append("forbidden(verify_cid)")
        rep_bad_deontic = engine.verify_universe(bad_deontic)
        self.assertFalse(rep_bad_deontic.valid)
        self.assertTrue(any("Deontic conflict" in v for v in rep_bad_deontic.violations))

        # Autonomous evolution (v1 -> v2)
        store = LocalCASStore(self.tmp_dir / "onto.db")
        cid_v1, _ = commit_verified_universe(store, presets[0])
        cid_v2, rep_v2 = evolve_universe(
            store,
            cid_v1,
            additional_rules=[
                {
                    "name": "derive_tactical_tier",
                    "head": "tactical_fusion_tier(?A, ?B, verified)",
                    "body": ["fusion_ready(?A, ?B)", "governed_node(?A)", "governed_node(?B)"],
                }
            ],
        )
        self.assertNotEqual(cid_v1, cid_v2)
        self.assertIn("tactical_fusion_tier(sensor_eo, sensor_sar, verified)", rep_v2.derived_facts)
        store.close()

    def test_04_deep_zoom_synthesis_compression_and_semantic_space(self) -> None:
        store = LocalCASStore(self.tmp_dir / "synth.db")
        presets = get_builtin_universes()
        mandel_cid, _ = commit_verified_universe(store, presets[0])
        sierp_cid, _ = commit_verified_universe(store, presets[1])
        fern_cid, _ = commit_verified_universe(store, presets[2])

        bytes_before = store.stats()["cas_total_bytes"]

        # 1. Mandelbrot float64 + deep mpmath perturbation (zoom=1e13)
        t_std = synthesize_spatial_tile(store, mandel_cid, cx="-0.5", cy="0.0", zoom="1.0", width=96, height=96, max_iter=150)
        self.assertEqual(t_std["precision_mode"], "float64_vectorized")
        self.assertGreater(t_std["compression_telemetry"]["compression_ratio"], 100.0)

        t_deep = synthesize_spatial_tile(
            store,
            mandel_cid,
            cx="-0.743643887037158704752191506114774",
            cy="0.131825904205311970493132056385139",
            zoom="1e13",
            width=64,
            height=64,
            max_iter=3000,
        )
        self.assertEqual(t_deep["precision_mode"], "mpmath_perturbation")
        self.assertGreater(t_deep["stats"]["field_max"] - t_deep["stats"]["field_min"], 1.0)

        probe = probe_coordinate(
            store,
            mandel_cid,
            x_str="-0.743643887037158704752191506114774",
            y_str="0.131825904205311970493132056385139",
            max_iter=300,
        )
        self.assertFalse(probe["escaped"])

        # 2. IFS Deep Zoom (Sierpinski @ zoom=1000 & Barnsley Fern @ zoom=0.3)
        t_sierp = synthesize_spatial_tile(store, sierp_cid, cx="0.0005", cy="0.0005", zoom="1000", width=96, height=96)
        self.assertEqual(t_sierp["precision_mode"], "ifs_right_composition_pruning")
        self.assertGreater(t_sierp["stats"]["nonzero_ratio"], 0.05)

        t_fern = synthesize_spatial_tile(store, fern_cid, cx="0.2", cy="5.0", zoom="0.3", width=96, height=96)
        self.assertGreater(t_fern["stats"]["nonzero_ratio"], 0.03)

        # 3. Self-Similar Semantic Knowledge Space & Beam Search
        deep_node = unfold_semantic_node(store, mandel_cid, "0.2.1.0.2")
        self.assertTrue(deep_node["invariant_check"]["preserved"])
        self.assertLess(deep_node["invariant_check"]["norm_error"], 1e-9)

        subtree = unfold_semantic_subtree(store, mandel_cid, start_path="1", rel_depth=2)
        self.assertEqual(subtree["unfolded_node_count"], 13)

        target_node = unfold_semantic_node(store, mandel_cid, "0.2.1.0")
        found = search_semantic_coordinate_space(
            store, mandel_cid, query_vector=target_node["embedding"], max_depth=5, beam_width=4
        )
        self.assertEqual(found["best_node"]["path"], "0.2.1.0")
        self.assertAlmostEqual(found["best_cosine_similarity"], 1.0, places=4)

        # Zero additional bytes written to CAS during all spatial & semantic synthesis!
        self.assertEqual(store.stats()["cas_total_bytes"], bytes_before)
        store.close()

    def test_05_declarative_streaming_bounded_memory(self) -> None:
        store = LocalCASStore(self.tmp_dir / "pipe.db")
        mandel_cid, _ = commit_verified_universe(store, get_builtin_universes()[0])

        spec = {
            "name": "bounded-stream-router",
            "universe_cid": mandel_cid,
            "stages": [
                {"id": "filter_positive", "op": "filter", "field": "zoom", "cmp": ">=", "value": 1},
                {
                    "id": "route_zoom",
                    "op": "route",
                    "routes": [
                        {"when": {"field": "zoom", "cmp": ">=", "value": 1000}, "channel": "deep"},
                        {"default": "standard"},
                    ],
                },
                {"id": "semantic_step", "op": "unfold_semantic", "channel": "standard"},
                {"id": "guard", "op": "verify_invariant", "channel": "*"},
            ],
        }

        def _huge_stream(n: int):
            for i in range(n):
                yield {
                    "seq": i,
                    "x": -0.5,
                    "y": 0.1,
                    "zoom": 1500 if (i % 4 == 0) else (0 if i % 10 == 9 else 10),
                    "path": f"{i % 3}.{(i // 3) % 3}",
                }

        tracemalloc.start()
        snap_start = tracemalloc.take_snapshot()
        res = run_bounded_pipeline(store, spec, _huge_stream(30000), sample_window=4)
        snap_end = tracemalloc.take_snapshot()
        tracemalloc.stop()

        total_diff = sum(stat.size_diff for stat in snap_end.compare_to(snap_start, "lineno") if stat.size_diff > 0)
        self.assertLess(total_diff, 1_500_000)
        self.assertEqual(res["processed_count"], 27000)
        self.assertEqual(res["channel_counts"]["deep"], 7500)
        self.assertEqual(res["channel_counts"]["standard"], 19500)
        store.close()

    def test_06_p2p_mesh_failover_sharded_recovery_and_web_api(self) -> None:
        node_a = create_fullstack_node(self.tmp_dir / "node_a.db", node_id="node-A", seed_presets=True)
        node_b = create_fullstack_node(self.tmp_dir / "node_b.db", node_id="node-B")
        node_c = create_fullstack_node(self.tmp_dir / "node_c.db", node_id="node-C")
        node_d = create_fullstack_node(self.tmp_dir / "node_d.db", node_id="node-D")

        try:
            node_a.start()
            url_b = node_b.start()
            url_c = node_c.start()
            url_d = node_d.start()

            node_a.connect_peer(url_b)
            node_a.connect_peer(url_c)
            node_b.connect_peer(url_c)

            pins_a = node_a.store.list_pins()
            self.assertGreaterEqual(len(pins_a), 3)
            mandel_root = next(p["cid"] for p in pins_a if p["pin_key"] == "universe/mandelbrot-semantic-atlas")
            sierp_root = next(p["cid"] for p in pins_a if p["pin_key"] == "universe/sierpinski-contractive-ifs")

            for pin in pins_a:
                node_a.replicate_dag_to_peers(pin["cid"])

            big_payload = canonical_encode({"matrix": list(range(500)), "tag": "sharded-geoint-rule"})
            shard_info = node_a.distribute_sharded_block(big_payload, chunk_size=200, replicas_per_chunk=2)
            manifest_cid = shard_info["manifest_cid"]

            ref_tile = synthesize_spatial_tile(node_a.store, mandel_root, cx="-0.74", cy="0.13", zoom="8", width=64, height=64)
            ref_sem = unfold_semantic_node(node_a.store, mandel_root, "2.1.0")

            # HARD SHUTDOWN OF NODE A
            node_a.stop()
            node_a.store.close()

            # Brand-new Node D connects ONLY to surviving Node B (discovers C transitively via gossip)
            node_d.connect_peer(url_b)
            sync_report = node_d.sync_with_mesh()
            self.assertEqual(len(sync_report["synced_roots"]), len(pins_a))
            self.assertEqual(sync_report["failed_roots"], [])

            recovered_bytes = node_d.reconstruct_sharded_payload(manifest_cid)
            self.assertEqual(recovered_bytes, big_payload)

            d_tile = synthesize_spatial_tile(node_d.store, mandel_root, cx="-0.74", cy="0.13", zoom="8", width=64, height=64)
            d_sem = unfold_semantic_node(node_d.store, mandel_root, "2.1.0")
            self.assertEqual(d_tile["tile_sha256"], ref_tile["tile_sha256"])
            self.assertEqual(d_sem["node_digest"], ref_sem["node_digest"])

            # Full-stack HTTP Web UI & REST API verification on surviving Node D
            st_html, html_bytes = _http_get(f"{url_d}/")
            self.assertEqual(st_html, 200)
            self.assertIn(b"AetherCAS", html_bytes)

            st_js, js_bytes = _http_get(f"{url_d}/static/app.js")
            self.assertEqual(st_js, 200)
            self.assertIn(b"/api/synthesize/tile", js_bytes)

            st_api, tile_api = _http_post(
                f"{url_d}/api/synthesize/tile",
                {"cid": sierp_root, "cx": "0.5", "cy": "0.4", "zoom": "2.0", "width": 64, "height": 64},
            )
            self.assertEqual(st_api, 200)
            self.assertTrue(len(tile_api["png_base64"]) > 100)

            st_sem, sem_api = _http_post(
                f"{url_d}/api/synthesize/semantic",
                {"cid": mandel_root, "start_path": "0", "rel_depth": 2},
            )
            self.assertEqual(st_sem, 200)
            self.assertEqual(sem_api["unfolded_node_count"], 13)

            st_dag, dag_bytes = _http_get(f"{url_d}/api/dag/{manifest_cid}")
            self.assertEqual(st_dag, 200)
            dag_json = json.loads(dag_bytes.decode("utf-8"))
            self.assertGreater(dag_json["node_count"], 5)

            st_pipe, pipe_api = _http_post(
                f"{url_d}/api/pipeline/run",
                {
                    "universe_cid": mandel_root,
                    "stream_count": 120,
                    "spec": {
                        "name": "http-pipe",
                        "stages": [
                            {"id": "f1", "op": "filter", "field": "zoom", "cmp": ">=", "value": 1},
                            {"id": "s1", "op": "unfold_semantic", "channel": "*"},
                            {"id": "v1", "op": "verify_invariant", "channel": "*"},
                        ],
                    },
                },
            )
            self.assertEqual(st_pipe, 200)
            self.assertEqual(pipe_api["processed_count"], 120)
        finally:
            for n in (node_a, node_b, node_c, node_d):
                try:
                    n.stop()
                except Exception:
                    pass
                try:
                    n.store.close()
                except Exception:
                    pass


if __name__ == "__main__":
    unittest.main()
