from __future__ import annotations

import argparse
import json
import signal
import sys
import time
from pathlib import Path

from .ontology import commit_verified_universe, evolve_universe
from .pipeline import run_bounded_pipeline
from .presets import get_builtin_universes
from .server import create_fullstack_node
from .storage import LocalCASStore
from .synthesis import (
    search_semantic_coordinate_space,
    synthesize_spatial_tile,
    unfold_semantic_subtree,
)


def cmd_init(args: argparse.Namespace) -> int:
    store = LocalCASStore(args.db, node_id=args.node_id)
    if args.seed:
        roots = []
        for u in get_builtin_universes():
            cid, rep = commit_verified_universe(store, u)
            roots.append({"name": u["name"], "root_cid": cid, "derived": len(rep.derived_facts)})
        print(json.dumps({"initialized": args.db, "node_id": store.node_id, "seeded": roots}, indent=2))
    else:
        print(json.dumps(store.stats(), indent=2))
    store.close()
    return 0


def cmd_commit(args: argparse.Namespace) -> int:
    data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    store = LocalCASStore(args.db)
    cid, report = commit_verified_universe(store, data)
    print(json.dumps({"root_cid": cid, "report": report.to_dict()}, indent=2))
    store.close()
    return 0


def cmd_evolve(args: argparse.Namespace) -> int:
    store = LocalCASStore(args.db)
    new_cid, report = evolve_universe(store, args.cid)
    print(json.dumps({"evolved_root_cid": new_cid, "report": report.to_dict()}, indent=2))
    store.close()
    return 0


def cmd_synthesize(args: argparse.Namespace) -> int:
    store = LocalCASStore(args.db)
    res = synthesize_spatial_tile(
        store,
        cid=args.cid,
        cx=args.cx,
        cy=args.cy,
        zoom=args.zoom,
        width=args.size,
        height=args.size,
        max_iter=args.max_iter,
    )
    if args.out_png:
        import base64
        Path(args.out_png).write_bytes(base64.b64decode(res["png_base64"]))
    res.pop("png_base64", None)
    res.pop("field", None)
    print(json.dumps(res, indent=2))
    store.close()
    return 0


def cmd_semantic(args: argparse.Namespace) -> int:
    store = LocalCASStore(args.db)
    if args.query_vector:
        vec = json.loads(args.query_vector)
        res = search_semantic_coordinate_space(store, args.cid, vec, max_depth=args.depth)
    else:
        res = unfold_semantic_subtree(store, args.cid, start_path=args.path, rel_depth=args.depth)
    print(json.dumps(res, indent=2))
    store.close()
    return 0


def cmd_pipeline(args: argparse.Namespace) -> int:
    store = LocalCASStore(args.db)
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    count = int(args.count)

    def _stream():
        for i in range(count):
            t = (i % 50) / 50.0
            yield {
                "seq": i,
                "x": -0.75 + 0.35 * (t - 0.5),
                "y": 0.1 + 0.35 * (t - 0.5),
                "zoom": 1500 if (i % 4 == 0) else (0 if i % 10 == 9 else 10),
                "path": f"{i % 3}.{(i // 3) % 3}",
            }

    res = run_bounded_pipeline(store, spec=spec, source=_stream(), universe_cid=args.cid)
    print(json.dumps(res, indent=2))
    store.close()
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    node = create_fullstack_node(
        db_path=args.db,
        host=args.host,
        port=args.port,
        node_id=args.node_id,
        seed_presets=args.seed,
    )
    url = node.start()
    for peer in args.peers:
        node.connect_peer(peer)
    if args.peers:
        node.sync_with_mesh()
    print(json.dumps({"listening": url, "node_id": node.node_id, "peers": node.store.list_peers()}, indent=2), flush=True)

    stop_flag = False

    def _sig(_signum, _frame):
        nonlocal stop_flag
        stop_flag = True

    signal.signal(signal.SIGINT, _sig)
    signal.signal(signal.SIGTERM, _sig)
    while not stop_flag:
        time.sleep(0.3)
    node.stop()
    node.store.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="aethercas", description="Local-First Procedural & Self-Similar P2P CAS Mesh")
    sub = p.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init")
    p_init.add_argument("--db", default="./node.db")
    p_init.add_argument("--node-id", default=None)
    p_init.add_argument("--seed", action="store_true")
    p_init.set_defaults(func=cmd_init)

    p_commit = sub.add_parser("commit")
    p_commit.add_argument("--db", default="./node.db")
    p_commit.add_argument("--file", required=True)
    p_commit.set_defaults(func=cmd_commit)

    p_evolve = sub.add_parser("evolve")
    p_evolve.add_argument("--db", default="./node.db")
    p_evolve.add_argument("--cid", required=True)
    p_evolve.set_defaults(func=cmd_evolve)

    p_synth = sub.add_parser("synthesize")
    p_synth.add_argument("--db", default="./node.db")
    p_synth.add_argument("--cid", required=True)
    p_synth.add_argument("--cx", default="-0.7436438870371587")
    p_synth.add_argument("--cy", default="0.13182590420531197")
    p_synth.add_argument("--zoom", default="1.5")
    p_synth.add_argument("--size", type=int, default=128)
    p_synth.add_argument("--max-iter", type=int, default=200)
    p_synth.add_argument("--out-png", default=None)
    p_synth.set_defaults(func=cmd_synthesize)

    p_sem = sub.add_parser("semantic")
    p_sem.add_argument("--db", default="./node.db")
    p_sem.add_argument("--cid", required=True)
    p_sem.add_argument("--path", default="")
    p_sem.add_argument("--depth", type=int, default=2)
    p_sem.add_argument("--query-vector", default=None)
    p_sem.set_defaults(func=cmd_semantic)

    p_pipe = sub.add_parser("pipeline")
    p_pipe.add_argument("--db", default="./node.db")
    p_pipe.add_argument("--spec", required=True)
    p_pipe.add_argument("--cid", default=None)
    p_pipe.add_argument("--count", type=int, default=1000)
    p_pipe.set_defaults(func=cmd_pipeline)

    p_serve = sub.add_parser("serve")
    p_serve.add_argument("--db", default="./node.db")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8080)
    p_serve.add_argument("--node-id", default=None)
    p_serve.add_argument("--seed", action="store_true")
    p_serve.add_argument("--peer", dest="peers", action="append", default=[])
    p_serve.set_defaults(func=cmd_serve)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
