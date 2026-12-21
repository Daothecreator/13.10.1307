from __future__ import annotations

import hashlib
import operator
from collections import deque
from typing import Any, Callable, Deque, Dict, Iterable, Iterator, List, Optional, Tuple

from .cas import MerkleNode, canonical_encode
from .storage import LocalCASStore
from .synthesis import _resolve_generator, probe_coordinate, unfold_semantic_node


_CMP_OPS: Dict[str, Callable[[Any, Any], bool]] = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "in": lambda a, b: a in b,
    "contains": lambda a, b: b in a,
}


def _eval_predicate(item: Dict[str, Any], pred: Dict[str, Any]) -> bool:
    if not pred or "default" in pred:
        return True
    if "all" in pred:
        return all(_eval_predicate(item, sub) for sub in pred["all"])
    if "any" in pred:
        return any(_eval_predicate(item, sub) for sub in pred["any"])
    field_path = str(pred["field"]).split(".")
    cur: Any = item
    for part in field_path:
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False
    cmp_name = str(pred.get("cmp", "=="))
    if cmp_name not in _CMP_OPS:
        raise ValueError(f"Unsupported comparison operator: {cmp_name!r}")
    return bool(_CMP_OPS[cmp_name](cur, pred["value"]))


def commit_pipeline_spec(store: LocalCASStore, spec: Dict[str, Any]) -> str:
    """Persist declarative dataflow pipeline DAG into immutable CAS."""
    links = []
    if spec.get("universe_cid"):
        links.append(str(spec["universe_cid"]))
    node = MerkleNode(kind="pipeline_spec", body=spec, links=tuple(links))
    cid = store.put_node(node)
    store.append_event("COMMIT_PIPELINE", cid, {"name": spec.get("name", "unnamed-pipeline")})
    return cid


def stream_declarative_pipeline(
    store: LocalCASStore,
    spec: Dict[str, Any],
    source: Iterable[Dict[str, Any]],
    universe_cid: Optional[str] = None,
    window_size: int = 32,
    commit_spec: bool = True,
) -> Iterator[Dict[str, Any]]:
    """
    Lazy, O(1)-memory streaming execution engine for declarative dataflow pipelines.
    Yields transformed records incrementally without materializing the input stream.
    """
    resolved_cid = universe_cid or spec.get("universe_cid")
    if commit_spec:
        commit_pipeline_spec(store, spec)

    stages: List[Dict[str, Any]] = list(spec.get("stages", []))
    sem_cache: Dict[str, Tuple[str, Dict[str, Any], int]] = {}
    probe_cache: Dict[str, Tuple[str, Dict[str, Any], int]] = {}

    for raw_item in source:
        env: Dict[str, Any] = {
            "channel": str(raw_item.get("channel", "default")),
            "data": dict(raw_item),
            "trace": [],
            "dropped": False,
        }
        for stage in stages:
            if env["dropped"]:
                break
            op = stage.get("op")
            target_ch = stage.get("channel", "*")
            if target_ch != "*" and env["channel"] != target_ch:
                continue

            if op == "filter":
                if not _eval_predicate(env["data"], stage):
                    env["dropped"] = True
                    env["trace"].append(f"{stage.get('id', 'filter')}:dropped")
                    break
                env["trace"].append(f"{stage.get('id', 'filter')}:passed")

            elif op == "route":
                matched = False
                for rule in stage.get("routes", []):
                    if "when" in rule and _eval_predicate(env["data"], rule["when"]):
                        env["channel"] = str(rule["channel"])
                        matched = True
                        break
                    if "default" in rule:
                        env["channel"] = str(rule["default"])
                        matched = True
                env["trace"].append(f"{stage.get('id', 'route')}->{env['channel']}")
                if not matched:
                    env["channel"] = "unrouted"

            elif op == "map_transform":
                expr_type = stage.get("transform", "scale_coords")
                if expr_type == "scale_coords":
                    factor = float(stage.get("factor", 1.0))
                    if "x" in env["data"]:
                        env["data"]["x"] = float(env["data"]["x"]) * factor
                    if "y" in env["data"]:
                        env["data"]["y"] = float(env["data"]["y"]) * factor
                elif expr_type == "tag":
                    env["data"][str(stage.get("key", "tag"))] = stage.get("value")
                env["trace"].append(f"{stage.get('id', 'map')}:{expr_type}")

            elif op == "synthesize_probe":
                cid = str(stage.get("universe_cid") or resolved_cid or "")
                if not cid:
                    raise ValueError("synthesize_probe stage requires universe_cid")
                x_val = str(env["data"].get("x", "0.0"))
                y_val = str(env["data"].get("y", "0.0"))
                max_iter = int(stage.get("max_iter", 120))
                if cid not in probe_cache:
                    probe_cache[cid] = _resolve_generator(store, cid, preferred_type="spatial")
                res = probe_coordinate(
                    store, cid, x_val, y_val, max_iter=max_iter, _resolved=probe_cache[cid]
                )
                env["data"]["synthesis"] = res
                env["trace"].append(f"{stage.get('id', 'probe')}:ok")

            elif op == "unfold_semantic":
                cid = str(stage.get("universe_cid") or resolved_cid or "")
                if not cid:
                    raise ValueError("unfold_semantic stage requires universe_cid")
                path_val = str(env["data"].get("path", ""))
                if cid not in sem_cache:
                    sem_cache[cid] = _resolve_generator(store, cid, preferred_type="semantic")
                node = unfold_semantic_node(store, cid, path_val, _resolved=sem_cache[cid])
                env["data"]["semantic"] = node
                env["trace"].append(f"{stage.get('id', 'semantic')}:depth={node['depth']}")

            elif op == "verify_invariant":
                sem = env["data"].get("semantic")
                if sem is not None:
                    if not sem["invariant_check"]["preserved"]:
                        env["dropped"] = True
                        env["data"]["invariant_violation"] = "unit_norm_drift"
                        break
                env["data"]["invariant_verified"] = True
                env["trace"].append(f"{stage.get('id', 'verify')}:ok")

            else:
                raise ValueError(f"Unsupported pipeline stage op: {op!r}")

        if not env["dropped"]:
            yield env


def run_bounded_pipeline(
    store: LocalCASStore,
    spec: Dict[str, Any],
    source: Iterable[Dict[str, Any]],
    universe_cid: Optional[str] = None,
    sample_window: int = 8,
    commit_spec: bool = True,
) -> Dict[str, Any]:
    """
    Consume an arbitrary-length (e.g., 50k+ items) declarative pipeline using strict O(1) memory,
    computing rolling SHA-256 stream digest, channel counts, and bounded tail samples.
    """
    spec_cid = commit_pipeline_spec(store, spec) if commit_spec else None
    tail_samples: Deque[Dict[str, Any]] = deque(maxlen=max(1, sample_window))
    channel_counts: Dict[str, int] = {}
    rolling_hash = hashlib.sha256()
    processed_count = 0

    for item in stream_declarative_pipeline(
        store=store,
        spec=spec,
        source=source,
        universe_cid=universe_cid,
        commit_spec=False,
    ):
        processed_count += 1
        ch = item["channel"]
        channel_counts[ch] = channel_counts.get(ch, 0) + 1
        rolling_hash.update(canonical_encode({"seq": processed_count, "ch": ch, "data": item["data"]}))
        tail_samples.append(item)

    return {
        "pipeline_cid": spec_cid,
        "pipeline_name": spec.get("name", "unnamed-pipeline"),
        "processed_count": processed_count,
        "channel_counts": channel_counts,
        "stream_sha256": rolling_hash.hexdigest(),
        "tail_samples": list(tail_samples),
    }
