#!/usr/bin/env python3
"""Remote Sensing Connector: SAR (Sentinel-1 / Capella / Umbra / ICEYE) & Multispectral EO (Sentinel-2 / Landsat).

Executes real STAC v1 API queries against Element84 Earth Search (`sentinel-1-grd`, `sentinel-2-l2a`,
`landsat-c2-l2`) and evaluates deterministic physical remote-sensing formulas:
- Spectral Band Ratios: NDVI, NDWI, NDBI, SWIR thermal ratio
- SAR Backscatter Ratio & Archimedes Vessel Hull Draft Displacement: ΔT = Δm / (ρ_water * A_wp)
"""

from __future__ import annotations

import datetime as dt
import json
import os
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


def compute_multispectral_indices(
    red: float,
    green: float,
    nir: float,
    swir1: float,
    swir2: float | None = None,
) -> dict[str, float]:
    """Deterministic EO multispectral physical surface indices."""
    eps = 1e-12
    ndvi = (nir - red) / (abs(nir + red) + eps)
    ndwi = (green - nir) / (abs(green + nir) + eps)
    ndbi = (swir1 - nir) / (abs(swir1 + nir) + eps)
    swir_ratio = (swir2 / (abs(swir1) + eps)) if swir2 is not None else 0.0
    return {
        "ndvi": round(ndvi, 6),
        "ndwi": round(ndwi, 6),
        "ndbi": round(ndbi, 6),
        "swir_thermal_ratio": round(swir_ratio, 6),
    }


def compute_archimedes_draft_shift(
    cargo_mass_tonnes: float,
    vessel_length_m: float,
    vessel_beam_m: float,
    waterplane_coeff: float = 0.85,
    seawater_density_t_m3: float = 1.025,
) -> dict[str, float]:
    """Compute exact Archimedes hull immersion shift ΔT (meters) from cargo transfer mass."""
    area_wp = max(1e-6, vessel_length_m * vessel_beam_m * waterplane_coeff)
    delta_draft_m = cargo_mass_tonnes / (seawater_density_t_m3 * area_wp)
    return {
        "waterplane_area_m2": round(area_wp, 3),
        "delta_draft_m": round(delta_draft_m, 4),
        "cargo_mass_tonnes": round(cargo_mass_tonnes, 3),
    }


class StacSarEoConnector(BaseRealConnector):
    """Queries live Element84 Earth Search STAC API for SAR & Optical satellite scenes."""

    STAC_SEARCH_URL = "https://earth-search.aws.element84.com/v1/search"

    @classmethod
    def collect(cls, cylinder: SpatiotemporalCylinder, max_items: int = 12) -> list[RawCaptureRecord]:
        captures: list[RawCaptureRecord] = []
        if not cylinder.has_spatial_anchor or cylinder.bbox_wgs84 is None:
            return captures

        t_min_iso = dt.datetime.fromtimestamp(
            cylinder.effective_t_min_ns / 1e9, tz=dt.timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        t_max_iso = dt.datetime.fromtimestamp(
            cylinder.effective_t_max_ns / 1e9, tz=dt.timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

        payload = {
            "bbox": cylinder.bbox_wgs84,
            "datetime": f"{t_min_iso}/{t_max_iso}",
            "collections": ["sentinel-1-grd", "sentinel-2-l2a", "landsat-c2-l2"],
            "limit": max_items,
        }
        body = json.dumps(payload).encode("utf-8")
        cap = cls.http_fetch(
            connector_id="stac_earth_search_sar_eo",
            source_name="Element84 Earth Search STAC v1 (Sentinel-1 SAR / Sentinel-2 / Landsat)",
            source_layer="REMOTE_SENSING_SAR_EO",
            url=cls.STAC_SEARCH_URL,
            method="POST",
            headers={"Content-Type": "application/json"},
            body=body,
            timeout_sec=6.0,
        )

        if 200 <= cap.http_status < 300:
            try:
                doc = json.loads(cap.raw_bytes.decode("utf-8"))
                features = doc.get("features", [])
                records: list[dict[str, Any]] = []
                for feat in features:
                    props = feat.get("properties", {})
                    bbox = feat.get("bbox") or cylinder.bbox_wgs84
                    c_lon = 0.5 * (float(bbox[0]) + float(bbox[2]))
                    c_lat = 0.5 * (float(bbox[1]) + float(bbox[3]))
                    dt_str = props.get("datetime") or t_max_iso
                    ts_ns = _parse_single_iso_ns(dt_str)
                    h9 = h3.latlng_to_cell(c_lat, c_lon, 9)
                    h5 = h3.latlng_to_cell(c_lat, c_lon, 5)
                    collection = str(feat.get("collection", "unknown"))
                    sensor_mode = "SAR_C_BAND_GRD" if "sentinel-1" in collection else "OPTICAL_SWIR_MULTISPECTRAL"
                    assets = list((feat.get("assets") or {}).keys())[:8]

                    records.append(
                        {
                            "record_id": f"stac:{feat.get('id')}",
                            "source_layer": "REMOTE_SENSING_SAR_EO",
                            "collection": collection,
                            "sensor_modality": sensor_mode,
                            "platform": props.get("platform") or collection,
                            "datetime_utc": dt_str,
                            "timestamp_utc_ns": ts_ns,
                            "lat": round(c_lat, 6),
                            "lon": round(c_lon, 6),
                            "elevation_m": 0.0,
                            "h3_res9_hex": h9,
                            "h3_res9_u64": int(h3.str_to_int(h9)),
                            "h3_res5_u64": int(h3.str_to_int(h5)),
                            "eo_cloud_cover_pct": props.get("eo:cloud_cover"),
                            "sar_polarizations": props.get("sar:polarizations"),
                            "sar_instrument_mode": props.get("sar:instrument_mode"),
                            "available_cog_bands": assets,
                        }
                    )
                cap.normalized_records = records
                cap.parsed_count = len(records)
                cap.status = STATUS_OK_DATA if records else STATUS_OK_EMPTY
            except Exception as exc:
                cap.error_detail = f"STAC parse error: {exc}"

        captures.append(cap)

        # Commercial high-resolution X-band SAR / PlanetScope STAC token check (honest AUTH_REQUIRED if unset)
        commercial_providers = [
            ("commercial_umbra_sar", "Umbra Open/Commercial X-Band SAR STAC", "https://api.canopy.umbra.space/archive/search", "UMBRA_API_TOKEN"),
            ("commercial_capella_sar", "Capella Space X-Band InSAR STAC", "https://api.capellaspace.com/catalog/search", "CAPELLA_API_TOKEN"),
        ]
        for cid, sname, endpoint, env_key in commercial_providers:
            token = os.environ.get(env_key, "").strip()
            if not token:
                captures.append(
                    cls.auth_required_record(cid, sname, "REMOTE_SENSING_SAR_EO", endpoint, env_key)
                )
            else:
                c_cap = cls.http_fetch(
                    connector_id=cid,
                    source_name=sname,
                    source_layer="REMOTE_SENSING_SAR_EO",
                    url=endpoint,
                    method="POST",
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
                    body=body,
                    timeout_sec=5.0,
                )
                captures.append(c_cap)

        return captures
