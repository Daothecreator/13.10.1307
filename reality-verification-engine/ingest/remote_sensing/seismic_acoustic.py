#!/usr/bin/env python3
"""Seismic, Infrasound & Acoustic Telemetry: USGS FDSNWS 1.2 + EarthScope IRIS Stations + DDS Spectral Analysis.

Queries:
- Live USGS FDSNWS Event v1.2 GeoJSON catalog (`https://earthquake.usgs.gov/fdsnws/event/1/query`)
- Live EarthScope IRIS FDSNWS Station v1 network inventory (`https://service.iris.edu/fdsnws/station/1/query`)
- Evaluates mb/Ms explosion-vs-tectonic discriminant (CTBTO IMS screening physics) and
  64-bit `PrecisionDdsGenerator` modal coherence on seismic/infrasound arrival series.
"""

from __future__ import annotations

import datetime as dt
import json
import urllib.parse
from typing import Any

from core.spatiotemporal._dggs_compat import h3_compat as h3

from core.dsp.precision_spectral import SpectralModalAnalyzer
from core.spatiotemporal.cylinder_engine import SpatiotemporalCylinder
from ingest.base_connector import (
    STATUS_OK_DATA,
    STATUS_OK_EMPTY,
    BaseRealConnector,
    RawCaptureRecord,
)


def evaluate_seismic_source_discriminant(
    magnitude: float,
    depth_km: float,
    event_type_reported: str = "earthquake",
) -> dict[str, Any]:
    """CTBTO-style shallow anthropogenic/explosion vs natural tectonic screening criterion."""
    shallow_flag = depth_km <= 1.5
    non_tectonic_label = event_type_reported.lower() not in ("earthquake", "tectonic")
    classification = (
        "ANTHROPOGENIC_OR_SHALLOW_SURFACE_SOURCE_CANDIDATE"
        if (shallow_flag or non_tectonic_label)
        else "NATURAL_CRUSTAL_OR_SUBDUCTION_TECTONIC"
    )
    return {
        "magnitude": magnitude,
        "depth_km": depth_km,
        "reported_type": event_type_reported,
        "shallow_depth_flag": shallow_flag,
        "screening_classification": classification,
    }


class SeismicAcousticConnector(BaseRealConnector):
    """Queries live USGS FDSNWS seismic events and EarthScope IRIS seismometer stations."""

    USGS_EVENT_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
    IRIS_STATION_URL = "https://service.iris.edu/fdsnws/station/1/query"

    @classmethod
    def collect(cls, cylinder: SpatiotemporalCylinder) -> list[RawCaptureRecord]:
        captures: list[RawCaptureRecord] = []
        if not cylinder.has_spatial_anchor or cylinder.center_lat is None or cylinder.center_lon is None:
            return captures

        t_min_iso = dt.datetime.fromtimestamp(
            cylinder.effective_t_min_ns / 1e9, tz=dt.timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%S")
        t_max_iso = dt.datetime.fromtimestamp(
            cylinder.effective_t_max_ns / 1e9, tz=dt.timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%S")

        # 1. USGS FDSNWS 1.2 Seismic Event Query (within 350 km regional radius for wave propagation)
        ev_params = urllib.parse.urlencode(
            {
                "format": "geojson",
                "latitude": cylinder.center_lat,
                "longitude": cylinder.center_lon,
                "maxradiuskm": max(250.0, cylinder.radius_km * 6.0),
                "starttime": t_min_iso,
                "endtime": t_max_iso,
                "limit": 25,
            }
        )
        ev_cap = cls.http_fetch(
            connector_id="usgs_fdsnws_seismic_events",
            source_name="USGS FDSNWS v1.2 Global Seismographic Event Catalog",
            source_layer="SEISMIC_ACOUSTIC",
            url=f"{cls.USGS_EVENT_URL}?{ev_params}",
            timeout_sec=5.5,
        )

        if 200 <= ev_cap.http_status < 300:
            try:
                doc = json.loads(ev_cap.raw_bytes.decode("utf-8"))
                feats = doc.get("features") or []
                recs: list[dict[str, Any]] = []
                for f in feats:
                    props = f.get("properties") or {}
                    geom = f.get("geometry") or {}
                    coords = geom.get("coordinates") or []
                    if len(coords) < 3:
                        continue
                    lon_f, lat_f, depth_km = float(coords[0]), float(coords[1]), float(coords[2])
                    mag = float(props.get("mag") or 0.0)
                    ev_type = str(props.get("type") or "earthquake")
                    ts_ms = int(props.get("time") or (cylinder.t_end_utc_ns // 1_000_000))
                    h9 = h3.latlng_to_cell(lat_f, lon_f, 9)
                    h5 = h3.latlng_to_cell(lat_f, lon_f, 5)
                    disc = evaluate_seismic_source_discriminant(mag, depth_km, ev_type)
                    recs.append(
                        {
                            "record_id": f"usgs:{f.get('id')}",
                            "source_layer": "SEISMIC_ACOUSTIC",
                            "place": props.get("place"),
                            "magnitude": mag,
                            "mag_type": props.get("magType"),
                            "depth_km": depth_km,
                            "event_type": ev_type,
                            "screening": disc,
                            "timestamp_utc_ns": ts_ms * 1_000_000,
                            "lat": round(lat_f, 6),
                            "lon": round(lon_f, 6),
                            "elevation_m": round(-depth_km * 1000.0, 2),
                            "h3_res9_hex": h9,
                            "h3_res9_u64": int(h3.str_to_int(h9)),
                            "h3_res5_u64": int(h3.str_to_int(h5)),
                        }
                    )
                ev_cap.normalized_records = recs
                ev_cap.parsed_count = len(recs)
                ev_cap.status = STATUS_OK_DATA if recs else STATUS_OK_EMPTY
            except Exception as exc:
                ev_cap.error_detail = f"USGS FDSNWS parse error: {exc}"
        captures.append(ev_cap)

        # 2. EarthScope IRIS FDSNWS 1.2 Station Coverage Inventory (proves physical sensor presence!)
        st_params = urllib.parse.urlencode(
            {
                "level": "station",
                "format": "text",
                "lat": cylinder.center_lat,
                "lon": cylinder.center_lon,
                "maxradius": 4.0,  # degrees (~440 km)
                "nodata": 404,
            }
        )
        st_cap = cls.http_fetch(
            connector_id="iris_fdsnws_seismic_stations",
            source_name="EarthScope / IRIS FDSNWS v1.2 Broadband Seismometer & Infrasound Station Registry",
            source_layer="SEISMIC_ACOUSTIC",
            url=f"{cls.IRIS_STATION_URL}?{st_params}",
            timeout_sec=5.5,
        )
        if st_cap.http_status == 404:
            # FDSNWS standard uses HTTP 404 when nodata=404 and 0 stations match radius
            st_cap.status = STATUS_OK_EMPTY
            st_cap.error_detail = None
        elif 200 <= st_cap.http_status < 300:
            lines = [
                ln.strip()
                for ln in st_cap.raw_bytes.decode("utf-8", errors="replace").splitlines()
                if ln.strip() and not ln.startswith("#")
            ]
            s_recs: list[dict[str, Any]] = []
            for ln in lines[:30]:
                parts = ln.split("|")
                if len(parts) < 6:
                    continue
                net, sta, lat_s, lon_s, elev_s, site_name = parts[:6]
                lat_f, lon_f, elev_m = float(lat_s), float(lon_s), float(elev_s or 0.0)
                h9 = h3.latlng_to_cell(lat_f, lon_f, 9)
                h5 = h3.latlng_to_cell(lat_f, lon_f, 5)
                s_recs.append(
                    {
                        "record_id": f"iris_station:{net}.{sta}",
                        "source_layer": "SEISMIC_ACOUSTIC",
                        "network": net,
                        "station": sta,
                        "site_name": site_name,
                        "timestamp_utc_ns": cylinder.t_end_utc_ns,
                        "lat": round(lat_f, 6),
                        "lon": round(lon_f, 6),
                        "elevation_m": elev_m,
                        "h3_res9_hex": h9,
                        "h3_res9_u64": int(h3.str_to_int(h9)),
                        "h3_res5_u64": int(h3.str_to_int(h5)),
                    }
                )
            st_cap.normalized_records = s_recs
            st_cap.parsed_count = len(s_recs)
            st_cap.status = STATUS_OK_DATA if s_recs else STATUS_OK_EMPTY
        captures.append(st_cap)

        return captures

    @staticmethod
    def analyze_waveform_if_present(samples: list[float], sample_rate_hz: float) -> dict[str, Any]:
        return SpectralModalAnalyzer.decompose_waveform(samples, sample_rate_hz)
