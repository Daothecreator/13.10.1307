#!/usr/bin/env python3
"""SpatioTemporal Asset Catalog (STAC v1.0.0) -> IPLD DAG-CBOR Normalizer & DGGS Spatial Indexer.

Ingests physical, orbital, maritime, and electric-grid telemetry uniformly as STAC v1.0.0 Items
serialized into deterministic IPLD DAG-CBOR blocks (`multicodec = 0x71`) where raw L1B/L2/CSV/JSON
asset digests embed directly as CBOR Tag-42 `CIDLink` references (`bafkrei...` / `bafkr4i...`),
indexed on deterministic H3-compatible 64-bit spatial cells (resolutions 4, 7, and 9) and WGS84 R-tree bounds.
"""

from __future__ import annotations

import math
from typing import Any

from fabric.ipld_dag_cbor import (
    CIDLink,
    MULTICODEC_RAW,
    MULTIHASH_BLAKE3,
    MULTIHASH_SHA2_256,
    compute_raw_cidv1,
    encode_ipld_block,
    format_cidv1_from_digest,
)
from fabric.telemetry_sls import normalize_iso8601_utc, validate_ontology_entity

try:
    import h3 as _native_h3  # type: ignore[import-not-found]
    DGGS_BACKEND = "native_h3_v4"
except ImportError:
    _native_h3 = None
    DGGS_BACKEND = "deterministic_h3_64bit_grid"


EARTH_RADIUS_M = 6_371_008.8


def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in meters on WGS84 mean spherical radius."""
    phi1 = math.radians(float(lat1))
    phi2 = math.radians(float(lat2))
    dphi = math.radians(float(lat2) - float(lat1))
    dlam = math.radians(float(lon2) - float(lon1))
    a = math.sin(0.5 * dphi) ** 2 + math.cos(phi1) * math.cos(phi2) * (math.sin(0.5 * dlam) ** 2)
    return 2.0 * EARTH_RADIUS_M * math.atan2(math.sqrt(min(1.0, a)), math.sqrt(max(0.0, 1.0 - a)))


def latlon_to_dggs_cell(lat: float, lon: float, res: int = 7) -> str:
    """Compute 15-hex-char 64-bit hierarchical spatial cell index (`8{res:x}...`)."""
    if not (0 <= res <= 15):
        raise ValueError(f"DGGS resolution must be in 0..15, got {res}")
    if _native_h3 is not None:
        return str(_native_h3.latlng_to_cell(float(lat), float(lon), int(res)))

    bits = 4 + int(round((res / 15.0) * 21))
    n_lat = 1 << bits
    n_lon = 1 << (bits + 1)
    lat_c = min(max(float(lat), -90.0), 89.9999999)
    lon_c = ((float(lon) + 180.0) % 360.0) - 180.0
    q_lat = min(n_lat - 1, max(0, int(math.floor(((lat_c + 90.0) / 180.0) * n_lat))))
    q_lon = min(n_lon - 1, max(0, int(math.floor(((lon_c + 180.0) / 360.0) * n_lon))))
    val = ((0x80 | int(res)) << 52) | ((q_lat & 0x3FFFFFF) << 26) | (q_lon & 0x3FFFFFF)
    return f"{val:015x}"


def asset_digest_to_cid_link(
    raw_bytes: bytes | None = None,
    sha256_hex: str | None = None,
    blake3_hex: str | None = None,
    multihash_1220_hex: str | None = None,
) -> CIDLink:
    """Construct an IPLD Tag-42 `CIDLink` from raw asset bytes or verified SHA-256 / BLAKE3 digests."""
    if multihash_1220_hex is not None:
        mh = multihash_1220_hex.lower().strip()
        if mh.startswith("1220") and len(mh) == 68:
            digest = bytes.fromhex(mh[4:])
            cid_str, _ = format_cidv1_from_digest(digest, codec=MULTICODEC_RAW, mh_code=MULTIHASH_SHA2_256)
            return CIDLink.from_cid(cid_str)
        raise ValueError(f"Expected 34-byte sha2-256 multihash hex '1220...', got: {multihash_1220_hex!r}")
    if sha256_hex is not None:
        digest = bytes.fromhex(sha256_hex.strip())
        if len(digest) != 32:
            raise ValueError("SHA-256 digest must be 32 bytes")
        cid_str, _ = format_cidv1_from_digest(digest, codec=MULTICODEC_RAW, mh_code=MULTIHASH_SHA2_256)
        return CIDLink.from_cid(cid_str)
    if blake3_hex is not None:
        digest = bytes.fromhex(blake3_hex.strip())
        if len(digest) != 32:
            raise ValueError("BLAKE3 digest must be 32 bytes")
        cid_str, _ = format_cidv1_from_digest(digest, codec=MULTICODEC_RAW, mh_code=MULTIHASH_BLAKE3)
        return CIDLink.from_cid(cid_str)
    if raw_bytes is not None:
        return CIDLink.from_cid(compute_raw_cidv1(raw_bytes))
    raise ValueError("Must supply raw_bytes, sha256_hex, blake3_hex, or multihash_1220_hex")


def build_ipld_stac_item(
    item_id: str,
    collection: str,
    modality: str,
    datetime_utc: str,
    bbox: list[float],
    geometry: dict[str, Any],
    properties: dict[str, Any],
    assets: dict[str, dict[str, Any]],
    upstream_links: list[CIDLink] | None = None,
) -> tuple[str, bytes, dict[str, Any]]:
    """Build a canonical STAC v1.0.0 Item with IPLD Tag-42 asset CID links and serialize to DAG-CBOR.

    Returns `(stac_item_cid, dag_cbor_bytes, stac_ipld_dict)`.
    """
    if len(bbox) != 4:
        raise ValueError(f"STAC bbox must be [min_lon, min_lat, max_lon, max_lat], got {bbox}")
    min_lon, min_lat, max_lon, max_lat = [float(x) for x in bbox]
    if not (-180.0 <= min_lon <= 180.0 and -180.0 <= max_lon <= 180.0 and -90.0 <= min_lat <= 90.0 and -90.0 <= max_lat <= 90.0):
        raise ValueError(f"WGS84 bbox out of bounds: {bbox}")

    centroid_lat = 0.5 * (min_lat + max_lat)
    centroid_lon = 0.5 * (min_lon + max_lon)
    norm_dt = normalize_iso8601_utc(datetime_utc)

    dggs_r4 = latlon_to_dggs_cell(centroid_lat, centroid_lon, 4)
    dggs_r7 = latlon_to_dggs_cell(centroid_lat, centroid_lon, 7)
    dggs_r9 = latlon_to_dggs_cell(centroid_lat, centroid_lon, 9)

    enriched_props = dict(properties)
    enriched_props.update(
        {
            "datetime": norm_dt,
            "causal:modality": modality,
            "causal:dggs_backend": DGGS_BACKEND,
            "causal:dggs_r4": dggs_r4,
            "causal:dggs_r7": dggs_r7,
            "causal:dggs_r9": dggs_r9,
            "causal:centroid_lat": round(centroid_lat, 7),
            "causal:centroid_lon": round(centroid_lon, 7),
        }
    )

    stac_doc: dict[str, Any] = {
        "type": "Feature",
        "stac_version": "1.0.0",
        "stac_extensions": [
            "https://stac-extensions.github.io/file/v2.1.0/schema.json",
        ],
        "id": item_id,
        "collection": collection,
        "bbox": [round(min_lon, 7), round(min_lat, 7), round(max_lon, 7), round(max_lat, 7)],
        "geometry": geometry,
        "properties": enriched_props,
        "assets": assets,
        "causal_parents": list(upstream_links or []),
    }

    validate_ontology_entity(
        stac_doc,
        primary_key_field="id",
        required_string_fields=("type", "stac_version", "collection"),
        allow_nested_Coordinate_arrays=True,
    )
    cid_str, cbor_bytes, _ = encode_ipld_block(stac_doc)
    return cid_str, cbor_bytes, stac_doc
