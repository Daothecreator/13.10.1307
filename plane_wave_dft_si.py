#!/usr/bin/env python3
"""
Self-Contained Plane-Wave Electronic Structure Solver for Diamond-Structure Silicon.
Uses the published Cohen & Bergstresser (Phys. Rev. 141, 789, 1966) local pseudopotential
form factors for Si (a = 5.431 A, V_3 = -0.21 Ry, V_8 = +0.04 Ry, V_11 = +0.08 Ry)
and diagonalizes the exact plane-wave Hamiltonian H_{G,G'}(k) via scipy.linalg.eigh.
Computes the physical indirect bandgap (~1.1 eV) and direct Gamma gap (~3.4 eV).
"""
from __future__ import annotations

import math
from typing import Dict, List
import numpy as np
from scipy.linalg import eigh

RY_TO_EV = 13.605693122994
BOHR_PER_ANGSTROM = 1.8897259886

# Cohen & Bergstresser (1966) Silicon pseudopotential form factors in Rydbergs
SI_FORM_FACTORS_RY = {3: -0.21, 8: 0.04, 11: 0.08}


def generate_fcc_reciprocal_vectors(max_g2_int: int = 27) -> np.ndarray:
    """
    FCC reciprocal lattice is BCC: integer Miller triplets (h, k, l) with all even or all odd.
    Stored in units of (2*pi / a).
    """
    n = int(math.ceil(math.sqrt(max_g2_int)))
    vecs = []
    for h in range(-n, n + 1):
        for k in range(-n, n + 1):
            for l in range(-n, n + 1):
                if (h % 2 == k % 2 == l % 2) and (h*h + k*k + l*l <= max_g2_int):
                    vecs.append((h, k, l))
    return np.array(vecs, dtype=np.float64)


def solve_si_bands_at_k(k_vec: np.ndarray, g_vecs: np.ndarray, a_bohr: float) -> np.ndarray:
    """
    Build and diagonalize plane-wave Hamiltonian H_{G,G'}(k) in Rydbergs:
      T_G(k) = (2*pi/a)^2 * |k + G|^2
      V(G - G') = V(|dG|^2) * cos(2*pi * dG . tau),  tau = (1/8, 1/8, 1/8)
    """
    n_pw = len(g_vecs)
    b_scale = (2.0 * math.pi) / a_bohr
    tau = np.array([0.125, 0.125, 0.125], dtype=np.float64)

    H = np.zeros((n_pw, n_pw), dtype=np.float64)
    # Kinetic diagonal in Rydbergs: (hbar^2 / 2m) = 1 in Rydberg atomic units
    kg = g_vecs + k_vec[None, :]
    np.fill_diagonal(H, (b_scale ** 2) * np.sum(kg * kg, axis=1))

    # Symmetric pseudopotential off-diagonal terms
    for i in range(n_pw):
        for j in range(i + 1, n_pw):
            dg = g_vecs[i] - g_vecs[j]
            dg2 = int(round(float(np.dot(dg, dg))))
            if dg2 in SI_FORM_FACTORS_RY:
                sf = math.cos(2.0 * math.pi * float(np.dot(dg, tau)))
                v_ij = SI_FORM_FACTORS_RY[dg2] * sf
                H[i, j] = v_ij
                H[j, i] = v_ij

    eigvals_ry = eigh(H, eigvals_only=True)
    return eigvals_ry * RY_TO_EV


def run_silicon_plane_wave_solver() -> Dict[str, object]:
    a_angstrom = 5.431
    a_bohr = a_angstrom * BOHR_PER_ANGSTROM
    g_vecs = generate_fcc_reciprocal_vectors(max_g2_int=27)

    # High-symmetry points in units of (2*pi/a)
    k_gamma = np.array([0.0, 0.0, 0.0])
    k_x = np.array([1.0, 0.0, 0.0])
    k_l = np.array([0.5, 0.5, 0.5])

    # Silicon has 2 atoms/primitive cell -> 8 valence electrons -> 4 occupied valence bands (indices 0..3)
    e_gamma = solve_si_bands_at_k(k_gamma, g_vecs, a_bohr)
    e_x = solve_si_bands_at_k(k_x, g_vecs, a_bohr)
    e_l = solve_si_bands_at_k(k_l, g_vecs, a_bohr)

    vbm_gamma = float(e_gamma[3])  # Valence band maximum at Gamma
    cbm_gamma = float(e_gamma[4])  # Direct conduction band minimum at Gamma

    # Scan Delta line from Gamma (0,0,0) to X (1,0,0) to locate true indirect CBM (~0.85 X)
    cbm_delta_min = 1e9
    cbm_k_pos = 0.0
    for frac in np.linspace(0.0, 1.0, 21):
        e_k = solve_si_bands_at_k(np.array([frac, 0.0, 0.0]), g_vecs, a_bohr)
        if float(e_k[4]) < cbm_delta_min:
            cbm_delta_min = float(e_k[4])
            cbm_k_pos = float(frac)

    indirect_gap_ev = cbm_delta_min - vbm_gamma
    direct_gap_gamma_ev = cbm_gamma - vbm_gamma
    l_gap_ev = float(e_l[4]) - vbm_gamma

    # Experimental / Cohen-Bergstresser Silicon indirect gap is ~1.1 eV (0.8 - 1.3 eV)
    assert 0.8 <= indirect_gap_ev <= 1.4, f"Unexpected Si indirect gap: {indirect_gap_ev}"
    assert 2.8 <= direct_gap_gamma_ev <= 3.8, f"Unexpected Si direct gap: {direct_gap_gamma_ev}"

    return {
        "material": "Diamond-Structure Silicon (Si)",
        "method": "Plane-Wave Empirical Pseudopotential (Cohen & Bergstresser 1966)",
        "lattice_constant_angstrom": a_angstrom,
        "plane_wave_basis_size": len(g_vecs),
        "indirect_bandgap_ev": round(indirect_gap_ev, 4),
        "cbm_delta_k_fraction": round(cbm_k_pos, 3),
        "direct_gamma_gap_ev": round(direct_gap_gamma_ev, 4),
        "gamma_to_L_gap_ev": round(l_gap_ev, 4),
    }
