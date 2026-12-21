#!/usr/bin/env python3
"""Remote Sensing Connector: Thermal Anomalies (NASA FIRMS VIIRS/MODIS + NASA EONET v3 + Open-Meteo Physics).

Queries:
- NASA EONET v3 Natural & Thermal Events API (zero-key live JSON)
- Open-Meteo Atmospheric & Surface Radiation Physics API (zero-key live JSON)
- NASA FIRMS VIIRS_SNPP_NRT Area CSV API (live when `NASA_FIRMS_MAP_KEY` is configured;
  records honest `AUTH_REQUIRED` receipt when unconfigured — zero synthetic thermal hotspots)
"""

from __future__ import annotations

import csv
import io
import json
import os
import urllib.parse
from typing import Any

from core.spatiotemporal._dggs_compat import h3_compat as h3

from core.spatiotemporal.chronometry import _parse_single_iso_ns
from core.spatiotemporal.cylinder_engine import SpatiotemporalCylinder
from ingest.base_connector import (
    STATUS_OK_DATA,
    STATUS_OK_EMPTY,
    BaseRealConnector,
    RawCaptureRecord,
)

STEFAN_BOLTZMANN_SIGMA = 5.670374419e-8  # W / (m^2 * K^4)


def stefan_boltzmann_radiant_exitance_w_m2(temp_kelvin: float, emissivity: float = 0.96) -> float:
    """Compute blackbody/greybody thermal exitance M = ε * σ * T^4 (W/m²)."""
    if temp_kelvin <= 0.0:
        return 0.0
    return round(emissivity * STEFAN_BOLTZMANN_SIGMA * (temp_kelvin ** 4), 4)


class NasaFirmsViirsConnector(BaseRealConnector):
    """Collects thermal, wildfire, volcanic, and surface radiation telemetry."""

    EONET_URL = "https://eonet.gsfc.nasa.gov/api/v3/events"
    OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

    @classmethod
    def collect(cls, cylinder: SpatiotemporalCylinder) -> list[RawCaptureRecord]:
        captures: list[RawCaptureRecord] = []

        # 1. NASA EONET v3 Events (bbox-scoped if spatial anchor exists)
        params: dict[str, Any] = {"status": "all", "limit": 20}
        if cylinder.has_spatial_anchor and cylinder.bbox_wgs84 is not None:
            # EONET v3 bbox format: minLon,maxLat,maxLon,minLat
            min_lon, min_lat, max_lon, max_lat = cylinder.bbox_wgs84
            params["bbox"] = f"{min_lon},{max_lat},{max_lon},{min_lat}"

        eonet_url = f"{cls.EONET_URL}?{urllib.parse.urlencode(params)}"
        eonet_cap = cls.http_fetch(
            connector_id="nasa_eonet_v3_thermal",
            source_name="NASA GSFC EONET v3 Earth Observatory Natural & Thermal Events",
            source_layer="REMOTE_SENSING_THERMAL",
            url=eonet_url,
            timeout_sec=5.5,
        )
        if 200 <= eonet_cap.http_status < 300:
            try:
                doc = json.loads(eonet_cap.raw_bytes.decode("utf-8"))
                events = doc.get("events", [])
                recs: list[dict[str, Any]] = []
                for ev in events:
                    geoms = ev.get("geometry") or []
                    if not geoms:
                        continue
                    g = geoms[-1]
                    coords = g.get("coordinates") or []
                    if len(coords) < 2 or isinstance(coords[0], list):
                        continue
                    lon_f, lat_f = float(coords[0]), float(coords[1])
                    dt_str = g.get("date")
                    ts_ns = _parse_single_iso_ns(dt_str) if dt_str else cylinder.t_end_utc_ns
                    h9 = h3.latlng_to_cell(lat_f, lon_f, 9)
                    h5 = h3.latlng_to_cell(lat_f, lon_f, 5)
                    cats = [c.get("title", "") for c in (ev.get("categories") or [])]
                    recs.append(
                        {
                            "record_id": f"eonet:{ev.get('id')}",
                            "source_layer": "REMOTE_SENSING_THERMAL",
                            "title": ev.get("title"),
                            "categories": cats,
                            "magnitude_value": g.get("magnitudeValue"),
                            "magnitude_unit": g.get("magnitudeUnit"),
                            "timestamp_utc_ns": ts_ns,
                            "lat": round(lat_f, 6),
                            "lon": round(lon_f, 6),
                            "elevation_m": 0.0,
                            "h3_res9_hex": h9,
                            "h3_res9_u64": int(h3.str_to_int(h9)),
                            "h3_res5_u64": int(h3.str_to_int(h5)),
                        }
                    )
                eonet_cap.normalized_records = recs
                eonet_cap.parsed_count = len(recs)
                eonet_cap.status = STATUS_OK_DATA if recs else STATUS_OK_EMPTY
            except Exception as exc:
                eonet_cap.error_detail = f"EONET parse error: {exc}"
        captures.append(eonet_cap)

        if not cylinder.has_spatial_anchor or cylinder.center_lat is None or cylinder.center_lon is None:
            return captures

        # 2. Open-Meteo Boundary-Layer Meteorology & Shortwave Radiation (confounder Z for SCM)
        meteo_q = urllib.parse.urlencode(
            {
                "latitude": cylinder.center_lat,
                "longitude": cylinder.center_lon,
                "current": "temperature_2m,surface_pressure,cloud_cover,wind_speed_10m,wind_direction_10m,shortwave_radiation",
            }
        )
        meteo_cap = cls.http_fetch(
            connector_id="open_meteo_boundary_layer",
            source_name="Open-Meteo Boundary-Layer Atmospheric & Surface Radiation Telemetry",
            source_layer="PHYSICAL_METEOROLOGY",
            url=f"{cls.OPEN_METEO_URL}?{meteo_q}",
            timeout_sec=5.0,
        )
        if 200 <= meteo_cap.http_status < 300:
            try:
                mdoc = json.loads(meteo_cap.raw_bytes.decode("utf-8"))
                cur = mdoc.get("current") or {}
                if cur:
                    temp_c = float(cur.get("temperature_2m", 15.0))
                    temp_k = temp_c + 273.15
                    h9 = h3.latlng_to_cell(cylinder.center_lat, cylinder.center_lon, 9)
                    h5 = h3.latlng_to_cell(cylinder.center_lat, cylinder.center_lon, 5)
                    meteo_cap.normalized_records = [
                        {
                            "record_id": f"meteo:{h9}:{cur.get('time', '')}",
                            "source_layer": "PHYSICAL_METEOROLOGY",
                            "timestamp_utc_ns": cylinder.t_end_utc_ns,
                            "lat": cylinder.center_lat,
                            "lon": cylinder.center_lon,
                            "elevation_m": float(mdoc.get("elevation", 0.0)),
                            "h3_res9_hex": h9,
                            "h3_res9_u64": int(h3.str_to_int(h9)),
                            "h3_res5_u64": int(h3.str_to_int(h5)),
                            "temperature_2m_c": temp_c,
                            "surface_pressure_hpa": cur.get("surface_pressure"),
                            "cloud_cover_pct": cur.get("cloud_cover"),
                            "wind_speed_10m_kmh": cur.get("wind_speed_10m"),
                            "shortwave_radiation_w_m2": cur.get("shortwave_radiation"),
                            "thermal_exitance_w_m2": stefan_boltzmann_radiant_exitance_w_m2(temp_k),
                        }
                    ]
                    meteo_cap.parsed_count = 1
                    meteo_cap.status = STATUS_OK_DATA
            except Exception as exc:
                meteo_cap.error_detail = f"Open-Meteo parse error: {exc}"
        captures.append(meteo_cap)

        # 3. NASA FIRMS VIIRS_SNPP_NRT (requires NASA_FIRMS_MAP_KEY)
        firms_key = os.environ.get("NASA_FIRMS_MAP_KEY", "").strip()
        bbox_str = ",".join(str(x) for x in (cylinder.bbox_wgs84 or [-180, -90, 180, 90]))
        firms_template = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{{MAP_KEY}}/VIIRS_SNPP_NRT/{bbox_str}/5"
        if not firms_key:
            captures.append(
                cls.auth_required_record(
                    connector_id="nasa_firms_viirs_snpp",
                    source_name="NASA FIRMS VIIRS S-NPP 375m Thermal & Fire Radiative Power (FRP)",
                    source_layer="REMOTE_SENSING_THERMAL",
                    endpoint_template=firms_template,
                    env_var_name="NASA_FIRMS_MAP_KEY",
                )
            )
        else:
            firms_url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{firms_key}/VIIRS_SNPP_NRT/{bbox_str}/5"
            firms_cap = cls.http_fetch(
                connector_id="nasa_firms_viirs_snpp",
                source_name="NASA FIRMS VIIRS S-NPP 375m Thermal & Fire Radiative Power (FRP)",
                source_layer="REMOTE_SENSING_THERMAL",
                url=firms_url,
                timeout_sec=6.0,
            )
            if 200 <= firms_cap.http_status < 300:
                text = firms_cap.raw_bytes.decode("utf-8", errors="replace")
                reader = csv.DictReader(io.StringIO(text))
                f_recs: list[dict[str, Any]] = []
                for row in reader:
                    if "latitude" not in row or "longitude" not in row:
                        continue
                    lat_f = float(row["latitude"])
                    lon_f = float(row["longitude"])
                    ti4_k = float(row.get("bright_ti4") or 300.0)
                    frp_mw = float(row.get("frp") or 0.0)
                    h9 = h3.latlng_to_cell(lat_f, lon_f, 9)
                    h5 = h3.latlng_to_cell(lat_f, lon_f, 5)
                    f_recs.append(
                        {
                            "record_id": f"firms:{h9}:{row.get('acq_date')}:{row.get('acq_time')}",
                            "source_layer": "REMOTE_SENSING_THERMAL",
                            "timestamp_utc_ns": cylinder.t_end_utc_ns,
                            "lat": lat_f,
                            "lon": lon_f,
                            "elevation_m": 0.0,
                            "h3_res9_hex": h9,
                            "h3_res9_u64": int(h3.str_to_int(h9)),
                            "h3_res5_u64": int(h3.str_to_int(h5)),
                            "bright_ti4_kelvin": ti4_k,
                            "frp_mw": frp_mw,
                            "radiant_exitance_w_m2": stefan_boltzmann_radiant_exitance_w_m2(ti4_k),
                        }
                    )
                firms_cap.normalized_records = f_recs
                firms_cap.parsed_count = len(f_recs)
                firms_cap.status = STATUS_OK_DATA if f_recs else STATUS_OK_EMPTY
            captures.append(firms_cap)

        return captures
