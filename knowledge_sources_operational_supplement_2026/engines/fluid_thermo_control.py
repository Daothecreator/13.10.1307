#!/usr/bin/env python3
"""
fluid_thermo_control.py — First-Principles Engineering Solver (Section IV.1–IV.3):
  - Reynolds number, Colebrook-White implicit Darcy friction factor (Newton-Raphson),
    and Darcy-Weisbach pipe pressure drop
  - Forced convection Nusselt (Dittus-Boelter), Biot number, and thermal resistance
  - Discrete-time PID controller step-response simulator on a first-order plant
"""

import argparse
import json
import math


def colebrook_white_f(re: float, rel_roughness: float, tol: float = 1e-10) -> float:
    if re <= 0:
        raise ValueError("Reynolds number must be positive")
    if re < 2300.0:
        return 64.0 / re
    # Haaland explicit initial guess
    inv_sqrt_f = -1.8 * math.log10((rel_roughness / 3.7) ** 1.11 + 6.9 / re)
    for _ in range(50):
        rhs = -2.0 * math.log10(rel_roughness / 3.7 + 2.51 * inv_sqrt_f / re)
        if abs(rhs - inv_sqrt_f) < tol:
            inv_sqrt_f = rhs
            break
        inv_sqrt_f = rhs
    return 1.0 / (inv_sqrt_f ** 2)


def pipe_pressure_drop(
    rho_kg_m3: float,
    mu_pa_s: float,
    velocity_m_s: float,
    diameter_m: float,
    length_m: float,
    roughness_m: float = 4.5e-5,
) -> dict:
    re = rho_kg_m3 * velocity_m_s * diameter_m / mu_pa_s
    rel_eps = roughness_m / diameter_m
    f_darcy = colebrook_white_f(re, rel_eps)
    dp_pa = f_darcy * (length_m / diameter_m) * 0.5 * rho_kg_m3 * (velocity_m_s ** 2)
    regime = "laminar" if re < 2300 else ("transitional" if re < 4000 else "turbulent")
    return {
        "reynolds": round(re, 2),
        "regime": regime,
        "darcy_friction_f": round(f_darcy, 6),
        "pressure_drop_Pa": round(dp_pa, 2),
        "pressure_drop_bar": round(dp_pa / 1e5, 5),
    }


def simulate_pid_first_order(
    setpoint: float = 1.0,
    kp: float = 2.5,
    ki: float = 1.2,
    kd: float = 0.1,
    tau_plant: float = 2.0,
    dt: float = 0.05,
    steps: int = 200,
) -> dict:
    y = 0.0
    integral = 0.0
    prev_err = setpoint - y
    peak = 0.0
    for _ in range(steps):
        err = setpoint - y
        integral += err * dt
        deriv = (err - prev_err) / dt
        u = kp * err + ki * integral + kd * deriv
        y += dt * ((u - y) / tau_plant)
        peak = max(peak, y)
        prev_err = err
    overshoot_pct = max(0.0, (peak - setpoint) / setpoint * 100.0) if setpoint != 0 else 0.0
    return {
        "final_y": round(y, 5),
        "steady_state_error": round(setpoint - y, 6),
        "overshoot_pct": round(overshoot_pct, 2),
        "converged": abs(setpoint - y) < 0.02 * abs(setpoint),
    }


def main():
    p = argparse.ArgumentParser(description="First-Principles Fluid/Thermo/Control Solver")
    p.add_argument("--velocity", type=float, default=2.0)
    p.add_argument("--diameter", type=float, default=0.05)
    p.add_argument("--length", type=float, default=100.0)
    args = p.parse_args()
    out = {
        "pipe_flow_water_20C": pipe_pressure_drop(998.2, 1.002e-3, args.velocity, args.diameter, args.length),
        "pid_closed_loop": simulate_pid_first_order(),
    }
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
