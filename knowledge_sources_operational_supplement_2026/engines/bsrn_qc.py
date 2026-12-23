#!/usr/bin/env python3
"""
bsrn_qc.py — Executable BSRN Recommended Quality Control v2.0 Engine
(Long & Dutton 2002; Roesch et al. 2011; PANGAEA PAY station #21).

Implements:
  - Solar position (zenith angle theta_z, cos(theta_z) = mu0, Earth-Sun distance AU)
  - Physically Possible Limits (PPL) for SWD, DIR, DIF, LWD
  - Extremely Rare Limits (ERL) for SWD, DIR, DIF, LWD
  - Component-sum closure check (SWD vs DIF + DIR * mu0) and diffuse ratio (DIF / SWD)
  - Direct PANGAEA .tab file parser & CLI
"""

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path

SOLAR_CONSTANT_S0 = 1368.0  # W/m^2 (BSRN QC v2.0 canonical reference)


def solar_geometry(dt_utc: datetime, lat_deg: float, lon_deg: float) -> tuple[float, float, float]:
    """Returns (zenith_deg, mu0, sa_wm2) using Spencer (1971) equations."""
    doy = dt_utc.timetuple().tm_yday
    frac_hour = dt_utc.hour + dt_utc.minute / 60.0 + dt_utc.second / 3600.0
    gamma = 2.0 * math.pi * (doy - 1 + (frac_hour - 12.0) / 24.0) / 365.0

    # Equation of time (minutes) and declination (radians)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma)
        + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma)
        + 0.001480 * math.sin(3 * gamma)
    )

    # Earth-Sun distance correction factor (1/r_AU^2)
    ecc = (
        1.000110
        + 0.034221 * math.cos(gamma)
        + 0.001280 * math.sin(gamma)
        + 0.000719 * math.cos(2 * gamma)
        + 0.000077 * math.sin(2 * gamma)
    )
    sa = SOLAR_CONSTANT_S0 * ecc

    tst = (frac_hour * 60.0 + eqtime + 4.0 * lon_deg) % 1440.0
    ha_deg = tst / 4.0 - 180.0
    ha = math.radians(ha_deg)
    lat = math.radians(lat_deg)

    mu0 = math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(ha)
    mu0_clamped = max(-1.0, min(1.0, mu0))
    zenith_deg = math.degrees(math.acos(mu0_clamped))
    return zenith_deg, mu0_clamped, sa


def check_record(
    dt_utc: datetime,
    lat_deg: float,
    lon_deg: float,
    swd: float | None = None,
    dir_rad: float | None = None,
    dif: float | None = None,
    lwd: float | None = None,
) -> dict:
    zenith_deg, mu0, sa = solar_geometry(dt_utc, lat_deg, lon_deg)
    mu0_pos = max(0.0, mu0)
    flags = []

    # Physically Possible Limits (PPL)
    if swd is not None:
        ppl_swd_max = sa * 1.5 * (mu0_pos ** 1.2) + 100.0
        erl_swd_max = sa * 1.2 * (mu0_pos ** 1.2) + 50.0
        if not (-4.0 <= swd <= ppl_swd_max):
            flags.append(f"SWD_PPL_FAIL({swd:.1f} vs [-4,{ppl_swd_max:.1f}])")
        elif not (-2.0 <= swd <= erl_swd_max):
            flags.append(f"SWD_ERL_WARN({swd:.1f} vs [-2,{erl_swd_max:.1f}])")

    if dir_rad is not None:
        ppl_dir_max = sa
        erl_dir_max = sa * 0.95 * (mu0_pos ** 0.2) + 10.0 if mu0_pos > 0 else 10.0
        if not (-4.0 <= dir_rad <= ppl_dir_max):
            flags.append(f"DIR_PPL_FAIL({dir_rad:.1f} vs [-4,{ppl_dir_max:.1f}])")
        elif not (-2.0 <= dir_rad <= erl_dir_max):
            flags.append(f"DIR_ERL_WARN({dir_rad:.1f} vs [-2,{erl_dir_max:.1f}])")

    if dif is not None:
        ppl_dif_max = sa * 0.95 * (mu0_pos ** 1.2) + 50.0
        erl_dif_max = sa * 0.75 * (mu0_pos ** 1.2) + 30.0
        if not (-4.0 <= dif <= ppl_dif_max):
            flags.append(f"DIF_PPL_FAIL({dif:.1f} vs [-4,{ppl_dif_max:.1f}])")
        elif not (-2.0 <= dif <= erl_dif_max):
            flags.append(f"DIF_ERL_WARN({dif:.1f} vs [-2,{erl_dif_max:.1f}])")

    if lwd is not None:
        if not (40.0 <= lwd <= 700.0):
            flags.append(f"LWD_PPL_FAIL({lwd:.1f} vs [40,700])")
        elif not (60.0 <= lwd <= 500.0):
            flags.append(f"LWD_ERL_WARN({lwd:.1f} vs [60,500])")

    # Component-sum closure check (SWD vs SumSW = DIF + DIR * mu0)
    closure_ratio = None
    if swd is not None and dir_rad is not None and dif is not None and mu0_pos > 0:
        sum_sw = dif + dir_rad * mu0_pos
        if sum_sw > 50.0:
            closure_ratio = swd / sum_sw
            if zenith_deg < 75.0 and not (0.92 <= closure_ratio <= 1.08):
                flags.append(f"CLOSURE_FAIL(ratio={closure_ratio:.3f}, z={zenith_deg:.1f})")
            elif 75.0 <= zenith_deg <= 93.0 and not (0.85 <= closure_ratio <= 1.15):
                flags.append(f"CLOSURE_LOWSUN_FAIL(ratio={closure_ratio:.3f}, z={zenith_deg:.1f})")

    # Diffuse ratio check
    if swd is not None and dif is not None and swd > 50.0:
        dr = dif / swd
        if zenith_deg < 75.0 and dr > 1.05:
            flags.append(f"DIFFUSE_RATIO_FAIL({dr:.3f})")
        elif 75.0 <= zenith_deg <= 93.0 and dr > 1.10:
            flags.append(f"DIFFUSE_RATIO_LOWSUN_FAIL({dr:.3f})")

    return {
        "timestamp_utc": dt_utc.isoformat(),
        "zenith_deg": round(zenith_deg, 3),
        "mu0": round(mu0, 5),
        "sa_wm2": round(sa, 2),
        "closure_ratio": round(closure_ratio, 4) if closure_ratio is not None else None,
        "status": "PASS" if not flags else "FLAGGED",
        "flags": flags,
    }


def evaluate_pangaea_tab(tab_path: Path, lat_deg: float = 46.8123, lon_deg: float = 6.9422) -> dict:
    lines = tab_path.read_text(encoding="utf-8", errors="replace").splitlines()
    start = 0
    for i, ln in enumerate(lines):
        if ln.strip() == "*/":
            start = i + 1
            break
    header = lines[start].split("\t")
    col_idx = {h.split("[")[0].strip().lower(): idx for idx, h in enumerate(header)}

    def get_float(parts, key):
        idx = col_idx.get(key)
        if idx is None or idx >= len(parts) or parts[idx].strip() == "":
            return None
        return float(parts[idx])

    total = passed = flagged = 0
    for ln in lines[start + 1 :]:
        if not ln.strip():
            continue
        parts = ln.split("\t")
        dt = datetime.fromisoformat(parts[0].strip()).replace(tzinfo=timezone.utc)
        res = check_record(
            dt,
            lat_deg,
            lon_deg,
            swd=get_float(parts, "swd"),
            dir_rad=get_float(parts, "dir"),
            dif=get_float(parts, "dif"),
            lwd=get_float(parts, "lwd"),
        )
        total += 1
        if res["status"] == "PASS":
            passed += 1
        else:
            flagged += 1
    return {"file": str(tab_path), "total_rows": total, "passed": passed, "flagged": flagged}


def main():
    p = argparse.ArgumentParser(description="BSRN Recommended QC v2.0 Engine (Payerne PAY default)")
    p.add_argument("--tab-file", help="Path to PANGAEA BSRN .tab file")
    p.add_argument("--lat", type=float, default=46.8123, help="Station latitude (deg N)")
    p.add_argument("--lon", type=float, default=6.9422, help="Station longitude (deg E)")
    p.add_argument("--timestamp", default="2025-07-15T11:30:00Z", help="Single-point UTC ISO8601")
    p.add_argument("--swd", type=float, default=865.0)
    p.add_argument("--dir", dest="dir_rad", type=float, default=820.0)
    p.add_argument("--dif", type=float, default=145.0)
    p.add_argument("--lwd", type=float, default=355.0)
    args = p.parse_args()

    if args.tab_file:
        out = evaluate_pangaea_tab(Path(args.tab_file), args.lat, args.lon)
    else:
        dt = datetime.fromisoformat(args.timestamp.replace("Z", "+00:00"))
        out = check_record(dt, args.lat, args.lon, args.swd, args.dir_rad, args.dif, args.lwd)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
