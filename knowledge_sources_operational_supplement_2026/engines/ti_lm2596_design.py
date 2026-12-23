#!/usr/bin/env python3
"""
ti_lm2596_design.py — Texas Instruments LM2596 (SNVS124G, rev. Mar 2023) &
LM2596S-ADJEVM (SNVU536) Buck Converter Electrical & Thermal Design Calculator.

Implements exact datasheet equations:
  - Feedback divider: R2 = R1 * (Vout / 1.23 - 1)
  - Duty cycle D = (Vout + Vd) / (Vin - Vsat + Vd)
  - Volt-microsecond constant E*T = (Vin - Vout - Vsat) * (Vout + Vd) / (Vin - Vsat + Vd) * (1000 / f_kHz)
  - Inductance L for target ripple ratio r (typically 0.30 of Iout)
  - Efficiency estimate, power dissipation, and junction temperature Tj = Ta + Ploss * Rtheta_JA
"""

import argparse
import json

V_REF = 1.23       # V (LM2596-ADJ nominal reference)
F_SW_KHZ = 150.0   # kHz (typical switching frequency)
V_SAT = 1.16       # V (internal NPN switch saturation voltage at 3A)
V_DIODE = 0.50     # V (Schottky catch diode forward drop, e.g. 1N5824 / B340A)
V_IN_MAX = 40.0    # V (absolute operating limit)
I_OUT_MAX = 3.0    # A (rated output current)
T_J_MAX = 125.0    # degC (max operating junction temp)


def design_lm2596(
    v_in: float,
    v_out: float,
    i_out: float,
    r1_ohm: float = 1000.0,
    ripple_ratio: float = 0.30,
    t_amb_c: float = 25.0,
    r_theta_ja: float = 35.0,
) -> dict:
    violations = []
    if not (4.5 <= v_in <= V_IN_MAX):
        violations.append(f"Vin={v_in}V outside operating range [4.5, 40.0]V")
    if not (1.23 <= v_out <= min(37.0, v_in - 2.0)):
        violations.append(f"Vout={v_out}V violates headroom (1.23V <= Vout <= Vin-2V)")
    if not (0.05 <= i_out <= I_OUT_MAX):
        violations.append(f"Iout={i_out}A outside rated range [0.05, 3.0]A")

    r2_ohm = r1_ohm * ((v_out / V_REF) - 1.0)
    duty = (v_out + V_DIODE) / (v_in - V_SAT + V_DIODE)
    period_us = 1000.0 / F_SW_KHZ
    et_v_us = (v_in - v_out - V_SAT) * duty * period_us

    delta_i_l = ripple_ratio * i_out
    l_uh = ((v_in - v_out - V_SAT) * duty * period_us) / delta_i_l
    i_peak = i_out + delta_i_l / 2.0

    # Output capacitor selection (target <= 1% Vout ripple)
    v_ripple_target = 0.01 * v_out
    max_esr_ohm = v_ripple_target / delta_i_l

    # Loss model: conduction + switching + quiescent (10 mA active)
    p_cond_ic = i_out * V_SAT * duty
    p_sw_ic = 0.5 * v_in * i_out * 40e-9 * (F_SW_KHZ * 1e3)
    p_q_ic = v_in * 0.010
    p_ic_total = p_cond_ic + p_sw_ic + p_q_ic
    p_diode = i_out * V_DIODE * (1.0 - duty)
    p_out = v_out * i_out
    efficiency_pct = 100.0 * p_out / (p_out + p_ic_total + p_diode)
    t_j_c = t_amb_c + p_ic_total * r_theta_ja
    if t_j_c > T_J_MAX:
        violations.append(f"Tj={t_j_c:.1f}C exceeds T_J_MAX={T_J_MAX}C (requires lower Rtheta_JA heatsink)")

    return {
        "device": "TI LM2596S-ADJ (SNVS124G / SNVU536)",
        "inputs": {"v_in_V": v_in, "v_out_V": v_out, "i_out_A": i_out, "t_amb_C": t_amb_c, "r_theta_ja_C_W": r_theta_ja},
        "feedback_divider": {"r1_ohm": round(r1_ohm, 1), "r2_ohm": round(r2_ohm, 1)},
        "switching": {
            "f_sw_kHz": F_SW_KHZ,
            "duty_cycle": round(duty, 4),
            "et_V_us": round(et_v_us, 2),
            "inductance_uH": round(l_uh, 1),
            "delta_i_l_A": round(delta_i_l, 3),
            "i_peak_A": round(i_peak, 3),
            "max_cout_esr_ohm": round(max_esr_ohm, 4),
        },
        "thermal_and_efficiency": {
            "p_out_W": round(p_out, 2),
            "p_ic_loss_W": round(p_ic_total, 3),
            "p_diode_loss_W": round(p_diode, 3),
            "efficiency_pct": round(efficiency_pct, 2),
            "t_junction_C": round(t_j_c, 1),
        },
        "datasheet_compliant": len(violations) == 0,
        "violations": violations,
    }


def main():
    p = argparse.ArgumentParser(description="TI LM2596 Buck Converter Calculator (SNVS124G)")
    p.add_argument("--vin", type=float, default=24.0)
    p.add_argument("--vout", type=float, default=5.0)
    p.add_argument("--iout", type=float, default=2.0)
    p.add_argument("--r1", type=float, default=1000.0)
    p.add_argument("--tamb", type=float, default=25.0)
    p.add_argument("--rtheta", type=float, default=35.0)
    args = p.parse_args()
    print(json.dumps(design_lm2596(args.vin, args.vout, args.iout, args.r1, 0.30, args.tamb, args.rtheta), indent=2))


if __name__ == "__main__":
    main()
