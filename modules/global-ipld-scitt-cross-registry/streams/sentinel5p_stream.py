#!/usr/bin/env python3
"""Copernicus Sentinel-5P TROPOMI (`L2__CH4___`) Open Data Stream & Regional Anomaly Operator.

Ingests live wide-swath SWIR-3 (2,305-2,385 nm, 7 x 5.5 km^2 nadir pixels) Level-2 methane
retrievals from:
1. Copernicus Data Space Ecosystem (CDSE) OData v1 (`https://catalogue.dataspace.copernicus.eu/odata/v1/Products`),
   extracting official ESA 32-byte `BLAKE3` binary product checksums into IPLD Tag-42 `CIDLink`s (`bafkr4i...`).
2. Microsoft Planetary Computer STAC v1 (`https://planetarycomputer.microsoft.com/api/stac/v1/search`,
   collection `sentinel-5p-l2-netcdf`) for corroborating STAC metadata and NetCDF asset references.

Also implements the Sentinel-5P regional total-column methane anomaly operator (Section 3.1 Step 1):
    ΔX_CH4 = X_CH4 - X_b   [ppb]
and converts regional column enhancement over a basin area A_basin into an implied regional atmospheric
methane column mass loading ΔM_basin [kg] via dry-air column molar density Ω_a [mol/m^2]:
    ΔΩ = (M_CH4 / M_air) * Ω_a_kg_m2 * (ΔX_CH4 * 1e-9)
"""

from __future__ import annotations

import datetime as dt
import math
import urllib.parse
from typing import Any

from fabric.dggs_stac import asset_digest_to_cid_link, build_ipld_stac_item
from fabric.ipld_dag_cbor import CIDLink
from streams.http_client import RawHttpReceipt, fetch_json_with_receipt


MOLAR_MASS_CH4_KG_MOL = 0.0160425
MOLAR_MASS_DRY_AIR_KG_MOL = 0.0289647
STANDARD_GRAVITY_M_S2 = 9.80665


def compute_s5p_regional_methane_anomaly(
    xch4_samples_ppb: list[float],
    background_percentile: float = 0.25,
    surface_pressure_pa: float = 91_500.0,
    pixel_area_km2: float = 38.5,
    effective_wind_m_s: float = 4.5,
) -> dict[str, float]:
    """Compute regional TROPOMI methane anomaly ΔX_CH4 = X - X_b and basin mass-balance flux estimate.

    - `X_b` is estimated deterministically as the lower-quartile (or specified quantile) background
      across valid quality-filtered (`qa_value > 0.5`) retrievals.
    - Dry-air column mass density `Ω_a = P_surf / g` [kg/m^2] (e.g., ~9,330 kg/m^2 at 91.5 kPa Permian elevation).
    - Column mass enhancement per pixel `ΔΩ_i = (M_CH4 / M_air) * Ω_a * (ΔX_i * 1e-9)` [kg/m^2].
    """
    finite = sorted(float(x) for x in xch4_samples_ppb if math.isfinite(x) and x > 1500.0)
    if not finite:
        raise ValueError("No valid Sentinel-5P XCH4 retrieval samples (>1500 ppb) supplied")

    q_idx = min(len(finite) - 1, max(0, int(math.floor(background_percentile * (len(finite) - 1)))))
    x_bg_ppb = finite[q_idx]

    omega_air_kg_m2 = surface_pressure_pa / STANDARD_GRAVITY_M_S2
    mass_ratio = MOLAR_MASS_CH4_KG_MOL / MOLAR_MASS_DRY_AIR_KG_MOL
    pixel_area_m2 = pixel_area_km2 * 1_000_000.0

    enhancements_ppb: list[float] = []
    ime_total_kg = 0.0
    enhanced_pixels = 0

    for x in finite:
        dx = x - x_bg_ppb
        if dx > 8.0:  # > 8 ppb TROPOMI single-sounding precision threshold
            enhancements_ppb.append(dx)
            delta_omega = mass_ratio * omega_air_kg_m2 * (dx * 1e-9)
            ime_total_kg += delta_omega * pixel_area_m2
            enhanced_pixels += 1

    mean_dx_ppb = (sum(enhancements_ppb) / len(enhancements_ppb)) if enhancements_ppb else 0.0
    max_dx_ppb = max(enhancements_ppb) if enhancements_ppb else 0.0

    if enhanced_pixels > 0:
        length_scale_m = math.sqrt(enhanced_pixels * pixel_area_m2)
        regional_flux_kg_h = (effective_wind_m_s * ime_total_kg / length_scale_m) * 3600.0
    else:
        length_scale_m = 0.0
        regional_flux_kg_h = 0.0

    return {
        "sample_count": float(len(finite)),
        "background_xch4_ppb": round(x_bg_ppb, 3),
        "mean_anomaly_dx_ppb": round(mean_dx_ppb, 3),
        "max_anomaly_dx_ppb": round(max_dx_ppb, 3),
        "enhanced_pixel_count": float(enhanced_pixels),
        "dry_air_column_kg_m2": round(omega_air_kg_m2, 3),
        "integrated_mass_enhancement_kg": round(ime_total_kg, 3),
        "basin_length_scale_m": round(length_scale_m, 2),
        "implied_regional_flux_kg_h": round(regional_flux_kg_h, 3),
    }


class Sentinel5PStreamConnector:
    """Live open connector for Copernicus Sentinel-5P TROPOMI `L2__CH4___` products."""

    CDSE_ODATA_URL = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
    PC_STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"

    @classmethod
    def fetch_live_stac_items(
        cls,
        bbox: list[float],
        lookback_days: int = 10,
        limit: int = 4,
    ) -> tuple[list[tuple[str, bytes, dict[str, Any]]], list[RawHttpReceipt]]:
        """Query live CDSE OData & Planetary Computer STAC for Sentinel-5P L2__CH4___ over `bbox`."""
        min_lon, min_lat, max_lon, max_lat = [float(x) for x in bbox]
        since_dt = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=max(1, lookback_days))).strftime(
            "%Y-%m-%dT00:00:00.000Z"
        )
        poly_wkt = (
            f"POLYGON(({min_lon} {min_lat},{max_lon} {min_lat},"
            f"{max_lon} {max_lat},{min_lon} {max_lat},{min_lon} {min_lat}))"
        )
        odata_filter = (
            f"Collection/Name eq 'SENTINEL-5P' and contains(Name,'L2__CH4___') "
            f"and ContentDate/Start gt {since_dt} "
            f"and OData.CSC.Intersects(area=geography'SRID=4326;{poly_wkt}')"
        )
        odata_url = f"{cls.CDSE_ODATA_URL}?" + urllib.parse.urlencode(
            {
                "$filter": odata_filter,
                "$orderby": "ContentDate/Start desc",
                "$top": str(limit),
            }
        )

        receipts: list[RawHttpReceipt] = []
        items_out: list[tuple[str, bytes, dict[str, Any]]] = []

        cdse_doc, cdse_rcpt = fetch_json_with_receipt("sentinel5p_cdse_odata", odata_url, timeout_sec=14.0)
        receipts.append(cdse_rcpt)

        if isinstance(cdse_doc, dict) and cdse_doc.get("value"):
            capture_link = CIDLink.from_cid(cdse_rcpt.raw_cidv1)
            for prod in cdse_doc["value"][:limit]:
                prod_id = str(prod.get("Id") or prod.get("Name"))
                prod_name = str(prod.get("Name") or prod_id)
                cdate = prod.get("ContentDate") or {}
                start_iso = str(cdate.get("Start") or cdse_rcpt.fetched_at_utc)
                end_iso = str(cdate.get("End") or start_iso)
                geo = prod.get("GeoFootprint") or {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [min_lon, min_lat],
                            [max_lon, min_lat],
                            [max_lon, max_lat],
                            [min_lon, max_lat],
                            [min_lon, min_lat],
                        ]
                    ],
                }

                # Compute tight bbox from GeoFootprint if available
                item_bbox = [min_lon, min_lat, max_lon, max_lat]
                coords = geo.get("coordinates")
                if isinstance(coords, list) and coords and isinstance(coords[0], list):
                    ring = coords[0] if isinstance(coords[0][0], (list, tuple)) else coords
                    lons = [float(pt[0]) for pt in ring if isinstance(pt, (list, tuple)) and len(pt) >= 2]
                    lats = [float(pt[1]) for pt in ring if isinstance(pt, (list, tuple)) and len(pt) >= 2]
                    if lons and lats:
                        item_bbox = [min(lons), min(lats), max(lons), max(lats)]

                # Extract official ESA BLAKE3 checksum into an IPLD Tag-42 CIDv1 link
                blake3_hex: str | None = None
                md5_hex: str | None = None
                for chk in prod.get("Checksum") or []:
                    alg = str(chk.get("Algorithm", "")).upper()
                    val = str(chk.get("Value", "")).strip()
                    if alg == "BLAKE3" and len(val) == 64:
                        blake3_hex = val
                    elif alg == "MD5":
                        md5_hex = val

                asset_entry: dict[str, Any] = {
                    "href": f"https://catalogue.dataspace.copernicus.eu/odata/v1/Products({prod_id})/$value",
                    "type": "application/x-netcdf",
                    "title": prod_name,
                    "file:size": int(prod.get("ContentLength") or 0),
                    "roles": ["data", "l2-ch4-column"],
                }
                if blake3_hex:
                    asset_entry["ipld_cid"] = asset_digest_to_cid_link(blake3_hex=blake3_hex)
                    asset_entry["checksum:blake3"] = blake3_hex
                else:
                    asset_entry["ipld_cid"] = capture_link
                if md5_hex:
                    asset_entry["checksum:md5"] = md5_hex

                props = {
                    "platform": "sentinel-5p",
                    "instruments": ["tropomi"],
                    "s5p:product_name": prod_name,
                    "s5p:processing_mode": "NRTI" if "_NRTI_" in prod_name else "OFFL",
                    "s5p:spectral_band_nm": "2305-2385",
                    "s5p:spatial_resolution_km": "7.0x5.5",
                    "start_datetime": start_iso,
                    "end_datetime": end_iso,
                    "source_catalog": "copernicus-cdse-odata-v1",
                }
                cid, raw_cbor, stac_doc = build_ipld_stac_item(
                    item_id=f"s5p:{prod_name}",
                    collection="sentinel-5p-l2-ch4",
                    modality="SWIR_SENTINEL5P_TROPOMI_CH4",
                    datetime_utc=start_iso,
                    bbox=item_bbox,
                    geometry=geo,
                    properties=props,
                    assets={"l2_ch4_netcdf": asset_entry},
                    upstream_links=[capture_link],
                )
                items_out.append((cid, raw_cbor, stac_doc))

        # Corroborate with Microsoft Planetary Computer STAC v1
        pc_query = {
            "collections": ["sentinel-5p-l2-netcdf"],
            "bbox": [min_lon, min_lat, max_lon, max_lat],
            "query": {"s5p:product_name": {"eq": "ch4"}},
            "limit": min(2, limit),
        }
        pc_doc, pc_rcpt = fetch_json_with_receipt(
            "sentinel5p_planetary_computer_stac",
            cls.PC_STAC_SEARCH_URL,
            method="POST",
            json_body=pc_query,
            timeout_sec=12.0,
        )
        receipts.append(pc_rcpt)

        if isinstance(pc_doc, dict) and pc_doc.get("features"):
            pc_cap_link = CIDLink.from_cid(pc_rcpt.raw_cidv1)
            for feat in pc_doc["features"]:
                fid = str(feat.get("id"))
                fprops = feat.get("properties") or {}
                dt_iso = str(fprops.get("datetime") or fprops.get("start_datetime") or pc_rcpt.fetched_at_utc)
                fbbox = feat.get("bbox") or [min_lon, min_lat, max_lon, max_lat]
                fgeom = feat.get("geometry") or {
                    "type": "Point",
                    "coordinates": [0.5 * (fbbox[0] + fbbox[2]), 0.5 * (fbbox[1] + fbbox[3])],
                }
                ch4_asset = (feat.get("assets") or {}).get("ch4") or {}
                href = str(ch4_asset.get("href") or cls.PC_STAC_SEARCH_URL)

                cid, raw_cbor, stac_doc = build_ipld_stac_item(
                    item_id=f"s5p-pc:{fid}",
                    collection="sentinel-5p-l2-netcdf",
                    modality="SWIR_SENTINEL5P_TROPOMI_CH4",
                    datetime_utc=dt_iso,
                    bbox=[float(x) for x in fbbox[:4]],
                    geometry=fgeom,
                    properties={
                        "platform": "sentinel-5p",
                        "instruments": ["tropomi"],
                        "s5p:orbit": int(fprops.get("sat:absolute_orbit") or 0),
                        "s5p:collection_number": str(fprops.get("s5p:collection_identifier") or "03"),
                        "source_catalog": "microsoft-planetary-computer-stac-v1",
                    },
                    assets={
                        "ch4": {
                            "href": href,
                            "type": str(ch4_asset.get("type") or "application/x-netcdf"),
                            "ipld_cid": asset_digest_to_cid_link(raw_bytes=href.encode("utf-8")),
                            "roles": ["data"],
                        }
                    },
                    upstream_links=[pc_cap_link],
                )
                items_out.append((cid, raw_cbor, stac_doc))

        return items_out, receipts
