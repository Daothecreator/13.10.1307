#!/usr/bin/env python3
"""Discrete Global Grid Systems (DGGS) & Canonical Coordinate Normalization.

Unifies incompatible spatial representations into integer-indexed DGGS cells:
- Uber H3 (`h3` v4): `h3_res15` (~0.9 m²), `h3_res9` (~0.1 km²), `h3_res5` (regional) as `uint64` & hex
- Google S2 (`s2sphere`): `s2_cell_id` (`uint64` level-30 leaf & level-14 regional token)
- MGRS (Military Grid Reference System): exact WGS84 Transverse Mercator UTM + 100 km grid square (1 m precision)
- Open Location Code / Plus Codes (`8FVC9G8F+6W`): exact base-20 OLC encode & decode
- GeoJSON `Point` / `Polygon` centroid & full H3 polygon cell cover
"""

from __future__ import annotations

import json
import math
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, asdict
from typing import Any

from ._dggs_compat import h3_compat as h3, s2_compat as s2sphere

# WGS84 Ellipsoid Constants
_WGS84_A = 6378137.0
_WGS84_F = 1.0 / 298.257223563
_WGS84_E2 = _WGS84_F * (2.0 - _WGS84_F)
_WGS84_EP2 = _WGS84_E2 / (1.0 - _WGS84_E2)
_UTM_K0 = 0.9996

# Open Location Code (Plus Code) Base-20 Alphabet
_OLC_ALPHABET = "23456789CFGHJMPQRVWX"
_OLC_MAP = {ch: idx for idx, ch in enumerate(_OLC_ALPHABET)}

# MGRS Latitude Bands (80S to 84N, omitting I and O)
_MGRS_LAT_BANDS = "CDEFGHJKLMNPQRSTUVWX"
_MGRS_COL_SETS = ["ABCDEFGH", "JKLMNPQR", "STUVWXYZ"]
_MGRS_ROW_SETS = ["ABCDEFGHJKLMNPQRSTUV", "FGHJKLMNPQRSTUVABCDE"]


def encode_plus_code(lat: float, lon: float, code_length: int = 11) -> str:
    """Encode WGS84 (lat, lon) into an exact Open Location Code (Plus Code)."""
    lat_c = min(max(float(lat), -90.0), 90.0)
    if lat_c == 90.0:
        lat_c -= 1e-12
    lon_c = ((float(lon) + 180.0) % 360.0) - 180.0

    # Grid refinement step (11th digit, 5x4 subgrid inside 1/8000 deg cell)
    grid_char = ""
    if code_length >= 11:
        r_idx = int(math.floor((lat_c + 90.0) * 40000.0)) % 5
        c_idx = int(math.floor((lon_c + 180.0) * 32000.0)) % 4
        grid_char = _OLC_ALPHABET[r_idx * 4 + c_idx]

    lat_pair_val = int(math.floor((lat_c + 90.0) * 8000.0))
    lon_pair_val = int(math.floor((lon_c + 180.0) * 8000.0))

    pairs: list[str] = []
    for _ in range(5):
        lon_digit = _OLC_ALPHABET[lon_pair_val % 20]
        lat_digit = _OLC_ALPHABET[lat_pair_val % 20]
        pairs.append(lat_digit + lon_digit)
        lat_pair_val //= 20
        lon_pair_val //= 20
    pairs.reverse()
    raw10 = "".join(pairs)
    return f"{raw10[:8]}+{raw10[8:]}{grid_char}"


def decode_plus_code(code: str) -> tuple[float, float]:
    """Decode full Open Location Code (e.g. '8FVC9G8F+6W') into WGS84 center (lat, lon)."""
    cleaned = code.strip().upper().replace("+", "")
    if len(cleaned) < 8 or any(c not in _OLC_MAP for c in cleaned):
        raise ValueError(f"Invalid full Plus Code: {code!r}")

    lat_deg = -90.0
    lon_deg = -180.0
    place_val = 20.0
    pair_len = min(len(cleaned), 10)
    for i in range(0, pair_len, 2):
        lat_deg += _OLC_MAP[cleaned[i]] * place_val
        lon_deg += _OLC_MAP[cleaned[i + 1]] * place_val
        place_val /= 20.0

    lat_res = place_val * 20.0
    lon_res = place_val * 20.0
    if len(cleaned) >= 11:
        g = _OLC_MAP[cleaned[10]]
        row = g // 4
        col = g % 4
        lat_res /= 5.0
        lon_res /= 4.0
        lat_deg += row * lat_res
        lon_deg += col * lon_res

    return round(lat_deg + 0.5 * lat_res, 7), round(lon_deg + 0.5 * lon_res, 7)


def latlon_to_mgrs(lat: float, lon: float, precision: int = 5) -> str:
    """Convert WGS84 (lat, lon) to 1-meter precision Military Grid Reference System (MGRS)."""
    if lat < -80.0 or lat > 84.0:
        # Polar UPS fallback notation
        pole = "Z" if lat > 84.0 else "A"
        return f"UPS-{pole} {lat:.5f},{lon:.5f}"

    lon_norm = ((lon + 180.0) % 360.0) - 180.0
    zone = int(math.floor((lon_norm + 180.0) / 6.0)) + 1
    if 56.0 <= lat < 64.0 and 3.0 <= lon_norm < 12.0:
        zone = 32
    elif 72.0 <= lat <= 84.0:
        if 0.0 <= lon_norm < 9.0:
            zone = 31
        elif 9.0 <= lon_norm < 21.0:
            zone = 33
        elif 21.0 <= lon_norm < 33.0:
            zone = 35
        elif 33.0 <= lon_norm < 42.0:
            zone = 37

    band_idx = min(int(math.floor((lat + 80.0) / 8.0)), 19)
    band = _MGRS_LAT_BANDS[band_idx]

    phi = math.radians(lat)
    lam = math.radians(lon_norm)
    lam0 = math.radians((zone - 1) * 6 - 180 + 3)

    sin_p = math.sin(phi)
    cos_p = math.cos(phi)
    tan_p = math.tan(phi)

    N = _WGS84_A / math.sqrt(1.0 - _WGS84_E2 * sin_p * sin_p)
    T = tan_p * tan_p
    C = _WGS84_EP2 * cos_p * cos_p
    A = cos_p * (lam - lam0)

    e4 = _WGS84_E2 * _WGS84_E2
    e6 = e4 * _WGS84_E2
    M = _WGS84_A * (
        (1.0 - _WGS84_E2 / 4.0 - 3.0 * e4 / 64.0 - 5.0 * e6 / 256.0) * phi
        - (3.0 * _WGS84_E2 / 8.0 + 3.0 * e4 / 32.0 + 45.0 * e6 / 1024.0) * math.sin(2.0 * phi)
        + (15.0 * e4 / 256.0 + 45.0 * e6 / 1024.0) * math.sin(4.0 * phi)
        - (35.0 * e6 / 3072.0) * math.sin(6.0 * phi)
    )

    easting = _UTM_K0 * N * (
        A
        + (1.0 - T + C) * (A ** 3) / 6.0
        + (5.0 - 18.0 * T + T * T + 72.0 * C - 58.0 * _WGS84_EP2) * (A ** 5) / 120.0
    ) + 500000.0

    northing = _UTM_K0 * (
        M
        + N * tan_p * (
            (A * A) / 2.0
            + (5.0 - T + 9.0 * C + 4.0 * C * C) * (A ** 4) / 24.0
            + (61.0 - 58.0 * T + T * T + 600.0 * C - 330.0 * _WGS84_EP2) * (A ** 6) / 720.0
        )
    )
    if lat < 0.0:
        northing += 10000000.0

    col_idx = int(math.floor(easting / 100000.0)) - 1
    col_letter = _MGRS_COL_SETS[(zone - 1) % 3][max(0, min(7, col_idx))]
    row_idx = int(math.floor(northing / 100000.0)) % 20
    row_letter = _MGRS_ROW_SETS[(zone - 1) % 2][row_idx]

    scale = 10 ** (5 - precision)
    e_rem = int(math.floor(easting % 100000.0)) // scale
    n_rem = int(math.floor(northing % 100000.0)) // scale
    return f"{zone:02d}{band} {col_letter}{row_letter} {e_rem:0{precision}d} {n_rem:0{precision}d}"


def mgrs_to_latlon(mgrs_str: str) -> tuple[float, float]:
    """Inverse MGRS -> WGS84 (lat, lon) via series expansion."""
    compact = re.sub(r"\s+", "", mgrs_str.strip().upper())
    m = re.match(r"^(\d{1,2})([C-X])([A-Z])([A-Z])(\d+)$", compact)
    if not m:
        raise ValueError(f"Invalid MGRS coordinate string: {mgrs_str!r}")
    zone = int(m.group(1))
    band = m.group(2)
    col_l = m.group(3)
    row_l = m.group(4)
    digits = m.group(5)
    if len(digits) % 2 != 0 or len(digits) > 10:
        raise ValueError(f"MGRS numeric part must have even length <= 10: {digits}")
    half = len(digits) // 2
    scale = 10 ** (5 - half)
    e_sub = (int(digits[:half]) + 0.5) * scale
    n_sub = (int(digits[half:]) + 0.5) * scale

    col_set = _MGRS_COL_SETS[(zone - 1) % 3]
    row_set = _MGRS_ROW_SETS[(zone - 1) % 2]
    if col_l not in col_set or row_l not in row_set:
        raise ValueError(f"Invalid MGRS 100km grid square {col_l}{row_l} for zone {zone}")

    easting = (col_set.index(col_l) + 1) * 100000.0 + e_sub
    base_n = row_set.index(row_l) * 100000.0 + n_sub

    band_idx = _MGRS_LAT_BANDS.index(band)
    approx_lat = -80.0 + band_idx * 8.0 + 4.0
    # Resolve 2,000,000 m northing cycle from latitude band
    approx_rad = math.radians(approx_lat)
    approx_m = _WGS84_A * approx_rad * _UTM_K0
    if approx_lat < 0.0:
        approx_m += 10000000.0
    northing = base_n
    while northing < approx_m - 1000000.0:
        northing += 2000000.0

    y = northing - (10000000.0 if band < "N" else 0.0)
    x = easting - 500000.0
    M = y / _UTM_K0
    e4 = _WGS84_E2 * _WGS84_E2
    e6 = e4 * _WGS84_E2
    mu = M / (_WGS84_A * (1.0 - _WGS84_E2 / 4.0 - 3.0 * e4 / 64.0 - 5.0 * e6 / 256.0))
    e1 = (1.0 - math.sqrt(1.0 - _WGS84_E2)) / (1.0 + math.sqrt(1.0 - _WGS84_E2))
    phi1 = (
        mu
        + (3.0 * e1 / 2.0 - 27.0 * (e1 ** 3) / 32.0) * math.sin(2.0 * mu)
        + (21.0 * e1 * e1 / 16.0 - 55.0 * (e1 ** 4) / 32.0) * math.sin(4.0 * mu)
        + (151.0 * (e1 ** 3) / 96.0) * math.sin(6.0 * mu)
    )
    sin1 = math.sin(phi1)
    cos1 = math.cos(phi1)
    tan1 = math.tan(phi1)
    N1 = _WGS84_A / math.sqrt(1.0 - _WGS84_E2 * sin1 * sin1)
    T1 = tan1 * tan1
    C1 = _WGS84_EP2 * cos1 * cos1
    R1 = _WGS84_A * (1.0 - _WGS84_E2) / ((1.0 - _WGS84_E2 * sin1 * sin1) ** 1.5)
    D = x / (N1 * _UTM_K0)

    lat_rad = phi1 - (N1 * tan1 / R1) * (
        D * D / 2.0
        - (5.0 + 3.0 * T1 + 10.0 * C1 - 4.0 * C1 * C1 - 9.0 * _WGS84_EP2) * (D ** 4) / 24.0
        + (61.0 + 90.0 * T1 + 298.0 * C1 + 45.0 * T1 * T1 - 252.0 * _WGS84_EP2 - 3.0 * C1 * C1) * (D ** 6) / 720.0
    )
    lon0 = math.radians((zone - 1) * 6 - 180 + 3)
    lon_rad = lon0 + (
        D
        - (1.0 + 2.0 * T1 + C1) * (D ** 3) / 6.0
        + (5.0 - 2.0 * C1 + 28.0 * T1 - 3.0 * C1 * C1 + 8.0 * _WGS84_EP2 + 24.0 * T1 * T1) * (D ** 5) / 120.0
    ) / cos1
    return round(math.degrees(lat_rad), 7), round(math.degrees(lon_rad), 7)


@dataclass(frozen=True)
class SpatialAnchorRecord:
    input_raw: str
    resolution_method: str
    lat: float
    lon: float
    elevation_m: float
    z_min_m: float
    z_max_m: float
    h3_res15_hex: str
    h3_res15_u64: int
    h3_res9_hex: str
    h3_res9_u64: int
    h3_res5_hex: str
    h3_res5_u64: int
    s2_level30_u64: int
    s2_level30_token: str
    s2_level14_u64: int
    s2_level14_token: str
    mgrs_1m: str
    olc_plus_code: str
    polygon_h3_res9_cover: list[str]
    geocoder_display_name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class DggsSpatialNormalizer:
    """Normalizes coordinates, H3, S2, MGRS, Plus Codes, GeoJSON, or real Nominatim addresses."""

    NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
    USER_AGENT = "ZeroAzimuthForensicEngine/3.2 (raresoundbox@gmail.com; FLA-POL-2026-ZA01)"

    @classmethod
    def from_lat_lon(
        cls,
        lat: float,
        lon: float,
        elevation_m: float = 0.0,
        delta_z_m: float = 150.0,
        input_raw: str = "",
        method: str = "EXPLICIT_WGS84",
        polygon_cover: list[str] | None = None,
        display_name: str | None = None,
    ) -> SpatialAnchorRecord:
        lat_f = float(lat)
        lon_f = float(lon)
        if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
            raise ValueError(f"Coordinates out of WGS84 bounds: ({lat_f}, {lon_f})")

        h15 = h3.latlng_to_cell(lat_f, lon_f, 15)
        h9 = h3.latlng_to_cell(lat_f, lon_f, 9)
        h5 = h3.latlng_to_cell(lat_f, lon_f, 5)

        s2_ll = s2sphere.LatLng.from_degrees(lat_f, lon_f)
        s2_leaf = s2sphere.CellId.from_lat_lng(s2_ll)
        s2_reg = s2_leaf.parent(14)

        return SpatialAnchorRecord(
            input_raw=input_raw or f"{lat_f:.6f},{lon_f:.6f}",
            resolution_method=method,
            lat=round(lat_f, 7),
            lon=round(lon_f, 7),
            elevation_m=round(float(elevation_m), 3),
            z_min_m=round(float(elevation_m) - abs(delta_z_m), 3),
            z_max_m=round(float(elevation_m) + abs(delta_z_m), 3),
            h3_res15_hex=h15,
            h3_res15_u64=int(h3.str_to_int(h15)),
            h3_res9_hex=h9,
            h3_res9_u64=int(h3.str_to_int(h9)),
            h3_res5_hex=h5,
            h3_res5_u64=int(h3.str_to_int(h5)),
            s2_level30_u64=int(s2_leaf.id()),
            s2_level30_token=s2_leaf.to_token(),
            s2_level14_u64=int(s2_reg.id()),
            s2_level14_token=s2_reg.to_token(),
            mgrs_1m=latlon_to_mgrs(lat_f, lon_f, precision=5),
            olc_plus_code=encode_plus_code(lat_f, lon_f, code_length=11),
            polygon_h3_res9_cover=polygon_cover if polygon_cover is not None else [h9],
            geocoder_display_name=display_name,
        )

    @classmethod
    def resolve(
        cls,
        location_spec: str | dict[str, Any] | None,
        elevation_m: float = 0.0,
        delta_z_m: float = 150.0,
        allow_network_geocode: bool = True,
    ) -> tuple[SpatialAnchorRecord | None, dict[str, Any] | None]:
        """Resolve arbitrary spatial input into a canonical `SpatialAnchorRecord`.

        Returns `(anchor_or_none, optional_raw_network_capture_dict)`.
        Never fabricates coordinates if resolution fails or input is empty.
        """
        if location_spec is None:
            return None, None

        # 1. GeoJSON dict or JSON string
        if isinstance(location_spec, dict) or (
            isinstance(location_spec, str) and location_spec.strip().startswith("{")
        ):
            geo = location_spec if isinstance(location_spec, dict) else json.loads(location_spec)
            gtype = geo.get("type")
            if gtype == "Feature" and isinstance(geo.get("geometry"), dict):
                geo = geo["geometry"]
                gtype = geo.get("type")
            if gtype == "Point":
                coords = geo["coordinates"]
                lon_f, lat_f = float(coords[0]), float(coords[1])
                elev = float(coords[2]) if len(coords) >= 3 else elevation_m
                return cls.from_lat_lon(lat_f, lon_f, elev, delta_z_m, json.dumps(geo), "GEOJSON_POINT"), None
            if gtype == "Polygon":
                ring = geo["coordinates"][0]
                latlng_ring = [(float(pt[1]), float(pt[0])) for pt in ring]
                avg_lat = sum(p[0] for p in latlng_ring) / len(latlng_ring)
                avg_lon = sum(p[1] for p in latlng_ring) / len(latlng_ring)
                poly = h3.LatLngPoly(latlng_ring)
                cells = sorted(h3.polygon_to_cells(poly, 9))
                if not cells:
                    cells = [h3.latlng_to_cell(avg_lat, avg_lon, 9)]
                return cls.from_lat_lon(
                    avg_lat, avg_lon, elevation_m, delta_z_m, json.dumps(geo), "GEOJSON_POLYGON", polygon_cover=cells
                ), None

        raw = str(location_spec).strip()
        if not raw:
            return None, None

        # 2. Decimal `lat, lon` or `lat lon`
        m_ll = re.match(r"^\s*([+-]?\d+(?:\.\d+)?)\s*[,;\s]\s*([+-]?\d+(?:\.\d+)?)\s*$", raw)
        if m_ll:
            lat_f, lon_f = float(m_ll.group(1)), float(m_ll.group(2))
            if -90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0:
                return cls.from_lat_lon(lat_f, lon_f, elevation_m, delta_z_m, raw, "DECIMAL_LAT_LON"), None

        # 3. H3 hexadecimal cell index (15 hex chars starting with '8')
        if re.fullmatch(r"8[0-9a-fA-F]{14}", raw) and h3.is_valid_cell(raw.lower()):
            lat_f, lon_f = h3.cell_to_latlng(raw.lower())
            return cls.from_lat_lon(lat_f, lon_f, elevation_m, delta_z_m, raw, "H3_CELL_INDEX"), None

        # 4. Plus Code / Open Location Code
        if "+" in raw and re.fullmatch(r"[23456789CFGHJMPQRVWXcfghjmpqrvwx]{8}\+[23456789CFGHJMPQRVWXcfghjmpqrvwx]{2,4}", raw):
            lat_f, lon_f = decode_plus_code(raw)
            return cls.from_lat_lon(lat_f, lon_f, elevation_m, delta_z_m, raw, "OPEN_LOCATION_CODE"), None

        # 5. MGRS Grid String
        compact_mgrs = re.sub(r"\s+", "", raw.upper())
        if re.fullmatch(r"\d{1,2}[C-X][A-Z]{2}(\d{2}|\d{4}|\d{6}|\d{8}|\d{10})", compact_mgrs):
            lat_f, lon_f = mgrs_to_latlon(raw)
            return cls.from_lat_lon(lat_f, lon_f, elevation_m, delta_z_m, raw, "MGRS_GRID"), None

        # 6. S2 Cell Token (`s2:<token>`)
        if raw.lower().startswith("s2:"):
            token = raw[3:].strip()
            cid = s2sphere.CellId.from_token(token)
            ll = cid.to_lat_lng()
            return cls.from_lat_lon(ll.lat().degrees, ll.lng().degrees, elevation_m, delta_z_m, raw, "S2_CELL_TOKEN"), None

        # 7. Real OpenStreetMap Nominatim Geocoding (Zero Mock!)
        if allow_network_geocode:
            params = urllib.parse.urlencode({"q": raw, "format": "jsonv2", "limit": 1, "addressdetails": 1})
            url = f"{cls.NOMINATIM_URL}?{params}"
            req = urllib.request.Request(url, headers={"User-Agent": cls.USER_AGENT, "Accept": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=5.0) as resp:
                    body = resp.read()
                    parsed = json.loads(body.decode("utf-8"))
                    capture = {
                        "connector_id": "dggs_nominatim_geocode",
                        "request_url": url,
                        "http_status": resp.status,
                        "raw_bytes": body,
                        "status": "OK_DATA" if parsed else "OK_EMPTY",
                    }
                    if parsed and isinstance(parsed, list):
                        top = parsed[0]
                        lat_f = float(top["lat"])
                        lon_f = float(top["lon"])
                        disp = top.get("display_name")
                        return (
                            cls.from_lat_lon(
                                lat_f, lon_f, elevation_m, delta_z_m, raw, "OSM_NOMINATIM_GEOCODE", display_name=disp
                            ),
                            capture,
                        )
                    return None, capture
            except Exception as exc:
                return None, {
                    "connector_id": "dggs_nominatim_geocode",
                    "request_url": url,
                    "http_status": 0,
                    "raw_bytes": str(exc).encode("utf-8"),
                    "status": "UPSTREAM_ERROR",
                }

        return None, None
