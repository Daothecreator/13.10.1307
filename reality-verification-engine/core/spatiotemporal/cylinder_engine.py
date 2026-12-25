#!/usr/bin/env python3
"""Spatiotemporal Cylinder Intersection & Co-Movement Trajectory Engine.

Formalizes every query anchor as a 4D Spatiotemporal Cylinder:
    C = (H3_set, [z_min, z_max], [t_start - Δt, t_end + Δt])

Provides:
- Integer-indexed O(N + M) H3 / S2 co-location joins across heterogeneous datalakes
- Sliding-window trajectory co-movement correlation (velocity cosine alignment + Haversine profile)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Any

from ._dggs_compat import h3_compat as h3

from .dggs_index import SpatialAnchorRecord

EARTH_RADIUS_M = 6371008.8


def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Exact great-circle Haversine distance in meters on mean spherical Earth."""
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


@dataclass(frozen=True)
class SpatiotemporalCylinder:
    cylinder_id: str
    has_spatial_anchor: bool
    center_lat: float | None
    center_lon: float | None
    bbox_wgs84: list[float] | None  # [min_lon, min_lat, max_lon, max_lat]
    radius_km: float
    z_min_m: float
    z_max_m: float
    t_start_utc_ns: int
    t_end_utc_ns: int
    delta_t_tolerance_ns: int
    effective_t_min_ns: int
    effective_t_max_ns: int
    h3_res15_anchor_u64: int | None
    h3_res9_disk_u64: list[int]
    h3_res9_disk_hex: list[str]
    h3_res5_disk_u64: list[int]
    s2_level14_u64: int | None
    mgrs_anchor: str | None
    olc_plus_code: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class CylinderEngine:
    """Constructs and intersects 4D Spatiotemporal Cylinders."""

    @staticmethod
    def build_cylinder(
        cylinder_id: str,
        spatial_anchor: SpatialAnchorRecord | None,
        t_start_utc_ns: int,
        t_end_utc_ns: int,
        delta_t_ns: int = 3600 * 1_000_000_000,
        k_ring_res9: int = 2,
        search_radius_km: float = 25.0,
    ) -> SpatiotemporalCylinder:
        t_lo = min(t_start_utc_ns, t_end_utc_ns)
        t_hi = max(t_start_utc_ns, t_end_utc_ns)
        eff_min = t_lo - abs(delta_t_ns)
        eff_max = t_hi + abs(delta_t_ns)

        if spatial_anchor is None:
            return SpatiotemporalCylinder(
                cylinder_id=cylinder_id,
                has_spatial_anchor=False,
                center_lat=None,
                center_lon=None,
                bbox_wgs84=None,
                radius_km=0.0,
                z_min_m=-1000.0,
                z_max_m=50000.0,
                t_start_utc_ns=t_lo,
                t_end_utc_ns=t_hi,
                delta_t_tolerance_ns=abs(delta_t_ns),
                effective_t_min_ns=eff_min,
                effective_t_max_ns=eff_max,
                h3_res15_anchor_u64=None,
                h3_res9_disk_u64=[],
                h3_res9_disk_hex=[],
                h3_res5_disk_u64=[],
                s2_level14_u64=None,
                mgrs_anchor=None,
                olc_plus_code=None,
            )

        res9_cells: set[str] = set()
        for base_cell in spatial_anchor.polygon_h3_res9_cover:
            res9_cells.update(h3.grid_disk(base_cell, k_ring_res9))
        res9_sorted = sorted(res9_cells)
        res9_u64 = [int(h3.str_to_int(c)) for c in res9_sorted]

        res5_cells = sorted(h3.grid_disk(spatial_anchor.h3_res5_hex, 1))
        res5_u64 = [int(h3.str_to_int(c)) for c in res5_cells]

        d_lat = search_radius_km / 111.32
        cos_lat = max(0.1, math.cos(math.radians(spatial_anchor.lat)))
        d_lon = search_radius_km / (111.32 * cos_lat)
        bbox = [
            round(max(-180.0, spatial_anchor.lon - d_lon), 6),
            round(max(-90.0, spatial_anchor.lat - d_lat), 6),
            round(min(180.0, spatial_anchor.lon + d_lon), 6),
            round(min(90.0, spatial_anchor.lat + d_lat), 6),
        ]

        return SpatiotemporalCylinder(
            cylinder_id=cylinder_id,
            has_spatial_anchor=True,
            center_lat=spatial_anchor.lat,
            center_lon=spatial_anchor.lon,
            bbox_wgs84=bbox,
            radius_km=search_radius_km,
            z_min_m=spatial_anchor.z_min_m,
            z_max_m=spatial_anchor.z_max_m,
            t_start_utc_ns=t_lo,
            t_end_utc_ns=t_hi,
            delta_t_tolerance_ns=abs(delta_t_ns),
            effective_t_min_ns=eff_min,
            effective_t_max_ns=eff_max,
            h3_res15_anchor_u64=spatial_anchor.h3_res15_u64,
            h3_res9_disk_u64=res9_u64,
            h3_res9_disk_hex=res9_sorted,
            h3_res5_disk_u64=res5_u64,
            s2_level14_u64=spatial_anchor.s2_level14_u64,
            mgrs_anchor=spatial_anchor.mgrs_1m,
            olc_plus_code=spatial_anchor.olc_plus_code,
        )

    @staticmethod
    def co_location_join(
        observations: list[dict[str, Any]],
        cylinder: SpatiotemporalCylinder,
    ) -> dict[str, Any]:
        """Execute exact integer H3 index + altitude + nanosecond interval intersection."""
        h9_set = set(cylinder.h3_res9_disk_u64)
        h5_set = set(cylinder.h3_res5_disk_u64)
        matched_exact_res9: list[dict[str, Any]] = []
        matched_regional_res5: list[dict[str, Any]] = []

        for obs in observations:
            obs_t = int(obs.get("timestamp_utc_ns", cylinder.t_start_utc_ns))
            t_ok = cylinder.effective_t_min_ns <= obs_t <= cylinder.effective_t_max_ns
            z_val = float(obs.get("elevation_m", 0.0))
            z_ok = cylinder.z_min_m <= z_val <= cylinder.z_max_m

            if not cylinder.has_spatial_anchor:
                if t_ok:
                    matched_regional_res5.append(obs)
                continue

            lat = obs.get("lat")
            lon = obs.get("lon")
            if lat is None or lon is None:
                continue
            obs_h9 = int(obs.get("h3_res9_u64") or h3.str_to_int(h3.latlng_to_cell(float(lat), float(lon), 9)))
            obs_h5 = int(obs.get("h3_res5_u64") or h3.str_to_int(h3.latlng_to_cell(float(lat), float(lon), 5)))

            if obs_h9 in h9_set and t_ok and z_ok:
                matched_exact_res9.append(obs)
            elif obs_h5 in h5_set and t_ok:
                matched_regional_res5.append(obs)

        # Pairwise cross-source co-location pairs inside the same H3 res9 cell
        by_cell: dict[int, list[dict[str, Any]]] = {}
        for item in matched_exact_res9:
            c_u64 = int(item.get("h3_res9_u64") or h3.str_to_int(h3.latlng_to_cell(float(item["lat"]), float(item["lon"]), 9)))
            by_cell.setdefault(c_u64, []).append(item)

        cross_layer_intersections: list[dict[str, Any]] = []
        for cell_u64, group in by_cell.items():
            sources = sorted({str(g.get("source_layer", "unknown")) for g in group})
            if len(sources) >= 2:
                cross_layer_intersections.append(
                    {
                        "h3_res9_u64": cell_u64,
                        "h3_res9_hex": h3.int_to_str(cell_u64),
                        "distinct_layers": sources,
                        "observation_count": len(group),
                    }
                )

        return {
            "exact_res9_matches": len(matched_exact_res9),
            "regional_res5_matches": len(matched_regional_res5),
            "cross_layer_h3_intersections": cross_layer_intersections,
        }

    @staticmethod
    def co_movement_correlate(
        traj_a: list[dict[str, Any]],
        traj_b: list[dict[str, Any]],
        max_dt_sec: float = 300.0,
        max_distance_m: float = 500.0,
    ) -> dict[str, Any]:
        """Detect synchronized co-movement (e.g., Ship-to-Ship rendezvous or convoy) across two trajectories.

        Each trajectory element expects `{"timestamp_utc_ns": int, "lat": float, "lon": float}`.
        """
        if len(traj_a) < 2 or len(traj_b) < 2:
            return {"co_moving": False, "shared_windows": 0, "mean_separation_m": None, "velocity_cosine": None}

        sa = sorted(traj_a, key=lambda r: int(r["timestamp_utc_ns"]))
        sb = sorted(traj_b, key=lambda r: int(r["timestamp_utc_ns"]))
        max_dt_ns = int(max_dt_sec * 1_000_000_000)

        paired: list[tuple[dict[str, Any], dict[str, Any], float]] = []
        j = 0
        for pa in sa:
            ta = int(pa["timestamp_utc_ns"])
            while j + 1 < len(sb) and abs(int(sb[j + 1]["timestamp_utc_ns"]) - ta) <= abs(int(sb[j]["timestamp_utc_ns"]) - ta):
                j += 1
            pb = sb[j]
            if abs(int(pb["timestamp_utc_ns"]) - ta) <= max_dt_ns:
                dist = haversine_distance_m(float(pa["lat"]), float(pa["lon"]), float(pb["lat"]), float(pb["lon"]))
                if dist <= max_distance_m:
                    paired.append((pa, pb, dist))

        if len(paired) < 2:
            return {
                "co_moving": False,
                "shared_windows": len(paired),
                "mean_separation_m": round(paired[0][2], 2) if paired else None,
                "velocity_cosine": None,
            }

        cosines: list[float] = []
        shared_h3: set[str] = set()
        for idx in range(len(paired) - 1):
            a0, b0, _ = paired[idx]
            a1, b1, _ = paired[idx + 1]
            shared_h3.add(h3.latlng_to_cell(float(a0["lat"]), float(a0["lon"]), 9))
            shared_h3.add(h3.latlng_to_cell(float(a1["lat"]), float(a1["lon"]), 9))
            va = (float(a1["lat"]) - float(a0["lat"]), float(a1["lon"]) - float(a0["lon"]))
            vb = (float(b1["lat"]) - float(b0["lat"]), float(b1["lon"]) - float(b0["lon"]))
            na = math.hypot(*va)
            nb = math.hypot(*vb)
            if na > 1e-12 and nb > 1e-12:
                cosines.append((va[0] * vb[0] + va[1] * vb[1]) / (na * nb))

        mean_sep = sum(p[2] for p in paired) / len(paired)
        mean_cos = sum(cosines) / len(cosines) if cosines else 1.0
        return {
            "co_moving": len(paired) >= 2 and mean_cos >= 0.7,
            "shared_windows": len(paired),
            "shared_h3_res9_cells": sorted(shared_h3),
            "mean_separation_m": round(mean_sep, 3),
            "velocity_cosine": round(mean_cos, 6),
        }
