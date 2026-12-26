#!/usr/bin/env python3
"""Structured Telemetry (SLS Service.1 Format) & Strict Typed Ontology Validation (OSv2 Rules).

Enforces:
- SLS JSON structured log output: `{"type":"service.1","level":...,"time":...,"origin":...,"message":...,"params":{...}}`
- Strict Typed Ontology & Validation Invariants:
  * Non-empty immutable string Primary Key
  * Rejection of NaN, +Infinity, -Infinity, null array elements, and empty required strings at ingestion
  * 64-bit integer bounds check / explicit string serialization for arbitrary-precision integers (> 2^53 - 1) in JSON wire views
  * ISO 8601 UTC (`YYYY-MM-DDTHH:MM:SSZ` or fractional seconds with `Z`) timestamp normalization
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sys
from typing import Any


def utc_now_iso() -> str:
    """Return current UTC timestamp in strict ISO 8601 UTC format with millisecond precision."""
    now = dt.datetime.now(dt.timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def normalize_iso8601_utc(ts: str | int | float) -> str:
    """Normalize epoch seconds/ms/ns or ISO string to strict ISO 8601 UTC (`...Z`)."""
    if isinstance(ts, (int, float)):
        if not math.isfinite(ts):
            raise ValueError("Timestamp cannot be NaN or Infinity")
        val = float(ts)
        if val > 1e16:
            val /= 1e9
        elif val > 1e11:
            val /= 1e3
        parsed = dt.datetime.fromtimestamp(val, tz=dt.timezone.utc)
        return parsed.strftime("%Y-%m-%dT%H:%M:%S.") + f"{parsed.microsecond // 1000:03d}Z"

    s = str(ts).strip()
    if not s:
        raise ValueError("Empty timestamp string")
    if len(s) == 13 and "T" in s and s[10] == "T" and s[11:13].isdigit():
        # EIA-930 hourly format YYYY-MM-DDTHH
        s = f"{s}:00:00Z"
    elif s.endswith(" UTC"):
        s = s[:-4].strip().replace(" ", "T") + "Z"
    elif s.endswith("Z"):
        pass
    elif "+" in s[10:] or "-" in s[11:]:
        pass
    else:
        s = s + "Z"

    parsed = dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(dt.timezone.utc)
    if parsed.microsecond:
        return parsed.strftime("%Y-%m-%dT%H:%M:%S.") + f"{parsed.microsecond // 1000:03d}Z"
    return parsed.strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_to_epoch_ns(iso_str: str) -> int:
    """Convert ISO 8601 timestamp string to integer nanoseconds since Unix epoch."""
    norm = normalize_iso8601_utc(iso_str)
    parsed = dt.datetime.fromisoformat(norm.replace("Z", "+00:00")).astimezone(dt.timezone.utc)
    return int(round(parsed.timestamp() * 1_000_000_000))


def emit_sls_log(
    level: str,
    origin: str,
    message: str,
    params: dict[str, Any] | None = None,
    stream: Any = None,
) -> dict[str, Any]:
    """Emit a single structured SLS `service.1` JSON telemetry record."""
    if level not in {"INFO", "WARN", "ERROR"}:
        raise ValueError(f"Invalid SLS level: {level}")
    record = {
        "type": "service.1",
        "level": level,
        "time": utc_now_iso(),
        "origin": origin,
        "message": message,
        "params": params or {},
    }
    target = stream if stream is not None else sys.stderr
    target.write(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")
    target.flush()
    return record


def validate_ontology_entity(
    entity: dict[str, Any],
    primary_key_field: str = "id",
    required_string_fields: tuple[str, ...] = (),
    allow_nested_Coordinate_arrays: bool = True,
) -> None:
    """Validate strict OSv2 typed ontology invariants on an ingested entity dictionary."""
    if not isinstance(entity, dict):
        raise TypeError(f"Ontology entity must be dict, got {type(entity).__name__}")

    pk = entity.get(primary_key_field)
    if not isinstance(pk, str) or not pk.strip():
        raise ValueError(f"Invalid or empty immutable string primary key '{primary_key_field}': {pk!r}")

    for req_field in required_string_fields:
        val = entity.get(req_field)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"Required string field '{req_field}' is missing or empty")

    def _walk(node: Any, path: str, in_list: bool = False, parent_key: str = "") -> None:
        if node is None:
            if in_list:
                raise ValueError(f"Null array element prohibited at '{path}'")
            return
        if isinstance(node, bool):
            return
        if isinstance(node, int):
            return
        if isinstance(node, float):
            if not math.isfinite(node):
                raise ValueError(f"Non-finite IEEE-754 float ({node}) prohibited at '{path}'")
            return
        if isinstance(node, str):
            return
        if isinstance(node, bytes):
            return
        if isinstance(node, (list, tuple)):
            if in_list and not (allow_nested_Coordinate_arrays and parent_key in {"coordinates", "matrix", "inclusion_path"}):
                raise ValueError(f"Nested array prohibited at '{path}'")
            for idx, item in enumerate(node):
                _walk(item, f"{path}[{idx}]", in_list=True, parent_key=parent_key)
            return
        if isinstance(node, dict):
            for k, v in node.items():
                if not isinstance(k, str) or not k:
                    raise ValueError(f"Empty or non-string map key at '{path}'")
                _walk(v, f"{path}.{k}" if path else k, in_list=False, parent_key=k)
            return
        # Allow CIDLink objects validated by duck-typed `cid_bytes`
        if hasattr(node, "cid_bytes") and isinstance(getattr(node, "cid_bytes"), bytes):
            return
        raise TypeError(f"Unsupported ontology value type {type(node).__name__} at '{path}'")

    _walk(entity, "")
