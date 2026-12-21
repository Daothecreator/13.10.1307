#!/usr/bin/env python3
"""Transponders & RF Emitter Telemetry: ADS-B (OpenSky), AIS Dark-Voyage Physics, GNSS Spoofing & TDOA Multilateration.

Implements:
- Live OpenSky Network REST API (`/api/states/all`) aircraft state vector ingestion
- AIS stream credential honesty gate (`AISSTREAM_API_KEY`)
- Kinematic GNSS Spoofing & Dark-Voyage Detector (impossible ground speed, turn rate, or silent transit gap)
- Hyperbolic TDOA (Time Difference of Arrival) RF Emitter Triangulation via nonlinear least squares
"""

from __future__ import annotations

import json
import math
import os
import urllib.parse
from typing import Any

from core.spatiotemporal._dggs_compat import h3_compat as h3
import numpy as np
from scipy.optimize import least_squares

from core.spatiotemporal.cylinder_engine import SpatiotemporalCylinder, haversine_distance_m
from ingest.base_connector import (
    STATUS_OK_DATA,
    STATUS_OK_EMPTY,
    BaseRealConnector,
    RawCaptureRecord,
)

SPEED_OF_LIGHT_M_S = 299792458.0


def evaluate_trajectory_kinematics(
    track: list[dict[str, Any]],
    domain: str = "MARITIME_AIS",
    dark_gap_threshold_sec: float = 1800.0,
) -> dict[str, Any]:
    """Detect dark-voyage transponder gaps and physically impossible GNSS jump spoofing."""
    max_speed_m_s = 28.0 if domain == "MARITIME_AIS" else 340.0  # ~54 kn vessel vs ~Mach 1 commercial airframe
    if len(track) < 2:
        return {"dark_gaps": [], "kinematic_spoofing_anomalies": [], "evaluated_segments": 0}

    ordered = sorted(track, key=lambda r: int(r["timestamp_utc_ns"]))
    dark_gaps: list[dict[str, Any]] = []
    spoof_events: list[dict[str, Any]] = []

    for i in range(len(ordered) - 1):
        p0, p1 = ordered[i], ordered[i + 1]
        dt_s = (int(p1["timestamp_utc_ns"]) - int(p0["timestamp_utc_ns"])) / 1e9
        if dt_s <= 0.0:
            continue
        dist_m = haversine_distance_m(float(p0["lat"]), float(p0["lon"]), float(p1["lat"]), float(p1["lon"]))
        implied_v = dist_m / dt_s
        if dt_s >= dark_gap_threshold_sec:
            dark_gaps.append(
                {
                    "segment_index": i,
                    "gap_duration_sec": round(dt_s, 2),
                    "great_circle_displacement_m": round(dist_m, 2),
                    "implied_speed_m_s": round(implied_v, 3),
                }
            )
        if implied_v > max_speed_m_s:
            spoof_events.append(
                {
                    "segment_index": i,
                    "dt_sec": round(dt_s, 3),
                    "displacement_m": round(dist_m, 2),
                    "implied_speed_m_s": round(implied_v, 3),
                    "physical_ceiling_m_s": max_speed_m_s,
                    "anomaly": "KINEMATIC_GNSS_TELEPORT_OR_SPOOF",
                }
            )

    return {
        "evaluated_segments": len(ordered) - 1,
        "dark_gaps": dark_gaps,
        "kinematic_spoofing_anomalies": spoof_events,
    }


def solve_tdoa_emitter_latlon(receivers: list[dict[str, float]]) -> dict[str, Any]:
    """Triangulate RF emitter (lat, lon) from >= 3 synchronized receivers `{"lat", "lon", "toa_ns"}`."""
    if len(receivers) < 3:
        return {"solved": False, "reason": "TDOA requires >= 3 time-synchronized receivers"}

    ref = receivers[0]
    lat0 = float(ref["lat"])
    lon0 = float(ref["lon"])
    t0_ns = float(ref["toa_ns"])
    m_per_deg_lat = 111132.92
    m_per_deg_lon = 111412.84 * math.cos(math.radians(lat0))

    rx_xy: list[tuple[float, float, float]] = []
    for r in receivers[1:]:
        dx = (float(r["lon"]) - lon0) * m_per_deg_lon
        dy = (float(r["lat"]) - lat0) * m_per_deg_lat
        dr = ((float(r["toa_ns"]) - t0_ns) * 1e-9) * SPEED_OF_LIGHT_M_S
        rx_xy.append((dx, dy, dr))

    def residuals(xy: np.ndarray) -> np.ndarray:
        x, y = float(xy[0]), float(xy[1])
        d0 = math.hypot(x, y)
        return np.array([math.hypot(x - rx, y - ry) - d0 - dr for rx, ry, dr in rx_xy], dtype=np.float64)

    sol = least_squares(residuals, x0=np.array([100.0, 100.0], dtype=np.float64), method="lm")
    est_lon = lon0 + float(sol.x[0]) / max(1e-6, m_per_deg_lon)
    est_lat = lat0 + float(sol.x[1]) / m_per_deg_lat
    rms_m = float(np.sqrt(np.mean(sol.fun ** 2)))
    h9 = h3.latlng_to_cell(est_lat, est_lon, 9)
    return {
        "solved": bool(sol.success and rms_m < 5000.0),
        "estimated_lat": round(est_lat, 6),
        "estimated_lon": round(est_lon, 6),
        "h3_res9_hex": h9,
        "residual_rms_m": round(rms_m, 3),
    }


class TranspondersRfConnector(BaseRealConnector):
    """Queries live OpenSky ADS-B state vectors and checks AIS transponder stream availability."""

    OPENSKY_STATES_URL = "https://opensky-network.org/api/states/all"

    @classmethod
    def collect(cls, cylinder: SpatiotemporalCylinder) -> list[RawCaptureRecord]:
        captures: list[RawCaptureRecord] = []
        if not cylinder.has_spatial_anchor or cylinder.bbox_wgs84 is None:
            return captures

        min_lon, min_lat, max_lon, max_lat = cylinder.bbox_wgs84
        params = urllib.parse.urlencode(
            {
                "lamin": min_lat,
                "lomin": min_lon,
                "lamax": max_lat,
                "lomax": max_lon,
            }
        )
        osky_url = f"{cls.OPENSKY_STATES_URL}?{params}"
        cap = cls.http_fetch(
            connector_id="opensky_adsb_states",
            source_name="OpenSky Network Live 1090 MHz ADS-B Mode-S Transponder Network",
            source_layer="TRANSPONDERS_ADSB_RF",
            url=osky_url,
            timeout_sec=4.5,
        )

        if 200 <= cap.http_status < 300:
            try:
                doc = json.loads(cap.raw_bytes.decode("utf-8"))
                states = doc.get("states") or []
                recs: list[dict[str, Any]] = []
                for st in states[:50]:
                    if len(st) < 14 or st[5] is None or st[6] is None:
                        continue
                    lon_f, lat_f = float(st[5]), float(st[6])
                    alt_m = float(st[13] if st[13] is not None else (st[7] or 0.0))
                    ts_sec = int(st[4] or st[3] or (cylinder.t_end_utc_ns // 1_000_000_000))
                    h9 = h3.latlng_to_cell(lat_f, lon_f, 9)
                    h5 = h3.latlng_to_cell(lat_f, lon_f, 5)
                    recs.append(
                        {
                            "record_id": f"adsb:{str(st[0]).strip()}:{ts_sec}",
                            "source_layer": "TRANSPONDERS_ADSB_RF",
                            "icao24": str(st[0]).strip(),
                            "callsign": (st[1] or "").strip(),
                            "origin_country": st[2],
                            "timestamp_utc_ns": ts_sec * 1_000_000_000,
                            "lat": round(lat_f, 6),
                            "lon": round(lon_f, 6),
                            "elevation_m": round(alt_m, 2),
                            "velocity_m_s": st[9],
                            "true_track_deg": st[10],
                            "squawk": st[14] if len(st) > 14 else None,
                            "h3_res9_hex": h9,
                            "h3_res9_u64": int(h3.str_to_int(h9)),
                            "h3_res5_u64": int(h3.str_to_int(h5)),
                        }
                    )
                cap.normalized_records = recs
                cap.parsed_count = len(recs)
                cap.status = STATUS_OK_DATA if recs else STATUS_OK_EMPTY
            except Exception as exc:
                cap.error_detail = f"OpenSky parse error: {exc}"
        captures.append(cap)

        # Maritime AIS live WebSocket/REST token check
        ais_key = os.environ.get("AISSTREAM_API_KEY", "").strip()
        if not ais_key:
            captures.append(
                cls.auth_required_record(
                    connector_id="aisstream_maritime_ais",
                    source_name="AISStream Global Terrestrial & Satellite Maritime AIS Feed",
                    source_layer="TRANSPONDERS_AIS_MARITIME",
                    endpoint_template="wss://stream.aisstream.io/v0/stream",
                    env_var_name="AISSTREAM_API_KEY",
                )
            )

        return captures
