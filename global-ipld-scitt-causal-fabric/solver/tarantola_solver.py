#!/usr/bin/env python3
"""Constrained Tarantola-Valette Multi-Modal Probabilistic Inverse & Discrepancy Solver.

Implements Section 1.2 ("Cross-Modal Regularization of Inverse Problems") & Section 5.3:
- Maximizes the joint Tarantola posterior across `K` physically orthogonal channels:
      m_hat = argmin_{m : C(m)=0} [ sum_{k=1}^K (F_k(m) - d_k)^T Sigma_k^-1 (F_k(m) - d_k)
                                    + (m - m_0)^T Gamma^-1 (m - m_0) ]
- Uses Augmented Lagrangian + damped Gauss-Newton normal equations:
      H_joint = sum_{k=1}^K J_k^T Sigma_k^-1 J_k + J_C^T W_C J_C + Gamma^-1
- Verifies trivial null-space intersection across orthogonal physical channels & conservation laws:
      intersect_{k=1}^K ker(J_k) intersect ker(J_C) == {0}  <=>  rank(H_obs) == dim(m)
- Computes exact posterior covariance `H_joint^-1`, channel-by-channel residuals, and joint
  Mahalanobis discrepancy `Delta = sqrt(sum_k (F_k(m_decl) - d_k)^T Sigma_k^-1 (F_k(m_decl) - d_k))`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Any, Callable

from solver.linear_algebra import (
    Matrix,
    Vector,
    diag_matrix,
    invert_matrix_and_solve,
    l2_norm_vec,
    mat_add,
    mat_mul,
    mat_vec_mul,
    numerical_matrix_rank,
    quadratic_form,
    transpose,
    vec_add,
    vec_sub,
    zeros_matrix,
)


@dataclass
class OrthogonalObservationChannel:
    """Single physical observation modality `d_k = F_k(m) + eps_k`."""

    modality_id: str
    stac_item_cid: str
    observed_vector: Vector
    sigma_diag: Vector
    witness_quorum_verified: bool = True
    # Linear forward matrix G_k (n_k x p) or nonlinear callable (F_k, J_k)
    linear_operator: Matrix | None = None
    forward_fn: Callable[[Vector], Vector] | None = None
    jacobian_fn: Callable[[Vector], Matrix] | None = None

    def evaluate_forward(self, m: Vector) -> Vector:
        if self.forward_fn is not None:
            return self.forward_fn(m)
        if self.linear_operator is not None:
            return mat_vec_mul(self.linear_operator, m)
        raise ValueError(f"Channel '{self.modality_id}' requires linear_operator or forward_fn")

    def evaluate_jacobian(self, m: Vector) -> Matrix:
        if self.jacobian_fn is not None:
            return self.jacobian_fn(m)
        if self.linear_operator is not None:
            return self.linear_operator
        # Central finite-difference Jacobian fallback
        eps = 1e-6
        f0 = self.evaluate_forward(m)
        n_obs = len(f0)
        p = len(m)
        jac = zeros_matrix(n_obs, p)
        for j in range(p):
            m_plus = list(m)
            m_minus = list(m)
            m_plus[j] += eps
            m_minus[j] -= eps
            fp = self.evaluate_forward(m_plus)
            fm = self.evaluate_forward(m_minus)
            for i in range(n_obs):
                jac[i][j] = (fp[i] - fm[i]) / (2.0 * eps)
        return jac

    def precision_matrix(self) -> Matrix:
        if len(self.sigma_diag) != len(self.observed_vector):
            raise ValueError(f"Channel '{self.modality_id}' sigma_diag length mismatch")
        for s in self.sigma_diag:
            if not math.isfinite(s) or s <= 0.0:
                raise ValueError(f"Channel '{self.modality_id}' uncertainty sigma must be > 0, got {s}")
        return diag_matrix([1.0 / (s * s) for s in self.sigma_diag])


@dataclass
class PhysicalConservationConstraint:
    """Exact physical conservation law `C(m) = A_c * m - b_c = 0` or nonlinear `C(m) = 0`."""

    constraint_id: str
    stiffness_weight: float = 1e4
    linear_matrix: Matrix | None = None
    rhs_target: Vector | None = None
    constraint_fn: Callable[[Vector], Vector] | None = None
    jacobian_fn: Callable[[Vector], Matrix] | None = None

    def evaluate_residual(self, m: Vector) -> Vector:
        if self.constraint_fn is not None:
            return self.constraint_fn(m)
        if self.linear_matrix is not None:
            am = mat_vec_mul(self.linear_matrix, m)
            target = self.rhs_target or [0.0 for _ in range(len(am))]
            return vec_sub(am, target)
        raise ValueError(f"Constraint '{self.constraint_id}' requires linear_matrix or constraint_fn")

    def evaluate_jacobian(self, m: Vector) -> Matrix:
        if self.jacobian_fn is not None:
            return self.jacobian_fn(m)
        if self.linear_matrix is not None:
            return self.linear_matrix
        eps = 1e-6
        c0 = self.evaluate_residual(m)
        n_c = len(c0)
        p = len(m)
        jac = zeros_matrix(n_c, p)
        for j in range(p):
            mp = list(m)
            mm = list(m)
            mp[j] += eps
            mm[j] -= eps
            cp = self.evaluate_residual(mp)
            cm = self.evaluate_residual(mm)
            for i in range(n_c):
                jac[i][j] = (cp[i] - cm[i]) / (2.0 * eps)
        return jac


@dataclass(frozen=True)
class CrossModalInverseSolution:
    """Complete deterministic output of the Tarantola-Valette cross-modal solver."""

    state_parameter_names: list[str]
    declared_state: Vector
    reconstructed_state: Vector
    posterior_std_errors: Vector
    posterior_covariance: Matrix
    mahalanobis_discrepancy_delta: float
    posterior_data_misfit_chi2: float
    conservation_residual_l2: float
    corroborated_modality_count: int
    corroborated_modalities: list[str]
    state_dimension_p: int
    observability_rank: int
    null_space_closed: bool
    iterations_used: int
    converged: bool
    per_channel_residuals: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class TarantolaCrossModalSolver:
    """Joint multi-modal Bayesian/Tarantola inverse solver with Augmented-Lagrangian conservation constraints."""

    def __init__(
        self,
        max_outer_auglag_steps: int = 6,
        max_gauss_newton_iters: int = 15,
        step_tol: float = 1e-8,
        constraint_tol: float = 1e-6,
    ):
        self.max_outer_auglag_steps = max_outer_auglag_steps
        self.max_gauss_newton_iters = max_gauss_newton_iters
        self.step_tol = step_tol
        self.constraint_tol = constraint_tol

    def solve(
        self,
        parameter_names: list[str],
        declared_state: Vector,
        prior_sigma_diag: Vector,
        channels: list[OrthogonalObservationChannel],
        constraints: list[PhysicalConservationConstraint] | None = None,
    ) -> CrossModalInverseSolution:
        p = len(declared_state)
        if p == 0 or len(parameter_names) != p or len(prior_sigma_diag) != p:
            raise ValueError("State dimension mismatch across parameter_names, declared_state, prior_sigma_diag")

        verified_channels = [ch for ch in channels if ch.witness_quorum_verified]
        active_constraints = list(constraints or [])
        gamma_inv = diag_matrix([1.0 / (float(s) * float(s)) for s in prior_sigma_diag])

        # 1. Evaluate Mahalanobis Discrepancy Delta of the declared state against verified physical streams
        decl_chi2 = 0.0
        per_channel_report: list[dict[str, Any]] = []
        for ch in verified_channels:
            pred_decl = ch.evaluate_forward(declared_state)
            res_decl = vec_sub(ch.observed_vector, pred_decl)
            prec = ch.precision_matrix()
            ch_chi2 = quadratic_form(res_decl, prec)
            decl_chi2 += ch_chi2
            per_channel_report.append(
                {
                    "modality_id": ch.modality_id,
                    "stac_item_cid": ch.stac_item_cid,
                    "declared_projection": [round(v, 5) for v in pred_decl],
                    "physical_observed": [round(v, 5) for v in ch.observed_vector],
                    "sigma_uncertainty": [round(v, 5) for v in ch.sigma_diag],
                    "channel_mahalanobis_z": round(math.sqrt(max(0.0, ch_chi2)), 5),
                }
            )
        mahalanobis_delta = math.sqrt(max(0.0, decl_chi2))

        # 2. Initialize Augmented-Lagrangian multipliers lambda_c for exact C(m) = 0 enforcement
        lambdas: list[Vector] = []
        penalties: list[float] = []
        for c_obj in active_constraints:
            c0 = c_obj.evaluate_residual(declared_state)
            lambdas.append([0.0 for _ in range(len(c0))])
            penalties.append(float(c_obj.stiffness_weight))

        m_curr = [float(x) for x in declared_state]
        total_iters = 0
        converged = False

        def _auglag_merit(m_vec: Vector) -> float:
            cost = 0.5 * quadratic_form(vec_sub(m_vec, declared_state), gamma_inv)
            for ch in verified_channels:
                diff = vec_sub(ch.evaluate_forward(m_vec), ch.observed_vector)
                cost += 0.5 * quadratic_form(diff, ch.precision_matrix())
            for idx_c, c_obj in enumerate(active_constraints):
                cv = c_obj.evaluate_residual(m_vec)
                lam = lambdas[idx_c]
                rho = penalties[idx_c]
                for i in range(len(cv)):
                    cost += lam[i] * cv[i] + 0.5 * rho * (cv[i] ** 2)
            return cost

        for _outer in range(max(1, self.max_outer_auglag_steps if active_constraints else 1)):
            for _gn in range(self.max_gauss_newton_iters):
                total_iters += 1
                h_joint = [row[:] for row in gamma_inv]
                grad = mat_vec_mul(gamma_inv, vec_sub(m_curr, declared_state))

                for ch in verified_channels:
                    fk = ch.evaluate_forward(m_curr)
                    jk = ch.evaluate_jacobian(m_curr)
                    jkt = transpose(jk)
                    prec = ch.precision_matrix()
                    jkt_prec = mat_mul(jkt, prec)
                    h_joint = mat_add(h_joint, mat_mul(jkt_prec, jk))
                    grad = vec_add(grad, mat_vec_mul(jkt_prec, vec_sub(fk, ch.observed_vector)))

                for idx_c, c_obj in enumerate(active_constraints):
                    cv = c_obj.evaluate_residual(m_curr)
                    jc = c_obj.evaluate_jacobian(m_curr)
                    jct = transpose(jc)
                    rho = penalties[idx_c]
                    lam = lambdas[idx_c]
                    wc = diag_matrix([rho for _ in range(len(cv))])
                    jct_wc = mat_mul(jct, wc)
                    h_joint = mat_add(h_joint, mat_mul(jct_wc, jc))
                    eff_force = [lam[i] + rho * cv[i] for i in range(len(cv))]
                    grad = vec_add(grad, mat_vec_mul(jct, eff_force))

                neg_grad = [-g for g in grad]
                _, delta_m = invert_matrix_and_solve(h_joint, neg_grad)

                if l2_norm_vec(delta_m) <= self.step_tol:
                    converged = True
                    break

                # Backtracking line search on Augmented-Lagrangian merit
                base_merit = _auglag_merit(m_curr)
                step_alpha = 1.0
                accepted = False
                while step_alpha >= 1e-4:
                    cand = vec_add(m_curr, delta_m, scale_b=step_alpha)
                    if _auglag_merit(cand) <= base_merit + 1e-10:
                        m_curr = cand
                        accepted = True
                        break
                    step_alpha *= 0.5
                if not accepted:
                    m_curr = vec_add(m_curr, delta_m, scale_b=0.1)

                if l2_norm_vec(delta_m) * step_alpha <= self.step_tol:
                    converged = True
                    break

            # Update Lagrange multipliers for exact physical conservation C(m) = 0
            if not active_constraints:
                break
            max_c_err = 0.0
            for idx_c, c_obj in enumerate(active_constraints):
                cv = c_obj.evaluate_residual(m_curr)
                c_norm = l2_norm_vec(cv)
                if c_norm > max_c_err:
                    max_c_err = c_norm
                rho = penalties[idx_c]
                for i in range(len(cv)):
                    lambdas[idx_c][i] += rho * cv[i]
                if c_norm > self.constraint_tol * 10.0:
                    penalties[idx_c] = min(1e10, rho * 5.0)
            if max_c_err <= self.constraint_tol:
                converged = True
                break

        # 3. Compute final observability normal operator H_obs, scale-invariant stacked Jacobian rank, and posterior covariance H_joint^-1
        h_obs = zeros_matrix(p, p)
        stacked_normalized_jacobian: Matrix = []
        post_chi2 = 0.0
        for idx_ch, ch in enumerate(verified_channels):
            fk = ch.evaluate_forward(m_curr)
            jk = ch.evaluate_jacobian(m_curr)
            for row in jk:
                rn = l2_norm_vec(row)
                if rn > 1e-15:
                    stacked_normalized_jacobian.append([v / rn for v in row])
            prec = ch.precision_matrix()
            h_obs = mat_add(h_obs, mat_mul(mat_mul(transpose(jk), prec), jk))
            diff_post = vec_sub(ch.observed_vector, fk)
            post_chi2 += quadratic_form(diff_post, prec)
            per_channel_report[idx_ch]["reconstructed_projection"] = [round(v, 5) for v in fk]

        cons_sq = 0.0
        for idx_c, c_obj in enumerate(active_constraints):
            cv = c_obj.evaluate_residual(m_curr)
            cons_sq += sum(x * x for x in cv)
            jc = c_obj.evaluate_jacobian(m_curr)
            for row in jc:
                rn = l2_norm_vec(row)
                if rn > 1e-15:
                    stacked_normalized_jacobian.append([v / rn for v in row])
            wc = diag_matrix([penalties[idx_c] for _ in range(len(cv))])
            h_obs = mat_add(h_obs, mat_mul(mat_mul(transpose(jc), wc), jc))

        obs_rank = numerical_matrix_rank(stacked_normalized_jacobian)
        h_final = mat_add(h_obs, gamma_inv)
        post_cov, _ = invert_matrix_and_solve(h_final)
        post_stds = [math.sqrt(max(0.0, post_cov[i][i])) for i in range(p)]

        return CrossModalInverseSolution(
            state_parameter_names=list(parameter_names),
            declared_state=[round(x, 6) for x in declared_state],
            reconstructed_state=[round(x, 6) for x in m_curr],
            posterior_std_errors=[round(x, 6) for x in post_stds],
            posterior_covariance=[[round(post_cov[r][c], 8) for c in range(p)] for r in range(p)],
            mahalanobis_discrepancy_delta=round(mahalanobis_delta, 6),
            posterior_data_misfit_chi2=round(post_chi2, 6),
            conservation_residual_l2=round(math.sqrt(cons_sq), 8),
            corroborated_modality_count=len({ch.modality_id for ch in verified_channels}),
            corroborated_modalities=sorted({ch.modality_id for ch in verified_channels}),
            state_dimension_p=p,
            observability_rank=obs_rank,
            null_space_closed=(obs_rank >= p),
            iterations_used=total_iters,
            converged=converged,
            per_channel_residuals=per_channel_report,
        )
