"""Auto-discovered Plugin 2: RealWorldAPIs Verified MCP + OpenAPI Registry."""
from __future__ import annotations

from typing import Any, Callable, Dict, List

PLUGIN_MANIFEST = {
    "plugin_id": "realworld-apis-registry",
    "version": "1.0.0",
    "domain": "RealWorldAPIs",
    "strap_compartment": "STRAP1:RLI_ALI_CDS",
    "description": "Deterministic router for verified MCP + OpenAPI physical-world APIs from RealWorldAPIs.",
}

# Verified MCP=Yes, OpenAPI=Yes records retrieved from RealWorldAPIs canonical registry
VERIFIED_MCP_APIS: List[Dict[str, Any]] = [
    {"name": "Geoapify", "provider": "Geoapify", "category": "Geospatial", "readiness": 70, "verified_capabilities": 11, "mcp": True, "openapi": True},
    {"name": "HERE Location Services", "provider": "HERE Technologies", "category": "Geospatial", "readiness": 70, "verified_capabilities": 7, "mcp": True, "openapi": True},
    {"name": "Monta Partner API", "provider": "Monta", "category": "Energy", "readiness": 70, "verified_capabilities": 10, "mcp": True, "openapi": True},
    {"name": "OpenWeather", "provider": "OpenWeather", "category": "Weather", "readiness": 70, "verified_capabilities": 14, "mcp": True, "openapi": True},
    {"name": "Planet Data API", "provider": "Planet", "category": "Satellite", "readiness": 70, "verified_capabilities": 4, "mcp": True, "openapi": True},
    {"name": "Samsara API", "provider": "Samsara", "category": "Mobility", "readiness": 70, "verified_capabilities": 16, "mcp": True, "openapi": True},
    {"name": "Shippo API", "provider": "Shippo", "category": "Logistics", "readiness": 70, "verified_capabilities": 11, "mcp": True, "openapi": True},
    {"name": "SkyWatch EarthCache API", "provider": "SkyWatch", "category": "Satellite", "readiness": 70, "verified_capabilities": 7, "mcp": True, "openapi": True},
    {"name": "ThingsBoard REST API", "provider": "ThingsBoard", "category": "IoT", "readiness": 70, "verified_capabilities": 13, "mcp": True, "openapi": True},
    {"name": "Tomorrow.io Weather API", "provider": "Tomorrow.io", "category": "Weather", "readiness": 70, "verified_capabilities": 8, "mcp": True, "openapi": True},
]


def _query_apis(args: Dict[str, Any]) -> Dict[str, Any]:
    category = args.get("category")
    min_caps = int(args.get("min_capabilities", 0))
    matches = [
        api
        for api in VERIFIED_MCP_APIS
        if (category is None or api["category"].lower() == str(category).lower())
        and api["verified_capabilities"] >= min_caps
    ]
    return {"total_matches": len(matches), "apis": matches}


def register_tools() -> Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]]:
    return {
        "realworld_api_catalog": _query_apis,
    }
