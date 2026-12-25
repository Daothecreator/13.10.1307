#!/usr/bin/env python3
"""
First-Principles Restricted Hartree-Fock (RHF) SCF Ab Initio Quantum Chemistry Engine.
Uses published STO-3G Gaussian-Type Orbital (GTO) parameters (Hehre, Stewart, Pople 1969;
Szabo & Ostlund, Modern Quantum Chemistry, Chapter 3) with exact analytical 1-electron
and 2-electron repulsion integrals via the Boys function F_0(T).

Reference literature benchmarks:
  - H2  (R = 1.4000 Bohr, zeta_H = 1.24): E_RHF = -1.1167143 Ha (Szabo & Ostlund Table 3.4)
  - HeH+ (R = 1.4632 Bohr, zeta_He = 2.0925, zeta_H = 1.24): E_RHF = -2.860662 Ha (Szabo & Ostlund)
"""
from __future__ import annotations

import math
from typing import Dict, List, Tuple
import numpy as np
from scipy.special import erf

# STO-3G s-type primitive exponents & contraction coefficients for zeta = 1.0 (Hehre et al. 1969)
STO3G_ALPHA_UNIT = np.array([0.109818, 0.405771, 2.227660], dtype=np.float64)
STO3G_COEFF_UNIT = np.array([0.444635, 0.535328, 0.154329], dtype=np.float64)


def boys_f0(t: float) -> float:
    if t < 1e-8:
        return 1.0 - t / 3.0 + (t * t) / 10.0
    return 0.5 * math.sqrt(math.pi / t) * float(erf(math.sqrt(t)))


def gto_norm(alpha: float) -> float:
    return (2.0 * alpha / math.pi) ** 0.75


def primitive_overlap(a: float, b: float, ra: np.ndarray, rb: np.ndarray) -> float:
    p = a + b
    rab2 = float(np.dot(ra - rb, ra - rb))
    return gto_norm(a) * gto_norm(b) * ((math.pi / p) ** 1.5) * math.exp(-a * b * rab2 / p)


def primitive_kinetic(a: float, b: float, ra: np.ndarray, rb: np.ndarray) -> float:
    p = a + b
    mu = a * b / p
    rab2 = float(np.dot(ra - rb, ra - rb))
    s_ab = primitive_overlap(a, b, ra, rb)
    return mu * (3.0 - 2.0 * mu * rab2) * s_ab


def primitive_nuclear(
    a: float, b: float, ra: np.ndarray, rb: np.ndarray, rc: np.ndarray, zc: float
) -> float:
    p = a + b
    rp = (a * ra + b * rb) / p
    rab2 = float(np.dot(ra - rb, ra - rb))
    rpc2 = float(np.dot(rp - rc, rp - rc))
    return (
        -zc
        * gto_norm(a)
        * gto_norm(b)
        * (2.0 * math.pi / p)
        * math.exp(-a * b * rab2 / p)
        * boys_f0(p * rpc2)
    )


def primitive_eri(
    a: float, b: float, c: float, d: float,
    ra: np.ndarray, rb: np.ndarray, rc: np.ndarray, rd: np.ndarray
) -> float:
    p = a + b
    q = c + d
    rp = (a * ra + b * rb) / p
    rq = (c * rc + d * rd) / q
    rab2 = float(np.dot(ra - rb, ra - rb))
    rcd2 = float(np.dot(rc - rd, rc - rd))
    rpq2 = float(np.dot(rp - rq, rp - rq))
    pref = (
        gto_norm(a) * gto_norm(b) * gto_norm(c) * gto_norm(d)
        * (2.0 * (math.pi ** 2.5))
        / (p * q * math.sqrt(p + q))
        * math.exp(-a * b * rab2 / p - c * d * rcd2 / q)
    )
    return pref * boys_f0((p * q / (p + q)) * rpq2)


def solve_rhf_diatomic_sto3g(
    name: str,
    z_a: float,
    z_b: float,
    zeta_a: float,
    zeta_b: float,
    r_bohr: float,
    n_elec: int = 2,
    tol: float = 1e-11,
    max_iter: int = 100,
) -> Dict[str, object]:
    centers = [np.array([0.0, 0.0, 0.0]), np.array([0.0, 0.0, r_bohr])]
    charges = [z_a, z_b]
    alphas = [STO3G_ALPHA_UNIT * (zeta_a ** 2), STO3G_ALPHA_UNIT * (zeta_b ** 2)]
    coeffs = [STO3G_COEFF_UNIT, STO3G_COEFF_UNIT]

    n_bf = 2
    S = np.zeros((n_bf, n_bf))
    T = np.zeros((n_bf, n_bf))
    V = np.zeros((n_bf, n_bf))
    ERI = np.zeros((n_bf, n_bf, n_bf, n_bf))

    for i in range(n_bf):
        for j in range(n_bf):
            for p_i in range(3):
                for p_j in range(3):
                    cij = coeffs[i][p_i] * coeffs[j][p_j]
                    ai, aj = alphas[i][p_i], alphas[j][p_j]
                    S[i, j] += cij * primitive_overlap(ai, aj, centers[i], centers[j])
                    T[i, j] += cij * primitive_kinetic(ai, aj, centers[i], centers[j])
                    for k_atom in range(2):
                        V[i, j] += cij * primitive_nuclear(
                            ai, aj, centers[i], centers[j], centers[k_atom], charges[k_atom]
                        )

    for i in range(n_bf):
        for j in range(n_bf):
            for k in range(n_bf):
                for l in range(n_bf):
                    val = 0.0
                    for pi in range(3):
                        for pj in range(3):
                            for pk in range(3):
                                for pl in range(3):
                                    c4 = coeffs[i][pi] * coeffs[j][pj] * coeffs[k][pk] * coeffs[l][pl]
                                    val += c4 * primitive_eri(
                                        alphas[i][pi], alphas[j][pj], alphas[k][pk], alphas[l][pl],
                                        centers[i], centers[j], centers[k], centers[l],
                                    )
                    ERI[i, j, k, l] = val

    H_core = T + V
    eig_s, U_s = np.linalg.eigh(S)
    X = U_s @ np.diag(eig_s ** -0.5) @ U_s.T  # Symmetric orthogonalization S^(-1/2)

    P = np.zeros((n_bf, n_bf))
    e_nuc = (z_a * z_b) / r_bohr
    e_old = 0.0
    n_occ = n_elec // 2
    converged = False
    iters = 0
    eps = np.zeros(n_bf)

    for iters in range(1, max_iter + 1):
        G = np.zeros((n_bf, n_bf))
        for i in range(n_bf):
            for j in range(n_bf):
                for k in range(n_bf):
                    for l in range(n_bf):
                        G[i, j] += P[k, l] * (ERI[i, j, l, k] - 0.5 * ERI[i, k, l, j])
        F = H_core + G
        F_prime = X.T @ F @ X
        eps, C_prime = np.linalg.eigh(F_prime)
        C = X @ C_prime
        P_new = 2.0 * (C[:, :n_occ] @ C[:, :n_occ].T)
        e_elec = 0.5 * float(np.sum(P_new * (H_core + F)))
        e_tot = e_elec + e_nuc
        if abs(e_tot - e_old) < tol:
            P = P_new
            converged = True
            break
        P = P_new
        e_old = e_tot

    return {
        "molecule": name,
        "basis_set": "STO-3G (Hehre-Stewart-Pople 1969)",
        "bond_length_bohr": r_bohr,
        "scf_converged": converged,
        "scf_iterations": iters,
        "electronic_energy_ha": round(e_elec, 8),
        "nuclear_repulsion_ha": round(e_nuc, 8),
        "total_rhf_energy_ha": round(e_tot, 8),
        "orbital_energies_ha": [round(float(x), 6) for x in eps],
    }


def run_ab_initio_hf_benchmarks() -> Dict[str, object]:
    h2 = solve_rhf_diatomic_sto3g("H2", 1.0, 1.0, 1.24, 1.24, 1.4000)
    heh = solve_rhf_diatomic_sto3g("HeH+", 2.0, 1.0, 2.0925, 1.24, 1.4632)
    # Szabo & Ostlund Table 3.4: H2 STO-3G at R=1.4 Bohr is -1.1167143 Ha
    assert abs(h2["total_rhf_energy_ha"] - (-1.1167143)) < 1e-4
    # Szabo & Ostlund: HeH+ STO-3G at R=1.4632 Bohr is -2.860662 Ha
    assert abs(heh["total_rhf_energy_ha"] - (-2.860662)) < 1e-3
    return {"H2_STO3G": h2, "HeH_plus_STO3G": heh}
