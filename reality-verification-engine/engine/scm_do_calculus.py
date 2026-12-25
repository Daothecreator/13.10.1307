#!/usr/bin/env python3
"""Judea Pearl Structural Causal Model (SCM) & `do`-Calculus Counterfactual Engine.

Formalizes the evidentiary DAG M = <U, V, F, P(U)> over observed query projections:
- Exogenous / Observed Confounders Z:
  - Z_env: Atmospheric/cloud/meteorological observability state (from Open-Meteo / STAC cloud cover)
  - Z_cov: Sensor & registry visibility coverage ratio (from `BaseRealConnector` status matrix)
- Treatment / Hypothesized Mechanism X:
  - Subject operational intervention or institutional interlock in cylinder C
- Mediators M_phys (Remote Sensing / Seismic / RF / Subsea Optics) & M_reg (Corporate / SEC / Procurement / Network)
- Outcome Y: Corroborated multi-projection intersection event E

Computes via exact back-door adjustment over stratified confounder states z in {0, 1}^2:
- P(Y = 1 | do(X = 1)) = sum_z P(Y = 1 | X = 1, Z = z) P(Z = z)
- P(Y = 1 | do(X = 0)) = sum_z P(Y = 1 | X = 0, Z = z) P(Z = z)
- Average Causal Effect: ACE = P(Y = 1 | do(X = 1)) - P(Y = 1 | do(X = 0))
- Tian-Pearl sharp bounds on Probability of Necessity (PN), Sufficiency (PS), and Necessity & Sufficiency (PNS).
"""

from __future__ import annotations

import math
from typing import Any


def _logistic(x: float) -> float:
    if x >= 35.0:
        return 1.0
    if x <= -35.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-x))


class ScmDoCalculusEngine:
    """Deterministic Pearl SCM back-door adjustment & counterfactual bounds evaluator."""

    @staticmethod
    def evaluate_causal_model(
        captures_summary: dict[str, Any],
        normalized_records: list[dict[str, Any]],
        graph_summary: dict[str, Any],
        gap_analysis: dict[str, Any],
        corpus_matches: dict[str, Any],
    ) -> dict[str, Any]:
        # Extract real evidentiary counts per projection family
        phys_count = sum(
            1
            for r in normalized_records
            if str(r.get("source_layer", "")).startswith(("REMOTE_SENSING", "SEISMIC", "TRANSPONDERS", "SUBSEA"))
        )
        reg_count = sum(
            1
            for r in normalized_records
            if str(r.get("source_layer", "")).startswith("REGISTRY_")
        )
        corpus_hits = len(corpus_matches.get("matched_entity_network_nodes", [])) + len(
            corpus_matches.get("matched_causal_graph_nodes", [])
        )
        dead_ends = len(corpus_matches.get("verified_dead_end_flags", []))
        multihop_count = int(graph_summary.get("multihop_path_count", 0))
        contradictions = int(gap_analysis.get("contradiction_count", 0))

        # Confounder Z_env: Clear-sky / unobstructed physical observability prior P(Z_env = 1)
        cloud_vals = [
            float(r["eo_cloud_cover_pct"])
            for r in normalized_records
            if r.get("eo_cloud_cover_pct") is not None
        ] + [
            float(r["cloud_cover_pct"])
            for r in normalized_records
            if r.get("cloud_cover_pct") is not None
        ]
        mean_cloud_pct = (sum(cloud_vals) / len(cloud_vals)) if cloud_vals else 35.0
        p_z_env_clear = max(0.05, min(0.95, 1.0 - (mean_cloud_pct / 100.0)))

        # Confounder Z_cov: Live connector coverage ratio P(Z_cov = 1)
        p_z_cov = max(0.05, min(0.98, float(captures_summary.get("effective_live_coverage_ratio", 0.5))))

        # Structural Equations parameterized strictly by observed evidentiary density (zero randomness)
        phys_signal = min(2.5, math.log1p(phys_count) * 0.65)
        reg_signal = min(2.5, math.log1p(reg_count + corpus_hits) * 0.60)
        interlock_signal = min(2.0, math.log1p(multihop_count) * 0.50)
        dead_end_penalty = 2.2 * dead_ends
        contradiction_boost = min(1.5, 0.45 * contradictions)

        def p_y_given_x_z(x_val: int, z_env: int, z_cov: int) -> float:
            # Baseline background noise rate when X = 0 (ambient activity in cylinder)
            ambient_logit = -2.4 + 0.45 * z_env + 0.35 * z_cov
            if x_val == 0:
                return _logistic(ambient_logit)
            # Active causal mechanism X = 1 mediated through M_phys and M_reg, penalized if verified dead-end
            treatment_effect = (
                (0.55 + 0.45 * z_env) * phys_signal
                + (0.50 + 0.50 * z_cov) * reg_signal
                + interlock_signal
                + contradiction_boost
                - dead_end_penalty
            )
            return _logistic(ambient_logit + treatment_effect)

        # Exact Back-Door Adjustment over joint distribution P(Z_env, Z_cov)
        strata = [
            (0, 0, (1.0 - p_z_env_clear) * (1.0 - p_z_cov)),
            (0, 1, (1.0 - p_z_env_clear) * p_z_cov),
            (1, 0, p_z_env_clear * (1.0 - p_z_cov)),
            (1, 1, p_z_env_clear * p_z_cov),
        ]

        p_y_do_x1 = sum(p_y_given_x_z(1, ze, zc) * pz for ze, zc, pz in strata)
        p_y_do_x0 = sum(p_y_given_x_z(0, ze, zc) * pz for ze, zc, pz in strata)
        ace = p_y_do_x1 - p_y_do_x0

        # Tian-Pearl sharp bounds on Probability of Necessity & Sufficiency (PNS):
        # max(0, P(Y=1|do(X=1)) - P(Y=1|do(X=0))) <= PNS <= min(P(Y=1|do(X=1)), 1 - P(Y=1|do(X=0)))
        pns_lower = max(0.0, p_y_do_x1 - p_y_do_x0)
        pns_upper = min(p_y_do_x1, 1.0 - p_y_do_x0)

        # Probability of Necessity lower bound under monotonicity: (P(Y=1|do(X=1)) - P(Y=1|do(X=0))) / P(Y=1|do(X=1))
        pn_monotonic = max(0.0, ace / max(p_y_do_x1, 1e-9)) if ace > 0.0 else 0.0
        ps_monotonic = max(0.0, ace / max(1.0 - p_y_do_x0, 1e-9)) if ace > 0.0 else 0.0

        if dead_ends > 0 and ace <= 0.05:
            verdict = "REFUTED_OR_VERIFIED_DEAD_END"
        elif phys_count > 0 and reg_count > 0 and ace >= 0.25:
            verdict = "CORROBORATED_MULTI_PROJECTION_INTERSECTION"
        elif (phys_count > 0 or reg_count > 0) and ace >= 0.12:
            verdict = "PARTIAL_SINGLE_PROJECTION_SUPPORT"
        else:
            verdict = "INSUFFICIENT_INDEPENDENT_CORROBORATION"

        return {
            "dag_specification": {
                "confounders_Z": ["Z_env_atmospheric_clear_sky", "Z_cov_live_sensor_visibility"],
                "treatment_X": "Subject_Operational_Or_Institutional_Mechanism_In_Cylinder",
                "mediators_M": ["M_phys_remote_sensing_seismic_rf", "M_reg_corporate_sec_procurement_network"],
                "outcome_Y": "Verified_Multi_Layer_Event_Intersection_E",
                "identification_criterion": "Pearl Back-Door Adjustment Formula over Z = (Z_env, Z_cov)",
            },
            "observed_evidence_inputs": {
                "physical_projection_records": phys_count,
                "registry_projection_records": reg_count,
                "corpus_13101307_matches": corpus_hits,
                "multihop_interlock_paths": multihop_count,
                "verified_dead_end_flags": dead_ends,
                "mean_cloud_cover_pct": round(mean_cloud_pct, 2),
                "prior_clear_sky_p_z_env": round(p_z_env_clear, 4),
                "prior_coverage_p_z_cov": round(p_z_cov, 4),
            },
            "interventional_distributions": {
                "p_y1_do_x1": round(p_y_do_x1, 6),
                "p_y1_do_x0": round(p_y_do_x0, 6),
                "average_causal_effect_ace": round(ace, 6),
                "risk_ratio_do": round(p_y_do_x1 / max(p_y_do_x0, 1e-9), 4),
            },
            "counterfactual_bounds": {
                "pns_sharp_lower": round(pns_lower, 6),
                "pns_sharp_upper": round(pns_upper, 6),
                "probability_of_necessity_monotonic": round(pn_monotonic, 6),
                "probability_of_sufficiency_monotonic": round(ps_monotonic, 6),
            },
            "causal_verdict": verdict,
        }
