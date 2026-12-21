"""Auto-discovered Plugin 3: ZAFLA Subsea Forensics (MAREA, BRUSA, TELXIUS)."""
from __future__ import annotations

import math
import time
from typing import Any, Callable, Dict

PLUGIN_MANIFEST = {
    "plugin_id": "zafla-subsea-corridors",
    "version": "1.0.0",
    "domain": "Connectivity",
    "strap_compartment": "STRAP1:DIFG_SII_SY",
    "description": "MAREA, BRUSA, and TELXIUS submarine optical corridor telemetry with exact Shannon entropy and 64-bit string-safe nanosecond timestamps.",
}

CORRIDORS: Dict[str, Dict[str, Any]] = {
    "MAREA": {
        "corridor_id": "SUBSEA-ATL-MAREA-01",
        "route": "CLS-US-VABEACH -> CLS-ES-SOPELANA",
        "length_km": 6605,
        "cidr": "84.16.0.0/16",
        "design_tbps": 200.0,
        "active_load_tbps": 142.85,
        "base_rtt_ms": 58.42,
    },
    "BRUSA": {
        "corridor_id": "SUBSEA-PAM-BRUSA-02",
        "route": "CLS-BR-RIO -> CLS-BR-FORTALEZA -> CLS-PR-SANJUAN -> CLS-US-VABEACH",
        "length_km": 11000,
        "cidr": "176.52.224.0/19",
        "design_tbps": 138.0,
        "active_load_tbps": 96.40,
        "base_rtt_ms": 104.18,
    },
    "TELXIUS": {
        "corridor_id": "SUBSEA-GLB-TELXIUS-03",
        "route": "CLS-US-MIAMI -> CLS-ES-SOPELANA -> CLS-BR-SANTOS",
        "length_km": 94000,
        "asn": "AS12956",
        "design_tbps": 160.0,
        "active_load_tbps": 118.20,
        "base_rtt_ms": 72.65,
    },
}


def _shannon_entropy_bits(weights: list[float]) -> float:
    total = sum(weights)
    if total <= 0:
        return 0.0
    return -sum((w / total) * math.log2(w / total) for w in weights if w > 0)


def _subsea_telemetry(args: Dict[str, Any]) -> Dict[str, Any]:
    corridor_key = str(args.get("corridor", "ALL")).upper()
    selected = CORRIDORS if corridor_key == "ALL" else {corridor_key: CORRIDORS[corridor_key]}
    loads = [c["active_load_tbps"] for c in selected.values()]
    return {
        "timestamp_ns": str(time.time_ns()),  # 64-bit string-safe against IEEE-754 truncation
        "topology_shannon_entropy_bits": round(_shannon_entropy_bits(loads), 6),
        "corridors": selected,
    }


def register_tools() -> Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]]:
    return {
        "zafla_subsea_telemetry": _subsea_telemetry,
    }
