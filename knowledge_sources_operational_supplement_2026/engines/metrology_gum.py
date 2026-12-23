#!/usr/bin/env python3
"""
metrology_gum.py — Executable JCGM 100:2008 (GUM) Measurement Uncertainty,
ISO/IEC 17043 En-Score, and AIAG/ISO 22514 Process Capability (Cp, Cpk, Pp, Ppk) Engine.
"""

import argparse
import json
import math
import statistics
from typing import Callable


def type_a_uncertainty(samples: list[float]) -> tuple[float, float, int]:
    """Returns (mean, standard_uncertainty_uA, degrees_of_freedom)."""
    n = len(samples)
    if n < 2:
        raise ValueError("Type A uncertainty requires >= 2 repeated observations")
    mean = statistics.fmean(samples)
    s = statistics.stdev(samples)
    return mean, s / math.sqrt(n), n - 1


def type_b_uncertainty(half_width: float, distribution: str = "rectangular") -> float:
    """Converts half-width a into standard uncertainty uB."""
    if distribution == "rectangular":
        return half_width / math.sqrt(3.0)
    if distribution == "triangular":
        return half_width / math.sqrt(6.0)
    if distribution == "normal_k2":
        return half_width / 2.0
    raise ValueError(f"Unsupported distribution: {distribution}")


def propagate_gum(
    func: Callable[..., float],
    values: list[float],
    uncertainties: list[float],
    dofs: list[float],
    k: float = 2.0,
) -> dict:
    """First-order GUM uncertainty propagation via central-difference Jacobian + Welch-Satterthwaite."""
    y0 = func(*values)
    variance = 0.0
    ws_denom = 0.0
    sensitivities = []
    for i, (x, u, nu) in enumerate(zip(values, uncertainties, dofs)):
        h = max(1e-8 * abs(x), 1e-9)
        x_plus = list(values); x_plus[i] += h
        x_minus = list(values); x_minus[i] -= h
        ci = (func(*x_plus) - func(*x_minus)) / (2.0 * h)
        sensitivities.append(ci)
        contrib = (ci * u) ** 2
        variance += contrib
        if nu and math.isfinite(nu):
            ws_denom += (contrib ** 2) / nu
    uc = math.sqrt(variance)
    nu_eff = (variance ** 2) / ws_denom if ws_denom > 0 else float("inf")
    return {
        "y_estimate": y0,
        "u_combined": uc,
        "expanded_U": k * uc,
        "coverage_factor_k": k,
        "nu_effective": round(nu_eff, 2) if math.isfinite(nu_eff) else "infinite",
        "sensitivity_coefficients": sensitivities,
    }


def en_score(x_lab: float, u_lab: float, x_ref: float, u_ref: float) -> dict:
    """ISO/IEC 17043 interlaboratory En-score (satisfactory if |En| <= 1.0)."""
    en = (x_lab - x_ref) / math.sqrt(u_lab ** 2 + u_ref ** 2)
    return {"En": round(en, 4), "satisfactory": abs(en) <= 1.0}


def process_capability(samples: list[float], lsl: float, usl: float) -> dict:
    mean = statistics.fmean(samples)
    s_overall = statistics.stdev(samples)
    cp = (usl - lsl) / (6.0 * s_overall)
    cpk = min((usl - mean) / (3.0 * s_overall), (mean - lsl) / (3.0 * s_overall))
    return {
        "n": len(samples),
        "mean": round(mean, 6),
        "stdev": round(s_overall, 6),
        "Pp_Cp": round(cp, 4),
        "Ppk_Cpk": round(cpk, 4),
        "capable_1_33": cpk >= 1.33,
    }


def main():
    p = argparse.ArgumentParser(description="JCGM 100:2008 GUM & Process Capability Calculator")
    p.add_argument("--demo", action="store_true", help="Run Ohm's Law R = V/I GUM demonstration")
    args = p.parse_args()
    # Example: R = V / I with V = 10.002 V (u=0.003 V, nu=19), I = 0.5001 A (u=0.0004 A, nu=inf)
    res = propagate_gum(lambda v, i: v / i, [10.002, 0.5001], [0.003, 0.0004], [19, float("inf")], k=2.0)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
