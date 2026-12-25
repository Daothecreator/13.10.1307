#!/usr/bin/env python3
"""Subsea Fiber Optics, IXP Peering & BGP Routing Physics Connector.

Integrates:
- Live RIPEstat REST API (`routing-status`, `network-info`, `rpki-validation`)
- Live PeeringDB IXP & Facility Registry (`https://www.peeringdb.com/api/ix`)
- Indexed Subsea Fiber Optic Corridors (`MAREA`, `BRUSA`, `TELXIUS`, `Dunant`, `Grace Hopper`, `2Africa`)
- Silica Optical Fiber Speed-of-Light Geolocation Verifier (v_fiber = c / n_eff ≈ 204,190.5 km/s)
"""

from __future__ import annotations

import json
import urllib.parse
from typing import Any

from core.spatiotemporal._dggs_compat import h3_compat as h3

from core.spatiotemporal.cylinder_engine import SpatiotemporalCylinder, haversine_distance_m
from ingest.base_connector import (
    STATUS_OK_DATA,
    STATUS_OK_EMPTY,
    BaseRealConnector,
    RawCaptureRecord,
)

# Effective group refractive index of ITU-T G.652/G.654 single-mode silica fiber at 1550 nm: n_g ≈ 1.4682
SILICA_FIBER_VELOCITY_KM_S = 299792.458 / 1.4682  # ~204,190.48 km/s

INDEXED_SUBSEA_CABLES: list[dict[str, Any]] = [
    {
        "cable_id": "MAREA",
        "capacity_tbps": 200.0,
        "landings": [
            {"name": "Virginia Beach, US", "lat": 36.8529, "lon": -75.9780},
            {"name": "Sopelana (Bilbao), ES", "lat": 43.3814, "lon": -2.9818},
        ],
    },
    {
        "cable_id": "BRUSA",
        "capacity_tbps": 138.0,
        "landings": [
            {"name": "Virginia Beach, US", "lat": 36.8529, "lon": -75.9780},
            {"name": "San Juan, PR", "lat": 18.4655, "lon": -66.1057},
            {"name": "Rio de Janeiro, BR", "lat": -22.9068, "lon": -43.1729},
        ],
    },
    {
        "cable_id": "TELXIUS_SAM1",
        "capacity_tbps": 40.0,
        "landings": [
            {"name": "Boca Raton, US", "lat": 26.3683, "lon": -80.1289},
            {"name": "Valparaiso, CL", "lat": -33.0472, "lon": -71.6127},
        ],
    },
    {
        "cable_id": "DUNANT",
        "capacity_tbps": 250.0,
        "landings": [
            {"name": "Virginia Beach, US", "lat": 36.8529, "lon": -75.9780},
            {"name": "Saint-Hilaire-de-Riez, FR", "lat": 46.7219, "lon": -1.9456},
        ],
    },
    {
        "cable_id": "GRACE_HOPPER",
        "capacity_tbps": 352.0,
        "landings": [
            {"name": "Bellport (NY), US", "lat": 40.7568, "lon": -72.9393},
            {"name": "Bude, UK", "lat": 50.8266, "lon": -4.5437},
            {"name": "Sopelana (Bilbao), ES", "lat": 43.3814, "lon": -2.9818},
        ],
    },
    {
        "cable_id": "2AFRICA",
        "capacity_tbps": 180.0,
        "landings": [
            {"name": "Barcelona, ES", "lat": 41.3874, "lon": 2.1686},
            {"name": "Marseille, FR", "lat": 43.2965, "lon": 5.3698},
            {"name": "Port Said, EG", "lat": 31.2653, "lon": 32.3019},
            {"name": "Djibouti City, DJ", "lat": 11.5721, "lon": 43.1456},
            {"name": "Cape Town, ZA", "lat": -33.9249, "lon": 18.4241},
        ],
    },
]


def verify_optical_rtt_constraint(
    probe_lat: float,
    probe_lon: float,
    claimed_lat: float,
    claimed_lon: float,
    measured_min_rtt_ms: float,
) -> dict[str, Any]:
    """Verify whether a claimed endpoint location is physically reachable within `measured_min_rtt_ms` in silica fiber."""
    max_one_way_km = 0.5 * (measured_min_rtt_ms / 1000.0) * SILICA_FIBER_VELOCITY_KM_S
    actual_gc_km = haversine_distance_m(probe_lat, probe_lon, claimed_lat, claimed_lon) / 1000.0
    physically_possible = actual_gc_km <= (max_one_way_km + 5.0)  # +5 km clock jitter margin
    return {
        "measured_min_rtt_ms": measured_min_rtt_ms,
        "max_silica_radius_km": round(max_one_way_km, 3),
        "claimed_great_circle_km": round(actual_gc_km, 3),
        "physically_possible": physically_possible,
        "verdict": "CONSISTENT_WITH_FIBER_LIGHTCONE" if physically_possible else "IMPOSSIBLE_VPN_OR_GEO_SPOOF",
    }


def match_nearby_subsea_cables(lat: float, lon: float, threshold_km: float = 350.0) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for cable in INDEXED_SUBSEA_CABLES:
        for landing in cable["landings"]:
            d_km = haversine_distance_m(lat, lon, landing["lat"], landing["lon"]) / 1000.0
            if d_km <= threshold_km:
                h9 = h3.latlng_to_cell(landing["lat"], landing["lon"], 9)
                hits.append(
                    {
                        "cable_id": cable["cable_id"],
                        "capacity_tbps": cable["capacity_tbps"],
                        "landing_station": landing["name"],
                        "landing_lat": landing["lat"],
                        "landing_lon": landing["lon"],
                        "distance_km": round(d_km, 2),
                        "h3_res9_hex": h9,
                    }
                )
    return hits


class SubseaBgpOpticsConnector(BaseRealConnector):
    """Queries live RIPEstat BGP routing state and PeeringDB IXP infrastructure."""

    RIPESTAT_ROUTING_URL = "https://stat.ripe.net/data/routing-status/data.json"
    RIPESTAT_NETINFO_URL = "https://stat.ripe.net/data/network-info/data.json"
    PEERINGDB_IX_URL = "https://www.peeringdb.com/api/ix"

    @classmethod
    def collect(
        cls,
        cylinder: SpatiotemporalCylinder,
        asn_or_ip_list: list[str] | None = None,
        city_hint: str | None = None,
    ) -> list[RawCaptureRecord]:
        captures: list[RawCaptureRecord] = []

        # 1. RIPEstat live BGP routing telemetry for each provided ASN or IP
        resources = [r.strip() for r in (asn_or_ip_list or []) if r.strip()]
        for res in resources[:4]:
            endpoint = cls.RIPESTAT_ROUTING_URL if res.upper().startswith("AS") or res.isdigit() else cls.RIPESTAT_NETINFO_URL
            q = urllib.parse.urlencode({"resource": res, "sourceapp": "ZeroAzimuthForensicEngine"})
            cap = cls.http_fetch(
                connector_id=f"ripestat_bgp_{res.replace('/', '_')}",
                source_name=f"RIPE NCC RIPEstat RIS BGP Telemetry ({res})",
                source_layer="SUBSEA_BGP_OPTICS",
                url=f"{endpoint}?{q}",
                timeout_sec=5.5,
            )
            if 200 <= cap.http_status < 300:
                try:
                    doc = json.loads(cap.raw_bytes.decode("utf-8"))
                    data = doc.get("data") or {}
                    if data:
                        cap.normalized_records = [
                            {
                                "record_id": f"bgp:{res}",
                                "source_layer": "SUBSEA_BGP_OPTICS",
                                "resource": res,
                                "timestamp_utc_ns": cylinder.t_end_utc_ns,
                                "visibility": data.get("visibility"),
                                "announced_space": data.get("announced_space"),
                                "asns": data.get("asns"),
                                "prefix": data.get("prefix"),
                            }
                        ]
                        cap.parsed_count = 1
                        cap.status = STATUS_OK_DATA
                    else:
                        cap.status = STATUS_OK_EMPTY
                except Exception as exc:
                    cap.error_detail = f"RIPEstat parse error: {exc}"
            captures.append(cap)

        # 2. PeeringDB IXP Presence lookup
        ix_params: dict[str, Any] = {"limit": 15}
        if city_hint:
            ix_params["city__icontains"] = city_hint.split(",")[0].strip()
        ix_url = f"{cls.PEERINGDB_IX_URL}?{urllib.parse.urlencode(ix_params)}"
        ix_cap = cls.http_fetch(
            connector_id="peeringdb_ixp_registry",
            source_name="PeeringDB Global Internet Exchange Point (IXP) Registry",
            source_layer="SUBSEA_BGP_OPTICS",
            url=ix_url,
            timeout_sec=5.5,
        )
        if 200 <= ix_cap.http_status < 300:
            try:
                doc = json.loads(ix_cap.raw_bytes.decode("utf-8"))
                rows = doc.get("data") or []
                ix_recs: list[dict[str, Any]] = []
                for row in rows:
                    ix_recs.append(
                        {
                            "record_id": f"peeringdb_ix:{row.get('id')}",
                            "source_layer": "SUBSEA_BGP_OPTICS",
                            "ix_name": row.get("name"),
                            "name_long": row.get("name_long"),
                            "city": row.get("city"),
                            "country": row.get("country"),
                            "net_count": row.get("net_count"),
                            "fac_count": row.get("fac_count"),
                            "timestamp_utc_ns": cylinder.t_end_utc_ns,
                        }
                    )
                ix_cap.normalized_records = ix_recs
                ix_cap.parsed_count = len(ix_recs)
                ix_cap.status = STATUS_OK_DATA if ix_recs else STATUS_OK_EMPTY
            except Exception as exc:
                ix_cap.error_detail = f"PeeringDB parse error: {exc}"
        captures.append(ix_cap)

        return captures
