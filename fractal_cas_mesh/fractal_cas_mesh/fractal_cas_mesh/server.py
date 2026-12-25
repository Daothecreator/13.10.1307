from __future__ import annotations

import json
import mimetypes
from collections import deque
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .cas import MerkleNode, canonical_decode
from .ontology import InferenceEngine, commit_verified_universe, evolve_universe
from .p2p import P2PNode
from .pipeline import run_bounded_pipeline
from .presets import get_builtin_universes
from .storage import LocalCASStore
from .synthesis import (
    probe_coordinate,
    search_semantic_coordinate_space,
    synthesize_spatial_tile,
    unfold_semantic_subtree,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _json_reply(handler: BaseHTTPRequestHandler, code: int, obj: Any) -> None:
    raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(raw)))
    handler.end_headers()
    handler.wfile.write(raw)


def _inspect_dag(store: LocalCASStore, root_cid: str) -> Dict[str, Any]:
    queue = deque([root_cid])
    visited: Set[str] = set()
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, str]] = []
    while queue:
        cid = queue.popleft()
        if cid in visited:
            continue
        visited.add(cid)
        blk = store.get_raw_block(cid)
        if blk is None:
            nodes.append({"cid": cid, "kind": "missing", "size_bytes": 0})
            continue
        codec, kind, payload = blk
        entry: Dict[str, Any] = {
            "cid": cid,
            "codec": codec,
            "kind": kind,
            "size_bytes": len(payload),
        }
        if codec == "dag-json":
            doc = canonical_decode(payload)
            if isinstance(doc, dict) and "kind" in doc and "body" in doc:
                mnode = MerkleNode.from_payload(payload, expected_cid=cid)
                entry["body"] = mnode.body
                entry["links"] = list(mnode.links)
                for child in mnode.links:
                    edges.append({"parent": cid, "child": child})
                    if child not in visited:
                        queue.append(child)
            else:
                entry["body"] = doc
        nodes.append(entry)
    return {
        "root_cid": root_cid,
        "node_count": len(nodes),
        "total_bytes": sum(n["size_bytes"] for n in nodes),
        "nodes": nodes,
        "edges": edges,
    }


def create_fullstack_node(
    db_path: str | Path,
    host: str = "127.0.0.1",
    port: int = 0,
    node_id: Optional[str] = None,
    seed_presets: bool = False,
) -> P2PNode:
    store = LocalCASStore(db_path, node_id=node_id)
    if seed_presets and not store.list_pins():
        for u in get_builtin_universes():
            commit_verified_universe(store, u)

    def handle_get(handler: BaseHTTPRequestHandler, full_path: str) -> bool:
        path = full_path.split("?", 1)[0]
        if path == "/" or path == "/index.html":
            file_path = STATIC_DIR / "index.html"
            if file_path.exists():
                raw = file_path.read_bytes()
                handler.send_response(200)
                handler.send_header("Content-Type", "text/html; charset=utf-8")
                handler.send_header("Content-Length", str(len(raw)))
                handler.end_headers()
                handler.wfile.write(raw)
                return True

        if path.startswith("/static/"):
            rel = path[len("/static/") :]
            target = (STATIC_DIR / rel).resolve()
            if target.is_file() and STATIC_DIR.resolve() in target.parents:
                raw = target.read_bytes()
                ctype, _ = mimetypes.guess_type(str(target))
                handler.send_response(200)
                handler.send_header("Content-Type", ctype or "application/octet-stream")
                handler.send_header("Content-Length", str(len(raw)))
                handler.end_headers()
                handler.wfile.write(raw)
                return True

        if path == "/api/universes":
            pins = store.list_pins()
            out = []
            for p in pins:
                unode = store.get_node(p["cid"]) if store.has_block(p["cid"]) else None
                if unode and unode.kind == "universe_root":
                    proof = store.get_node(unode.body["proof_cid"])
                    out.append(
                        {
                            "pin_key": p["pin_key"],
                            "cid": p["cid"],
                            "name": unode.body["name"],
                            "version": unode.body.get("version", 1),
                            "generator_cids": unode.body.get("generator_cids", []),
                            "derived_count": len(proof.body["derived_facts"]) if proof else 0,
                            "origin_node": p["origin_node"],
                            "lamport": p["lamport"],
                        }
                    )
            _json_reply(handler, 200, {"node_id": store.node_id, "universes": out})
            return True

        if path == "/api/presets":
            _json_reply(handler, 200, {"presets": get_builtin_universes()})
            return True

        if path.startswith("/api/dag/"):
            cid = path[len("/api/dag/") :]
            _json_reply(handler, 200, _inspect_dag(store, cid))
            return True

        if path == "/api/p2p/mesh":
            st = store.stats()
            st["url"] = node.url
            st["peers"] = store.list_peers()
            st["events"] = store.list_events(limit=25)
            _json_reply(handler, 200, st)
            return True

        return False

    def handle_post(handler: BaseHTTPRequestHandler, full_path: str, raw_body: bytes) -> bool:
        path = full_path.split("?", 1)[0]
        try:
            body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
        except Exception as exc:
            _json_reply(handler, 400, {"error": f"Invalid JSON body: {exc}"})
            return True

        try:
            if path == "/api/universes/verify":
                report = InferenceEngine().verify_universe(body)
                _json_reply(handler, 200, report.to_dict())
                return True

            if path == "/api/universes":
                pin_key = body.pop("pin_key", None)
                root_cid, report = commit_verified_universe(store, body, pin_key=pin_key)
                _json_reply(
                    handler,
                    201,
                    {"root_cid": root_cid, "report": report.to_dict()},
                )
                return True

            if path == "/api/universes/seed":
                seeded = []
                for u in get_builtin_universes():
                    rcid, _ = commit_verified_universe(store, u)
                    seeded.append({"name": u["name"], "root_cid": rcid})
                _json_reply(handler, 201, {"seeded": seeded})
                return True

            if path.startswith("/api/universes/") and path.endswith("/evolve"):
                cid = path[len("/api/universes/") : -len("/evolve")]
                new_cid, report = evolve_universe(
                    store,
                    cid,
                    additional_axioms=body.get("additional_axioms"),
                    additional_rules=body.get("additional_rules"),
                )
                _json_reply(handler, 201, {"root_cid": new_cid, "report": report.to_dict()})
                return True

            if path == "/api/synthesize/tile":
                res = synthesize_spatial_tile(
                    store,
                    cid=str(body["cid"]),
                    cx=body.get("cx", "0.0"),
                    cy=body.get("cy", "0.0"),
                    zoom=body.get("zoom", "1.0"),
                    width=int(body.get("width", 128)),
                    height=int(body.get("height", 128)),
                    max_iter=int(body.get("max_iter", 200)),
                )
                if not body.get("include_field", False):
                    res.pop("field", None)
                _json_reply(handler, 200, res)
                return True

            if path == "/api/synthesize/probe":
                res = probe_coordinate(
                    store,
                    cid=str(body["cid"]),
                    x_str=str(body.get("x", "0.0")),
                    y_str=str(body.get("y", "0.0")),
                    max_iter=int(body.get("max_iter", 400)),
                )
                _json_reply(handler, 200, res)
                return True

            if path == "/api/synthesize/semantic":
                res = unfold_semantic_subtree(
                    store,
                    cid=str(body["cid"]),
                    start_path=str(body.get("start_path", "")),
                    rel_depth=int(body.get("rel_depth", 2)),
                )
                _json_reply(handler, 200, res)
                return True

            if path == "/api/synthesize/semantic_search":
                res = search_semantic_coordinate_space(
                    store,
                    cid=str(body["cid"]),
                    query_vector=body["query_vector"],
                    max_depth=int(body.get("max_depth", 6)),
                    beam_width=int(body.get("beam_width", 4)),
                )
                _json_reply(handler, 200, res)
                return True

            if path == "/api/pipeline/run":
                spec = dict(body["spec"])
                universe_cid = body.get("universe_cid") or spec.get("universe_cid")
                count = int(body.get("stream_count", 250))
                if count < 1 or count > 100000:
                    raise ValueError("stream_count must be in [1, 100000]")

                def _coord_gen():
                    for i in range(count):
                        t = (i % 50) / 50.0
                        yield {
                            "seq": i,
                            "x": -0.75 + 0.35 * (t - 0.5),
                            "y": 0.1 + 0.35 * (t - 0.5),
                            "zoom": 10 if i % 3 != 0 else 5000,
                            "path": f"{i % 3}.{(i // 3) % 3}",
                        }

                res = run_bounded_pipeline(
                    store,
                    spec=spec,
                    source=_coord_gen(),
                    universe_cid=universe_cid,
                    sample_window=int(body.get("sample_window", 5)),
                )
                _json_reply(handler, 200, res)
                return True

            if path == "/api/p2p/connect":
                peer_url = str(body["peer_url"])
                res = node.connect_peer(peer_url)
                _json_reply(handler, 200, res)
                return True

            if path == "/api/p2p/sync":
                res = node.sync_with_mesh()
                _json_reply(handler, 200, res)
                return True

            if path == "/api/p2p/replicate":
                root_cid = str(body["root_cid"])
                res = node.replicate_dag_to_peers(root_cid)
                _json_reply(handler, 200, res)
                return True
        except ValueError as exc:
            _json_reply(handler, 400, {"error": str(exc)})
            return True
        except KeyError as exc:
            _json_reply(handler, 404, {"error": str(exc)})
            return True
        except Exception as exc:
            _json_reply(handler, 500, {"error": str(exc)})
            return True

        return False

    node = P2PNode(
        store=store,
        host=host,
        port=port,
        extra_get_handler=handle_get,
        extra_post_handler=handle_post,
    )
    return node
