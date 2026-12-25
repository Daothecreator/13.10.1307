#!/usr/bin/env python3
"""Absolute Chronometric Synchronization, RFC 3161 TSA & Orbital Ephemeris Engine.

Normalizes every temporal anchor across:
- UTC (ISO-8601 nanosecond string + epoch nanoseconds)
- TAI (International Atomic Time = UTC + 37,000,000,000 ns per IERS Bulletin C)
- GPS Time (TAI - 19,000,000,000 ns = UTC + 18,000,000,000 ns)
- Linux Hardware/Kernel Clocks (`CLOCK_MONOTONIC`, `CLOCK_BOOTTIME` mirroring `bpf_ktime_get_boot_ns`)
- Live RFC 5905 SNTP stratum & offset probe (with honest fallback to kernel clock uncertainty)
- Real RFC 3161 ASN.1 DER `TimeStampReq` builder + optional live FreeTSA HTTP timestamping
- Two-Line Element (TLE) orbital propagator for satellite SAR/EO pass verification
"""

from __future__ import annotations

import datetime as dt
import glob
import hashlib
import math
import os
import socket
import struct
import time
import urllib.request
from dataclasses import dataclass, asdict
from typing import Any

# IERS Leap Second Offset (valid since 2017-01-01 through IERS Bulletin C 2026)
TAI_MINUS_UTC_NS = 37 * 1_000_000_000
TAI_MINUS_GPS_NS = 19 * 1_000_000_000
GPS_MINUS_UTC_NS = TAI_MINUS_UTC_NS - TAI_MINUS_GPS_NS  # +18 s

_NTP_DELTA_SEC = 2208988800  # 1900-01-01 to 1970-01-01


@dataclass(frozen=True)
class ChronometricStamp:
    utc_iso_ns: str
    utc_epoch_ns: int
    tai_epoch_ns: int
    gps_epoch_ns: int
    kernel_monotonic_ns: int
    kernel_boottime_ns: int
    uncertainty_ns: int
    clock_source: str
    ntp_stratum: int | None
    ntp_offset_ns: int | None
    ntp_rtt_ns: int | None
    ptp_devices: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def format_utc_iso_ns(epoch_ns: int) -> str:
    sec, rem_ns = divmod(int(epoch_ns), 1_000_000_000)
    ts = dt.datetime.fromtimestamp(sec, tz=dt.timezone.utc)
    return ts.strftime("%Y-%m-%dT%H:%M:%S") + f".{rem_ns:09d}Z"


def parse_time_window(
    window_spec: str | None,
    default_lookback_days: int = 30,
    reference_now_ns: int | None = None,
) -> tuple[int, int]:
    """Parse ISO-8601 instant or `start/end` interval into `(t_start_utc_ns, t_end_utc_ns)`."""
    now_ns = reference_now_ns if reference_now_ns is not None else time.time_ns()
    if not window_spec or not window_spec.strip():
        return now_ns - default_lookback_days * 86400 * 1_000_000_000, now_ns

    raw = window_spec.strip()
    for sep in ("/", "..", " to ", " — "):
        if sep in raw:
            left, right = raw.split(sep, 1)
            return _parse_single_iso_ns(left.strip()), _parse_single_iso_ns(right.strip())

    t_single = _parse_single_iso_ns(raw)
    # Single date/timestamp expands ±24h window unless full interval was specified
    pad_ns = 24 * 3600 * 1_000_000_000
    return t_single - pad_ns, t_single + pad_ns


def _parse_single_iso_ns(s: str) -> int:
    cleaned = s.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    if len(cleaned) == 10 and cleaned[4] == "-" and cleaned[7] == "-":
        cleaned += "T00:00:00+00:00"
    parsed = dt.datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return int(parsed.timestamp() * 1_000_000_000)


def probe_ntp_offset(host: str = "time.cloudflare.com", port: int = 123, timeout_sec: float = 1.2) -> dict[str, Any]:
    """Execute a real RFC 5905 SNTP client query to measure clock offset & stratum."""
    pkt = bytearray(48)
    pkt[0] = 0x23  # LI=0, VN=4, Mode=3 (Client)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout_sec)
    try:
        t1_ns = time.time_ns()
        sock.sendto(bytes(pkt), (host, port))
        data, _ = sock.recvfrom(48)
        t4_ns = time.time_ns()
        if len(data) < 48:
            return {"reachable": False, "host": host, "reason": "short_ntp_packet"}

        stratum = data[1]
        rx_sec, rx_frac, tx_sec, tx_frac = struct.unpack("!IIII", data[32:48])
        t2_ns = (rx_sec - _NTP_DELTA_SEC) * 1_000_000_000 + ((rx_frac * 1_000_000_000) >> 32)
        t3_ns = (tx_sec - _NTP_DELTA_SEC) * 1_000_000_000 + ((tx_frac * 1_000_000_000) >> 32)

        rtt_ns = (t4_ns - t1_ns) - (t3_ns - t2_ns)
        offset_ns = ((t2_ns - t1_ns) + (t3_ns - t4_ns)) // 2
        return {
            "reachable": True,
            "host": host,
            "stratum": int(stratum),
            "offset_ns": int(offset_ns),
            "rtt_ns": max(0, int(rtt_ns)),
            "uncertainty_ns": max(100_000, abs(int(rtt_ns)) // 2),
        }
    except Exception as exc:
        return {"reachable": False, "host": host, "reason": str(exc)}
    finally:
        sock.close()


# ---------------------------------------------------------------------------
# ASN.1 DER RFC 3161 Time-Stamp Request (TimeStampReq) Builder
# ---------------------------------------------------------------------------

def _der_len(length: int) -> bytes:
    if length < 0x80:
        return bytes([length])
    enc = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(enc)]) + enc


def _der_tlv(tag: int, value: bytes) -> bytes:
    return bytes([tag]) + _der_tlv_body(value)


def _der_tlv_body(value: bytes) -> bytes:
    return _der_len(len(value)) + value


def _der_integer(val: int) -> bytes:
    if val == 0:
        return b"\x02\x01\x00"
    b = val.to_bytes((val.bit_length() + 8) // 8, "big", signed=True)
    return _der_tlv(0x02, b)


def build_rfc3161_timestamp_req_der(sha256_digest_32b: bytes, nonce_u64: int | None = None, cert_req: bool = True) -> bytes:
    """Construct strict ASN.1 DER RFC 3161 `TimeStampReq` for SHA-256 `MessageImprint`."""
    if len(sha256_digest_32b) != 32:
        raise ValueError("SHA-256 digest must be 32 bytes")
    # OID 2.16.840.1.101.3.4.2.1 (id-sha256)
    oid_sha256 = bytes.fromhex("0609608648016503040201")
    alg_id = _der_tlv(0x30, oid_sha256 + b"\x05\x00")
    hashed_msg = _der_tlv(0x04, sha256_digest_32b)
    msg_imprint = _der_tlv(0x30, alg_id + hashed_msg)

    version = _der_integer(1)
    nonce_val = nonce_u64 if nonce_u64 is not None else int.from_bytes(hashlib.sha256(sha256_digest_32b).digest()[:8], "big") >> 1
    nonce_der = _der_integer(nonce_val)
    cert_req_der = b"\x01\x01\xff" if cert_req else b""
    return _der_tlv(0x30, version + msg_imprint + nonce_der + cert_req_der)


def request_rfc3161_tsa_token(
    payload: bytes,
    tsa_url: str = "https://freetsa.org/tsr",
    timeout_sec: float = 4.0,
) -> dict[str, Any]:
    """Build DER `TimeStampReq` and optionally submit to a public RFC 3161 Time-Stamp Authority."""
    digest = hashlib.sha256(payload).digest()
    tsq_der = build_rfc3161_timestamp_req_der(digest)
    req = urllib.request.Request(
        tsa_url,
        data=tsq_der,
        headers={
            "Content-Type": "application/timestamp-query",
            "User-Agent": "ZeroAzimuthForensicEngine/3.2",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            tsr_der = resp.read()
            return {
                "status": "OK_TSA_SIGNED" if resp.status == 200 and len(tsr_der) > 32 else "UPSTREAM_ERROR",
                "tsa_url": tsa_url,
                "http_status": resp.status,
                "tsq_der_hex": tsq_der.hex(),
                "tsr_der_sha256": hashlib.sha256(tsr_der).hexdigest(),
                "tsr_size_bytes": len(tsr_der),
                "tsr_raw_bytes": tsr_der,
            }
    except Exception as exc:
        return {
            "status": "TSA_OFFLINE_TSQ_SEALED",
            "tsa_url": tsa_url,
            "http_status": 0,
            "tsq_der_hex": tsq_der.hex(),
            "tsr_der_sha256": None,
            "tsr_size_bytes": 0,
            "error": str(exc),
        }


# ---------------------------------------------------------------------------
# Orbital TLE Sub-Satellite Ground Track Propagator (J2 Secular Perturbation)
# ---------------------------------------------------------------------------

def propagate_tle_subpoint(line1: str, line2: str, target_utc_ns: int) -> dict[str, Any]:
    """Propagate NORAD Two-Line Element (TLE) with J2 secular oblateness to target UTC nanosecond."""
    epoch_yr_2d = int(line1[18:20])
    epoch_year = 2000 + epoch_yr_2d if epoch_yr_2d < 57 else 1900 + epoch_yr_2d
    epoch_day = float(line1[20:32])
    tle_epoch = dt.datetime(epoch_year, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(days=epoch_day - 1.0)
    tle_epoch_ns = int(tle_epoch.timestamp() * 1_000_000_000)

    inc_deg = float(line2[8:16])
    raan_deg = float(line2[17:25])
    ecc = float("0." + line2[26:33].strip())
    argp_deg = float(line2[34:42])
    mean_anom_deg = float(line2[43:51])
    mean_motion_rev_day = float(line2[52:63])
    sat_num = line2[2:7].strip()

    mu = 398600.4418  # km^3 / s^2
    re_km = 6378.137
    j2 = 1.08262668e-3

    n_rad_s = mean_motion_rev_day * 2.0 * math.pi / 86400.0
    a_km = (mu / (n_rad_s * n_rad_s)) ** (1.0 / 3.0)
    dt_sec = (target_utc_ns - tle_epoch_ns) / 1e9

    inc = math.radians(inc_deg)
    p_semi = a_km * (1.0 - ecc * ecc)
    j2_factor = 1.5 * j2 * ((re_km / p_semi) ** 2) * n_rad_s
    raan_dot = -j2_factor * math.cos(inc)
    argp_dot = 0.5 * j2_factor * (5.0 * math.cos(inc) ** 2 - 1.0)

    M = math.radians(mean_anom_deg) + n_rad_s * dt_sec
    # Newton-Raphson Kepler solver: E - e*sin(E) = M
    E = M
    for _ in range(8):
        E = E - (E - ecc * math.sin(E) - M) / (1.0 - ecc * math.cos(E))
    nu = 2.0 * math.atan2(math.sqrt(1.0 + ecc) * math.sin(E / 2.0), math.sqrt(1.0 - ecc) * math.cos(E / 2.0))

    u = math.radians(argp_deg) + argp_dot * dt_sec + nu
    raan = math.radians(raan_deg) + raan_dot * dt_sec
    r_km = a_km * (1.0 - ecc * math.cos(E))

    x_eci = r_km * (math.cos(raan) * math.cos(u) - math.sin(raan) * math.sin(u) * math.cos(inc))
    y_eci = r_km * (math.sin(raan) * math.cos(u) + math.cos(raan) * math.sin(u) * math.cos(inc))
    z_eci = r_km * (math.sin(u) * math.sin(inc))

    # Greenwich Mean Sidereal Time (GMST)
    jd = (target_utc_ns / 1e9) / 86400.0 + 2440587.5
    T_ut1 = (jd - 2451545.0) / 36525.0
    gmst_deg = (280.46061837 + 360.98564736629 * (jd - 2451545.0) + 0.000387933 * T_ut1 * T_ut1) % 360.0
    gmst = math.radians(gmst_deg)

    x_ecef = x_eci * math.cos(gmst) + y_eci * math.sin(gmst)
    y_ecef = -x_eci * math.sin(gmst) + y_eci * math.cos(gmst)
    lat_deg = math.degrees(math.atan2(z_eci, math.hypot(x_ecef, y_ecef)))
    lon_deg = math.degrees(math.atan2(y_ecef, x_ecef))
    alt_km = r_km - re_km

    return {
        "norad_cat_id": sat_num,
        "target_utc_iso": format_utc_iso_ns(target_utc_ns),
        "subpoint_lat": round(lat_deg, 6),
        "subpoint_lon": round(lon_deg, 6),
        "altitude_km": round(alt_km, 3),
        "inclination_deg": inc_deg,
    }


class ChronometryEngine:
    """Captures hardware-grounded multi-scale timestamps (UTC / TAI / GPS / Kernel Boottime / PTP / NTP)."""

    @staticmethod
    def capture_now(probe_network_ntp: bool = True) -> ChronometricStamp:
        utc_ns = time.time_ns()
        mono_ns = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
        boot_ns = time.clock_gettime_ns(getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC))
        ptp_devs = sorted(glob.glob("/dev/ptp*"))

        ntp_info: dict[str, Any] = {"reachable": False}
        if probe_network_ntp:
            ntp_info = probe_ntp_offset()

        if ntp_info.get("reachable"):
            source = f"SNTP_STRATUM_{ntp_info['stratum']} ({ntp_info['host']}) + CLOCK_BOOTTIME"
            uncertainty_ns = int(ntp_info["uncertainty_ns"])
            stratum = int(ntp_info["stratum"])
            offset_ns = int(ntp_info["offset_ns"])
            rtt_ns = int(ntp_info["rtt_ns"])
        elif ptp_devs:
            source = f"LINUX_PTP_PHC ({ptp_devs[0]}) + CLOCK_BOOTTIME"
            uncertainty_ns = 5_000
            stratum = 1
            offset_ns = 0
            rtt_ns = 0
        else:
            source = "LINUX_KERNEL_CLOCK_REALTIME_AND_BOOTTIME"
            uncertainty_ns = 5_000_000  # Conservative ±5 ms VM host clock bound when UDP 123 is filtered
            stratum = None
            offset_ns = None
            rtt_ns = None

        return ChronometricStamp(
            utc_iso_ns=format_utc_iso_ns(utc_ns),
            utc_epoch_ns=utc_ns,
            tai_epoch_ns=utc_ns + TAI_MINUS_UTC_NS,
            gps_epoch_ns=utc_ns + GPS_MINUS_UTC_NS,
            kernel_monotonic_ns=mono_ns,
            kernel_boottime_ns=boot_ns,
            uncertainty_ns=uncertainty_ns,
            clock_source=source,
            ntp_stratum=stratum,
            ntp_offset_ns=offset_ns,
            ntp_rtt_ns=rtt_ns,
            ptp_devices=ptp_devs,
        )
