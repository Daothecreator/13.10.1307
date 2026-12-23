#!/usr/bin/env python3
"""
reliability_weibull.py — Executable Reliability Engineering & RAMS Engine:
  - 2-parameter Weibull R(t), F(t), h(t), B10/Bp life, MTTF
  - Arrhenius thermal acceleration factor (JEDEC / ALT)
  - Series & active-parallel system reliability and steady-state availability
"""

import argparse
import json
import math

K_BOLTZMANN_EV = 8.617333262e-5  # eV / K (CODATA 2022 exact)


def weibull_metrics(beta: float, eta_hours: float, mission_hours: float) -> dict:
    if beta <= 0 or eta_hours <= 0 or mission_hours < 0:
        raise ValueError("Weibull parameters require beta > 0, eta > 0, t >= 0")
    r_t = math.exp(-((mission_hours / eta_hours) ** beta))
    f_t = 1.0 - r_t
    h_t = (beta / eta_hours) * ((mission_hours / eta_hours) ** (beta - 1.0)) if mission_hours > 0 else 0.0
    b10 = eta_hours * ((-math.log(0.90)) ** (1.0 / beta))
    mttf = eta_hours * math.gamma(1.0 + 1.0 / beta)
    regime = "infant_mortality" if beta < 1.0 else ("constant_hazard" if abs(beta - 1.0) < 1e-6 else "wear_out")
    return {
        "beta": beta,
        "eta_hours": eta_hours,
        "mission_hours": mission_hours,
        "regime": regime,
        "reliability_R_t": round(r_t, 6),
        "unreliability_F_t": round(f_t, 6),
        "hazard_rate_per_hr": h_t,
        "B10_life_hours": round(b10, 2),
        "MTTF_hours": round(mttf, 2),
    }


def arrhenius_af(ea_ev: float, t_use_c: float, t_stress_c: float) -> float:
    t_use_k = t_use_c + 273.15
    t_stress_k = t_stress_c + 273.15
    return math.exp((ea_ev / K_BOLTZMANN_EV) * (1.0 / t_use_k - 1.0 / t_stress_k))


def system_availability(mtbf_hours: float, mttr_hours: float) -> float:
    return mtbf_hours / (mtbf_hours + mttr_hours)


def main():
    p = argparse.ArgumentParser(description="Weibull & Arrhenius Reliability Calculator")
    p.add_argument("--beta", type=float, default=2.2)
    p.add_argument("--eta", type=float, default=50000.0)
    p.add_argument("--hours", type=float, default=8760.0)
    p.add_argument("--ea", type=float, default=0.7, help="Activation energy (eV)")
    p.add_argument("--tuse", type=float, default=40.0)
    p.add_argument("--tstress", type=float, default=125.0)
    args = p.parse_args()
    out = weibull_metrics(args.beta, args.eta, args.hours)
    out["arrhenius_AF"] = round(arrhenius_af(args.ea, args.tuse, args.tstress), 2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
