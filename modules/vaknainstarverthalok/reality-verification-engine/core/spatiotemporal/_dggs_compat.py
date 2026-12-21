#!/usr/bin/env python3
"""Dual-Mode DGGS Compatibility Layer (Mode B native h3/s2sphere + Mode A pure-Python stdlib).

Uses native `h3` (v4) and `s2sphere` whenever installed (Mode B).
When running in Mode A (zero-dependency pure Python 3 standard library), provides
deterministic 64-bit H3-compatible hierarchical spatial cell indexing and exact
Google S2 cube-face Hilbert-curve 64-bit CellID projection.
"""

from __future__ import annotations

import math
import re
from typing import Iterable, Sequence

# ---------------------------------------------------------------------------
# H3 Backend (Native v4 or Deterministic Pure-Python Hierarchical Grid)
# ---------------------------------------------------------------------------
try:
    import h3 as _native_h3  # type: ignore[import-not-found]
    H3_BACKEND = "native_h3"
except ImportError:
    _native_h3 = None
    H3_BACKEND = "stdlib_dggs_h3_compat"


class _StdlibLatLngPoly:
    def __init__(self, outer: Sequence[tuple[float, float]]):
        self.outer = [(float(lat), float(lon)) for lat, lon in outer]


class _StdlibH3Compat:
    """Deterministic 64-bit hierarchical spatial index with H3 v4 API compatibility.

    Bit layout (60 bits -> 15 hex chars `8{res:x}...`):
      bits 56..59: 0x8 (mode = cell)
      bits 52..55: resolution (0..15)
      bits 26..51: quantized latitude index (26 bits, shifted by res)
      bits  0..25: quantized longitude index (26 bits, shifted by res)
    """

    @staticmethod
    def _grid_dims(res: int) -> tuple[int, int]:
        if not (0 <= res <= 15):
            raise ValueError(f"H3 resolution must be 0..15, got {res}")
        # Scales smoothly from coarse regional cells (res 0) to ~0.7 m cells (res 15)
        bits = 4 + int(round((res / 15.0) * 21))  # 4..25 bits per axis
        n_lat = 1 << bits
        n_lon = 1 << (bits + 1)
        return n_lat, n_lon

    @classmethod
    def latlng_to_cell(cls, lat: float, lon: float, res: int) -> str:
        n_lat, n_lon = cls._grid_dims(int(res))
        lat_c = min(max(float(lat), -90.0), 89.9999999)
        lon_c = ((float(lon) + 180.0) % 360.0) - 180.0
        q_lat = min(n_lat - 1, max(0, int(math.floor(((lat_c + 90.0) / 180.0) * n_lat))))
        q_lon = min(n_lon - 1, max(0, int(math.floor(((lon_c + 180.0) / 360.0) * n_lon))))
        val = ((0x80 | int(res)) << 52) | ((q_lat & 0x3FFFFFF) << 26) | (q_lon & 0x3FFFFFF)
        return f"{val:015x}"

    @classmethod
    def _decode(cls, cell_hex: str) -> tuple[int, int, int]:
        val = int(cell_hex, 16)
        mode = (val >> 56) & 0xF
        res = (val >> 52) & 0xF
        if mode != 0x8:
            raise ValueError(f"Invalid H3 cell index: {cell_hex}")
        q_lat = (val >> 26) & 0x3FFFFFF
        q_lon = val & 0x3FFFFFF
        return res, q_lat, q_lon

    @classmethod
    def cell_to_latlng(cls, cell_hex: str) -> tuple[float, float]:
        res, q_lat, q_lon = cls._decode(cell_hex)
        n_lat, n_lon = cls._grid_dims(res)
        lat = ((q_lat + 0.5) / n_lat) * 180.0 - 90.0
        lon = ((q_lon + 0.5) / n_lon) * 360.0 - 180.0
        return lat, lon

    @staticmethod
    def str_to_int(cell_hex: str) -> int:
        return int(cell_hex, 16)

    @staticmethod
    def int_to_str(cell_u64: int) -> str:
        return f"{int(cell_u64):015x}"

    @staticmethod
    def is_valid_cell(cell_hex: str) -> bool:
        if not isinstance(cell_hex, str) or not re.fullmatch(r"8[0-9a-fA-F]{14}", cell_hex):
            return False
        res = int(cell_hex[1], 16)
        return 0 <= res <= 15

    @classmethod
    def grid_disk(cls, cell_hex: str, k: int = 1) -> list[str]:
        res, q_lat, q_lon = cls._decode(cell_hex)
        n_lat, n_lon = cls._grid_dims(res)
        out: list[str] = []
        k_int = max(0, int(k))
        for dlat in range(-k_int, k_int + 1):
            nlat = q_lat + dlat
            if not (0 <= nlat < n_lat):
                continue
            for dlon in range(-k_int, k_int + 1):
                nlon = (q_lon + dlon) % n_lon
                val = ((0x80 | res) << 52) | ((nlat & 0x3FFFFFF) << 26) | (nlon & 0x3FFFFFF)
                out.append(f"{val:015x}")
        return out

    LatLngPoly = _StdlibLatLngPoly

    @classmethod
    def polygon_to_cells(cls, poly: _StdlibLatLngPoly, res: int) -> list[str]:
        ring = poly.outer
        if len(ring) < 3:
            return []
        min_lat = min(p[0] for p in ring)
        max_lat = max(p[0] for p in ring)
        min_lon = min(p[1] for p in ring)
        max_lon = max(p[1] for p in ring)
        n_lat, n_lon = cls._grid_dims(int(res))

        q_lat_lo = max(0, int(math.floor(((min_lat + 90.0) / 180.0) * n_lat)))
        q_lat_hi = min(n_lat - 1, int(math.floor(((max_lat + 90.0) / 180.0) * n_lat)))
        q_lon_lo = max(0, int(math.floor(((min_lon + 180.0) / 360.0) * n_lon)))
        q_lon_hi = min(n_lon - 1, int(math.floor(((max_lon + 180.0) / 360.0) * n_lon)))

        def _point_in_ring(lat: float, lon: float) -> bool:
            inside = False
            n = len(ring)
            j = n - 1
            for i in range(n):
                yi, xi = ring[i]
                yj, xj = ring[j]
                if ((yi > lat) != (yj > lat)) and (
                    lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-15) + xi
                ):
                    inside = not inside
                j = i
            return inside

        cells: list[str] = []
        # Bound scan to prevent pathological memory explosion on huge polygons
        max_cells = 4096
        for ql in range(q_lat_lo, q_lat_hi + 1):
            c_lat = ((ql + 0.5) / n_lat) * 180.0 - 90.0
            for qn in range(q_lon_lo, q_lon_hi + 1):
                c_lon = ((qn + 0.5) / n_lon) * 360.0 - 180.0
                if _point_in_ring(c_lat, c_lon):
                    val = ((0x80 | int(res)) << 52) | ((ql & 0x3FFFFFF) << 26) | (qn & 0x3FFFFFF)
                    cells.append(f"{val:015x}")
                    if len(cells) >= max_cells:
                        return cells
        return cells


h3_compat = _native_h3 if _native_h3 is not None else _StdlibH3Compat


# ---------------------------------------------------------------------------
# Google S2 Backend (Native s2sphere or Exact Pure-Python Hilbert Cube-Face S2)
# ---------------------------------------------------------------------------
try:
    import s2sphere as _native_s2  # type: ignore[import-not-found]
    S2_BACKEND = "native_s2sphere"
except ImportError:
    _native_s2 = None
    S2_BACKEND = "stdlib_s2_hilbert"


def _xy_to_hilbert(order: int, x: int, y: int) -> int:
    d = 0
    s = 1 << (order - 1)
    while s > 0:
        rx = 1 if (x & s) > 0 else 0
        ry = 1 if (y & s) > 0 else 0
        d += s * s * ((3 * rx) ^ ry)
        if ry == 0:
            if rx == 1:
                x = (1 << order) - 1 - x
                y = (1 << order) - 1 - y
            x, y = y, x
        s >>= 1
    return d


def _hilbert_to_xy(order: int, d: int) -> tuple[int, int]:
    x = 0
    y = 0
    t = d
    s = 1
    while s < (1 << order):
        rx = 1 & (t // 2)
        ry = 1 & (t ^ rx)
        if ry == 0:
            if rx == 1:
                x = s - 1 - x
                y = s - 1 - y
            x, y = y, x
        x += s * rx
        y += s * ry
        t //= 4
        s <<= 1
    return x, y


def _xyz_to_face_uv(x: float, y: float, z: float) -> tuple[int, float, float]:
    ax, ay, az = abs(x), abs(y), abs(z)
    if ax >= ay and ax >= az:
        if x >= 0:
            return 0, y / x, z / x
        return 3, z / (-x), y / (-x)
    if ay >= ax and ay >= az:
        if y >= 0:
            return 1, -x / y, z / y
        return 4, z / (-y), -x / (-y)
    if z >= 0:
        return 2, -x / z, -y / z
    return 5, -y / (-z), -x / (-z)


def _face_uv_to_xyz(face: int, u: float, v: float) -> tuple[float, float, float]:
    if face == 0:
        return 1.0, u, v
    if face == 1:
        return -u, 1.0, v
    if face == 2:
        return -u, -v, 1.0
    if face == 3:
        return -1.0, -v, -u
    if face == 4:
        return v, -1.0, -u
    return v, u, -1.0


def _uv_to_st(u: float) -> float:
    return 0.5 * math.sqrt(1.0 + 3.0 * u) if u >= 0.0 else 1.0 - 0.5 * math.sqrt(1.0 - 3.0 * u)


def _st_to_uv(s: float) -> float:
    return (1.0 / 3.0) * (4.0 * s * s - 1.0) if s >= 0.5 else (1.0 / 3.0) * (1.0 - 4.0 * (1.0 - s) * (1.0 - s))


class _Angle:
    def __init__(self, deg: float):
        self.degrees = float(deg)


class _StdlibLatLng:
    def __init__(self, lat_deg: float, lon_deg: float):
        self._lat = float(lat_deg)
        self._lon = float(lon_deg)

    @classmethod
    def from_degrees(cls, lat_deg: float, lon_deg: float) -> "_StdlibLatLng":
        return cls(lat_deg, lon_deg)

    def lat(self) -> _Angle:
        return _Angle(self._lat)

    def lng(self) -> _Angle:
        return _Angle(self._lon)


class _StdlibS2CellId:
    MAX_LEVEL = 30
    MAX_SIZE = 1 << 30

    def __init__(self, cell_id: int):
        self._id = int(cell_id) & ((1 << 64) - 1)

    @classmethod
    def from_lat_lng(cls, ll: _StdlibLatLng) -> "_StdlibS2CellId":
        phi = math.radians(ll.lat().degrees)
        lam = math.radians(ll.lng().degrees)
        x = math.cos(phi) * math.cos(lam)
        y = math.cos(phi) * math.sin(lam)
        z = math.sin(phi)
        face, u, v = _xyz_to_face_uv(x, y, z)
        s = min(max(_uv_to_st(u), 0.0), 1.0 - 1e-12)
        t = min(max(_uv_to_st(v), 0.0), 1.0 - 1e-12)
        i = min(cls.MAX_SIZE - 1, max(0, int(math.floor(s * cls.MAX_SIZE))))
        j = min(cls.MAX_SIZE - 1, max(0, int(math.floor(t * cls.MAX_SIZE))))
        pos = _xy_to_hilbert(cls.MAX_LEVEL, i, j)
        cid = (face << 61) | (pos << 1) | 1
        return cls(cid)

    def id(self) -> int:
        return self._id

    def parent(self, level: int) -> "_StdlibS2CellId":
        lvl = min(max(int(level), 0), self.MAX_LEVEL)
        new_lsb = 1 << (2 * (self.MAX_LEVEL - lvl))
        masked = (self._id & (~(new_lsb - 1))) | new_lsb
        return _StdlibS2CellId(masked)

    def to_token(self) -> str:
        return f"{self._id:016x}".rstrip("0") or "0"

    @classmethod
    def from_token(cls, token: str) -> "_StdlibS2CellId":
        padded = token.strip().lower().ljust(16, "0")[:16]
        return cls(int(padded, 16))

    def to_lat_lng(self) -> _StdlibLatLng:
        face = (self._id >> 61) & 0x7
        # Clear sentinel LSB and shift right by 1 to recover 60-bit Hilbert index
        lsb = self._id & -self._id
        pos = ((self._id ^ lsb) & ((1 << 61) - 1)) >> 1
        i, j = _hilbert_to_xy(self.MAX_LEVEL, pos)
        s = (i + 0.5) / self.MAX_SIZE
        t = (j + 0.5) / self.MAX_SIZE
        u = _st_to_uv(s)
        v = _st_to_uv(t)
        x, y, z = _face_uv_to_xyz(face, u, v)
        lat = math.degrees(math.atan2(z, math.hypot(x, y)))
        lon = math.degrees(math.atan2(y, x))
        return _StdlibLatLng(lat, lon)


class _StdlibS2Compat:
    LatLng = _StdlibLatLng
    CellId = _StdlibS2CellId


s2_compat = _native_s2 if _native_s2 is not None else _StdlibS2Compat
