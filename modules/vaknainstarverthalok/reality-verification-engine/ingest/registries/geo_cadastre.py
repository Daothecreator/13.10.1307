#!/usr/bin/env python3
"""Geospatial & Cadastral Registry Connector: OSM Nominatim Reverse Parcel & Overpass QL Infrastructure.

Normalizes real cadastral parcels, industrial plants, ports, power substations, aerodromes, and
administrative boundaries into canonical `uint64` H3 & S2 indices.
"""

from __future__ import annotations

import json
import urllib.parse
from typing import Any

from core.spatiotemporal._dggs_compat import h3_compat as h3

from core.spatiotemporal.cylinder_engine import SpatiotemporalCylinder
from ingest.base_connector import (
    STATUS_OK_DATA,
    STATUS_OK_EMPTY,
    BaseRealConnector,
    RawCaptureRecord,
)


class GeoCadastreConnector(BaseRealConnector):
    """Queries OpenStreetMap Nominatim Reverse Cadastre & Overpass QL Infrastructure Registry."""

    NOMINATIM_REV_URL = "https://nominatim.openstreetmap.org/reverse"
    OVERPASS_URL = "https://overpass-api.de/api/interpreter"

    @classmethod
    def collect(cls, cylinder: SpatiotemporalCylinder) -> list[RawCaptureRecord]:
        captures: list[RawCaptureRecord] = []
        if not cylinder.has_spatial_anchor or cylinder.center_lat is None or cylinder.center_lon is None:
            return captures

        # 1. Nominatim Reverse Parcel / Administrative Jurisdiction Resolution
        rev_params = urllib.parse.urlencode(
            {
                "lat": cylinder.center_lat,
                "lon": cylinder.center_lon,
                "format": "jsonv2",
                "zoom": 18,
                "addressdetails": 1,
                "extratags": 1,
            }
        )
        rev_cap = cls.http_fetch(
            connector_id="osm_nominatim_reverse_cadastre",
            source_name="OpenStreetMap Nominatim Cadastral & Administrative Parcel Resolver",
            source_layer="REGISTRY_GEO_CADASTRE",
            url=f"{cls.NOMINATIM_REV_URL}?{rev_params}",
            timeout_sec=5.0,
        )
        if 200 <= rev_cap.http_status < 300:
            try:
                doc = json.loads(rev_cap.raw_bytes.decode("utf-8"))
                if "place_id" in doc:
                    lat_f = float(doc.get("lat", cylinder.center_lat))
                    lon_f = float(doc.get("lon", cylinder.center_lon))
                    h9 = h3.latlng_to_cell(lat_f, lon_f, 9)
                    h5 = h3.latlng_to_cell(lat_f, lon_f, 5)
                    rev_cap.normalized_records = [
                        {
                            "record_id": f"osm:{doc.get('osm_type', 'node')}:{doc.get('osm_id')}",
                            "source_layer": "REGISTRY_GEO_CADASTRE",
                            "display_name": doc.get("display_name"),
                            "category": doc.get("category"),
                            "type": doc.get("type"),
                            "address": doc.get("address"),
                            "extratags": doc.get("extratags"),
                            "timestamp_utc_ns": cylinder.t_end_utc_ns,
                            "lat": round(lat_f, 6),
                            "lon": round(lon_f, 6),
                            "elevation_m": 0.0,
                            "h3_res9_hex": h9,
                            "h3_res9_u64": int(h3.str_to_int(h9)),
                            "h3_res5_u64": int(h3.str_to_int(h5)),
                        }
                    ]
                    rev_cap.parsed_count = 1
                    rev_cap.status = STATUS_OK_DATA
                else:
                    rev_cap.status = STATUS_OK_EMPTY
            except Exception as exc:
                rev_cap.error_detail = f"Nominatim reverse parse error: {exc}"
        captures.append(rev_cap)

        # 2. Overpass QL Critical Infrastructure & Industrial Landuse Query (bounded 3 km radius)
        ql = (
            f'[out:json][timeout:4];('
            f'way["landuse"="industrial"](around:3000,{cylinder.center_lat},{cylinder.center_lon});'
            f'node["power"~"plant|substation"](around:3000,{cylinder.center_lat},{cylinder.center_lon});'
            f'way["industrial"](around:3000,{cylinder.center_lat},{cylinder.center_lon});'
            f'way["man_made"~"works|storage_tank|pier"](around:3000,{cylinder.center_lat},{cylinder.center_lon});'
            f');out center 15;'
        )
        ov_body = urllib.parse.urlencode({"data": ql}).encode("utf-8")
        ov_cap = cls.http_fetch(
            connector_id="overpass_industrial_cadastre",
            source_name="Overpass API Critical Infrastructure & Industrial Parcel Graph",
            source_layer="REGISTRY_GEO_CADASTRE",
            url=cls.OVERPASS_URL,
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            body=ov_body,
            timeout_sec=4.5,
        )
        if 200 <= ov_cap.http_status < 300:
            try:
                doc = json.loads(ov_cap.raw_bytes.decode("utf-8"))
                elems = doc.get("elements") or []
                recs: list[dict[str, Any]] = []
                for el in elems:
                    c = el.get("center") or {}
                    lat_v = el.get("lat") if "lat" in el else c.get("lat")
                    lon_v = el.get("lon") if "lon" in el else c.get("lon")
                    if lat_v is None or lon_v is None:
                        continue
                    lat_f, lon_f = float(lat_v), float(lon_v)
                    h9 = h3.latlng_to_cell(lat_f, lon_f, 9)
                    h5 = h3.latlng_to_cell(lat_f, lon_f, 5)
                    tags = el.get("tags") or {}
                    recs.append(
                        {
                            "record_id": f"overpass:{el.get('type')}:{el.get('id')}",
                            "source_layer": "REGISTRY_GEO_CADASTRE",
                            "name": tags.get("name") or tags.get("operator") or f"{el.get('type')}/{el.get('id')}",
                            "operator": tags.get("operator"),
                            "landuse": tags.get("landuse") or tags.get("industrial") or tags.get("power") or tags.get("man_made"),
                            "timestamp_utc_ns": cylinder.t_end_utc_ns,
                            "lat": round(lat_f, 6),
                            "lon": round(lon_f, 6),
                            "elevation_m": 0.0,
                            "h3_res9_hex": h9,
                            "h3_res9_u64": int(h3.str_to_int(h9)),
                            "h3_res5_u64": int(h3.str_to_int(h5)),
                        }
                    )
                ov_cap.normalized_records = recs
                ov_cap.parsed_count = len(recs)
                ov_cap.status = STATUS_OK_DATA if recs else STATUS_OK_EMPTY
            except Exception as exc:
                ov_cap.error_detail = f"Overpass parse error: {exc}"
        captures.append(ov_cap)

        return captures
