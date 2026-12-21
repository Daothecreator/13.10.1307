#!/usr/bin/env python3
"""
1. Knowledge Graph / Description Logic (DL) Engine:
   Triples: (Subject, Predicate, Object) with Forward Chaining (materialization)
   and Backward Chaining (goal-directed resolution).
2. Deterministic IBOR / Floating-Rate Reference Ledger:
   Decimal-exact ACT/360 compounded reference rate + spread accrual calculation.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_EVEN, getcontext
from typing import Dict, List, Set, Tuple

getcontext().prec = 28

Triple = Tuple[str, str, str]


class KnowledgeGraphDL:
    def __init__(self) -> None:
        self.triples: Set[Triple] = set()
        # DL TBox subsumption & transitivity rules
        self.subclass_of: Set[Tuple[str, str]] = set()
        self.transitive_predicates: Set[str] = set()

    def add_triple(self, s: str, p: str, o: str) -> None:
        self.triples.add((s, p, o))

    def add_subclass(self, sub: str, sup: str) -> None:
        self.subclass_of.add((sub, sup))

    def add_transitive_predicate(self, pred: str) -> None:
        self.transitive_predicates.add(pred)

    def forward_chain(self) -> int:
        """Materialize all entailed triples until fixed point."""
        inferred = 0
        changed = True
        while changed:
            changed = False
            new_triples: Set[Triple] = set()
            # Subclass inheritance: (x, rdf:type, A) & (A <= B) => (x, rdf:type, B)
            for s, p, o in self.triples:
                if p == "rdf:type":
                    for sub, sup in self.subclass_of:
                        if o == sub and (s, "rdf:type", sup) not in self.triples:
                            new_triples.add((s, "rdf:type", sup))
            # Transitivity: (a, P, b) & (b, P, c) => (a, P, c)
            for pred in self.transitive_predicates:
                edges = [(s, o) for s, p, o in self.triples if p == pred]
                for a, b in edges:
                    for b2, c in edges:
                        if b == b2 and (a, pred, c) not in self.triples:
                            new_triples.add((a, pred, c))
            if new_triples:
                self.triples.update(new_triples)
                inferred += len(new_triples)
                changed = True
        return inferred

    def backward_chain(self, goal: Triple, visited: Set[Triple] | None = None) -> bool:
        """Goal-directed backward chaining over triples and TBox axioms."""
        if visited is None:
            visited = set()
        if goal in self.triples:
            return True
        if goal in visited:
            return False
        visited.add(goal)
        s, p, o = goal
        if p == "rdf:type":
            for sub, sup in self.subclass_of:
                if sup == o and self.backward_chain((s, "rdf:type", sub), visited):
                    return True
        if p in self.transitive_predicates:
            for s2, p2, mid in list(self.triples):
                if p2 == p and s2 == s and self.backward_chain((mid, p, o), visited):
                    return True
        return False


def compute_ibor_floating_leg(
    notional: str,
    daily_fixings_pct: List[Tuple[str, int]],
    spread_bps: int,
    day_count_basis: int = 360,
) -> Dict[str, str]:
    """
    Deterministic IBOR / Overnight Compounded Floating Rate calculation (ACT/360).
    daily_fixings_pct: list of (annual_rate_percent_str, weighting_days)
    """
    p_notional = Decimal(notional)
    basis = Decimal(day_count_basis)
    compound_factor = Decimal("1")
    total_days = 0
    for rate_pct_str, days in daily_fixings_pct:
        r = Decimal(rate_pct_str) / Decimal("100")
        d = Decimal(days)
        compound_factor *= Decimal("1") + (r * d / basis)
        total_days += days

    annualized_ref_rate = ((compound_factor - Decimal("1")) * basis / Decimal(total_days))
    spread = Decimal(spread_bps) / Decimal("10000")
    all_in_rate = annualized_ref_rate + spread
    interest_amount = (p_notional * all_in_rate * Decimal(total_days) / basis).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_EVEN
    )
    return {
        "notional": str(p_notional),
        "total_days": str(total_days),
        "day_count_basis": f"ACT/{day_count_basis}",
        "compounded_reference_rate_pct": str((annualized_ref_rate * Decimal("100")).quantize(Decimal("0.00001"))),
        "spread_bps": str(spread_bps),
        "all_in_floating_rate_pct": str((all_in_rate * Decimal("100")).quantize(Decimal("0.00001"))),
        "accrued_interest": str(interest_amount),
    }


def run_kg_and_ibor() -> Dict[str, object]:
    kg = KnowledgeGraphDL()
    kg.add_subclass("FrontierNode", "ExascaleComputeResource")
    kg.add_subclass("ExascaleComputeResource", "SovereignTarget")
    kg.add_transitive_predicate("dominates")
    kg.add_triple("Frontier_MI250X_Cluster", "rdf:type", "FrontierNode")
    kg.add_triple("Target_STRAP1", "dominates", "Subject_STRAP0")
    kg.add_triple("Target_STRAP2", "dominates", "Target_STRAP1")

    bw_before = kg.backward_chain(("Frontier_MI250X_Cluster", "rdf:type", "SovereignTarget"))
    inferred_count = kg.forward_chain()
    dom_entailed = ("Target_STRAP2", "dominates", "Subject_STRAP0") in kg.triples

    ibor = compute_ibor_floating_leg(
        notional="25000000.00",
        daily_fixings_pct=[("5.31", 30), ("5.33", 30), ("5.29", 30)],
        spread_bps=45,
        day_count_basis=360,
    )
    return {
        "knowledge_graph": {
            "backward_chaining_entailed": bw_before,
            "forward_chaining_inferred_triples": inferred_count,
            "transitive_dominance_proven": dom_entailed,
            "total_triples": len(kg.triples),
        },
        "ibor_floating_leg": ibor,
    }
