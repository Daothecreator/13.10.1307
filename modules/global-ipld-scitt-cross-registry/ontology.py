from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

import numpy as np
import sympy as sp

from .cas import MerkleNode
from .storage import LocalCASStore


_TERM_RE = re.compile(r"^\s*(not\s+)?([a-zA-Z_][a-zA-Z0-9_]*)\((.*)\)\s*$")


@dataclass(frozen=True)
class Atom:
    predicate: str
    args: Tuple[str, ...]
    negated: bool = False

    def key(self) -> Tuple[str, Tuple[str, ...]]:
        return (self.predicate, self.args)

    def format(self) -> str:
        prefix = "not " if self.negated else ""
        return f"{prefix}{self.predicate}({', '.join(self.args)})"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "predicate": self.predicate,
            "args": list(self.args),
            "negated": self.negated,
        }


def parse_atom(expr: str) -> Atom:
    m = _TERM_RE.match(expr)
    if not m:
        raise ValueError(f"Malformed predicate expression: {expr!r}")
    neg = bool(m.group(1))
    pred = m.group(2)
    raw_args = m.group(3).strip()
    args: List[str] = []
    if raw_args:
        cur = []
        in_quote = False
        quote_char = ""
        for ch in raw_args:
            if ch in ("'", '"') and not in_quote:
                in_quote = True
                quote_char = ch
            elif ch == quote_char and in_quote:
                in_quote = False
            elif ch == "," and not in_quote:
                args.append("".join(cur).strip().strip("'\""))
                cur = []
                continue
            cur.append(ch)
        args.append("".join(cur).strip().strip("'\""))
    return Atom(predicate=pred, args=tuple(args), negated=neg)


def _is_var(token: str) -> bool:
    return token.startswith("?") and len(token) > 1


def _unify_atom(
    pattern: Atom, fact: Atom, subst: Dict[str, str]
) -> Optional[Dict[str, str]]:
    if pattern.predicate != fact.predicate or len(pattern.args) != len(fact.args):
        return None
    env = dict(subst)
    for p_arg, f_arg in zip(pattern.args, fact.args):
        if _is_var(p_arg):
            bound = env.get(p_arg)
            if bound is not None and bound != f_arg:
                return None
            env[p_arg] = f_arg
        else:
            if p_arg != f_arg:
                return None
    return env


def _substitute(atom: Atom, subst: Dict[str, str]) -> Atom:
    new_args = tuple(subst.get(a, a) for a in atom.args)
    return Atom(predicate=atom.predicate, args=new_args, negated=atom.negated)


@dataclass(frozen=True)
class HornRule:
    name: str
    head: Atom
    body: Tuple[Atom, ...]

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "HornRule":
        head = parse_atom(str(data["head"]))
        if head.negated:
            raise ValueError(f"HornRule head cannot be negated: {data['head']!r}")
        body = tuple(parse_atom(str(b)) for b in data.get("body", []))
        return cls(name=str(data["name"]), head=head, body=body)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "head": self.head.format(),
            "body": [b.format() for b in self.body],
        }


@dataclass(frozen=True)
class SymbolicInvariantSpec:
    name: str
    variables: Tuple[str, ...]
    invariant_expr: str
    transform_map: Dict[str, str]
    assumptions: Tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SymbolicInvariantSpec":
        return cls(
            name=str(data["name"]),
            variables=tuple(str(v) for v in data["variables"]),
            invariant_expr=str(data["invariant_expr"]),
            transform_map={str(k): str(v) for k, v in data["transform_map"].items()},
            assumptions=tuple(str(a) for a in data.get("assumptions", [])),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "variables": list(self.variables),
            "invariant_expr": self.invariant_expr,
            "transform_map": dict(self.transform_map),
            "assumptions": list(self.assumptions),
        }


@dataclass
class VerificationReport:
    valid: bool
    universe_name: str
    derived_facts: List[str]
    derivation_trace: List[Dict[str, Any]]
    contraction_checks: List[Dict[str, Any]]
    symbolic_proofs: List[Dict[str, Any]]
    violations: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "universe_name": self.universe_name,
            "derived_facts": self.derived_facts,
            "derivation_trace": self.derivation_trace,
            "contraction_checks": self.contraction_checks,
            "symbolic_proofs": self.symbolic_proofs,
            "violations": self.violations,
        }


_SAFE_SYMPY_FUNCS: Dict[str, Any] = {
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "exp": sp.exp,
    "log": sp.log,
    "sqrt": sp.sqrt,
    "Abs": sp.Abs,
    "pi": sp.pi,
    "E": sp.E,
    "Rational": sp.Rational,
}


def verify_symbolic_invariant(spec: SymbolicInvariantSpec) -> Dict[str, Any]:
    """Prove algebraically via SymPy that I(T(x)) - I(x) == 0 under declared assumptions."""
    sym_map: Dict[str, sp.Symbol] = {
        v: sp.Symbol(v, real=True) for v in spec.variables
    }
    local_ns: Dict[str, Any] = dict(_SAFE_SYMPY_FUNCS)
    local_ns.update(sym_map)

    def _parse(expr_str: str) -> sp.Expr:
        parsed = sp.sympify(expr_str, locals=local_ns, evaluate=True)
        for s in parsed.free_symbols:
            if s.name not in local_ns:
                local_ns[s.name] = sp.Symbol(s.name, real=True)
        return sp.sympify(expr_str, locals=local_ns, evaluate=True)

    inv_expr = _parse(spec.invariant_expr)
    subst_dict = {sym_map[k]: _parse(v) for k, v in spec.transform_map.items() if k in sym_map}
    transformed_expr = inv_expr.subs(subst_dict, simultaneous=True)
    delta = sp.simplify(transformed_expr - inv_expr)

    if spec.assumptions and delta != 0:
        assumption_polys = [_parse(a) for a in spec.assumptions]
        try:
            _, rem = sp.reduced(delta, assumption_polys)
            delta = sp.simplify(rem)
        except Exception:
            for a_poly in assumption_polys:
                delta = sp.simplify(delta.subs(a_poly, 0))

    if delta != 0:
        delta = sp.trigsimp(sp.expand(delta))

    proved = bool(delta == 0)
    return {
        "name": spec.name,
        "proved": proved,
        "invariant_expr": str(inv_expr),
        "transformed_expr": str(sp.simplify(transformed_expr)),
        "residual": str(delta),
    }


def verify_ifs_contraction(gen_rule: Dict[str, Any]) -> Dict[str, Any]:
    """Verify Banach fixed-point contraction invariant ||A_k||_2 < 1 & sum(p_k) == 1."""
    ops = gen_rule.get("operators", [])
    if not ops:
        return {
            "generator": gen_rule.get("name", "ifs"),
            "valid": False,
            "reason": "IFS generator has zero affine operators",
            "max_spectral_norm": None,
        }
    probs: List[float] = []
    norms: List[float] = []
    offsets: List[float] = []
    details: List[Dict[str, Any]] = []
    for idx, op in enumerate(ops):
        mat = np.asarray(op["matrix"], dtype=np.float64)
        if mat.ndim != 2 or mat.shape[0] != mat.shape[1]:
            return {
                "generator": gen_rule.get("name", "ifs"),
                "valid": False,
                "reason": f"Operator {idx} matrix must be square, got {mat.shape}",
                "max_spectral_norm": None,
            }
        singular_vals = np.linalg.svd(mat, compute_uv=False)
        op_norm = float(singular_vals[0])
        off_norm = float(np.linalg.norm(np.asarray(op.get("offset", [0.0] * mat.shape[0]), dtype=np.float64)))
        p = float(op.get("p", 1.0 / len(ops)))
        probs.append(p)
        norms.append(op_norm)
        offsets.append(off_norm)
        details.append({"op_index": idx, "spectral_norm": op_norm, "p": p, "contractive": op_norm < 1.0})

    max_norm = max(norms)
    prob_sum = sum(probs)
    valid = all(n < 1.0 for n in norms) and all(p > 0.0 for p in probs) and abs(prob_sum - 1.0) <= 1e-4
    reasons = []
    if not all(n < 1.0 for n in norms):
        reasons.append(f"Non-contractive operator detected (max ||A||_2 = {max_norm:.6f} >= 1.0)")
    if not all(p > 0.0 for p in probs):
        reasons.append("All operator probabilities p must be > 0")
    if abs(prob_sum - 1.0) > 1e-4:
        reasons.append(f"Operator probabilities sum to {prob_sum:.6f}, expected 1.0")
    banach_radius = (max(offsets) / (1.0 - max_norm)) if max_norm < 1.0 else None
    return {
        "generator": gen_rule.get("name", "ifs"),
        "valid": valid,
        "max_spectral_norm": max_norm,
        "banach_radius_bound": banach_radius,
        "probability_sum": prob_sum,
        "operators": details,
        "reason": "; ".join(reasons) if reasons else "Banach contraction & probability measure verified",
    }


def verify_semantic_recursion(gen_rule: Dict[str, Any]) -> Dict[str, Any]:
    """Verify self-similar knowledge generator invariants (contraction factor & seed unit norm)."""
    dim = int(gen_rule.get("dim", 8))
    alpha = float(gen_rule.get("contraction_alpha", 0.618))
    branch_factor = int(gen_rule.get("branch_factor", 3))
    seed = np.asarray(gen_rule.get("seed_vector", [1.0] + [0.0] * (dim - 1)), dtype=np.float64)
    if seed.shape != (dim,):
        return {
            "generator": gen_rule.get("name", "semantic_recursion"),
            "valid": False,
            "reason": f"seed_vector shape {seed.shape} does not match dim {dim}",
        }
    norm = float(np.linalg.norm(seed))
    valid = (dim >= 2) and (0.0 < alpha < 1.0) and (branch_factor >= 1) and (abs(norm - 1.0) <= 1e-5)
    reasons = []
    if not (0.0 < alpha < 1.0):
        reasons.append(f"contraction_alpha={alpha} must lie strictly in (0, 1)")
    if abs(norm - 1.0) > 1e-5:
        reasons.append(f"seed_vector must lie on unit hypersphere (||v||_2 = {norm:.6f} != 1.0)")
    if branch_factor < 1 or dim < 2:
        reasons.append("dim >= 2 and branch_factor >= 1 required")
    return {
        "generator": gen_rule.get("name", "semantic_recursion"),
        "valid": valid,
        "dim": dim,
        "contraction_alpha": alpha,
        "seed_norm": norm,
        "cauchy_series_bound": (alpha / (1.0 - alpha)) if 0.0 < alpha < 1.0 else None,
        "reason": "; ".join(reasons) if reasons else "Unit-hypersphere & contractive scaling verified",
    }


class InferenceEngine:
    """Formal 4-Pillar Consistency, Unification, and Autonomous Derivation Engine."""

    def __init__(self, max_derivation_steps: int = 500) -> None:
        self.max_derivation_steps = max_derivation_steps

    def _match_body(
        self,
        body: Tuple[Atom, ...],
        idx: int,
        subst: Dict[str, str],
        positive_facts: Dict[Tuple[str, Tuple[str, ...]], Atom],
    ) -> Iterable[Dict[str, str]]:
        if idx >= len(body):
            yield subst
            return
        goal = body[idx]
        if goal.negated:
            resolved = _substitute(goal, subst)
            if any(_is_var(a) for a in resolved.args):
                return
            if resolved.key() not in positive_facts:
                yield from self._match_body(body, idx + 1, subst, positive_facts)
        else:
            for fact in positive_facts.values():
                next_subst = _unify_atom(goal, fact, subst)
                if next_subst is not None:
                    yield from self._match_body(body, idx + 1, next_subst, positive_facts)

    def verify_universe(self, universe: Dict[str, Any]) -> VerificationReport:
        name = str(universe.get("name", "unnamed-universe"))
        raw_axioms: List[str] = [str(a) for a in universe.get("axioms", [])]
        raw_rules: List[Dict[str, Any]] = list(universe.get("inference_rules", []))
        raw_invariants: Dict[str, Any] = dict(universe.get("invariants", {}))
        raw_generators: List[Dict[str, Any]] = list(universe.get("generative_principles", []))

        violations: List[str] = []
        positive_facts: Dict[Tuple[str, Tuple[str, ...]], Atom] = {}
        explicit_negations: Set[Tuple[str, Tuple[str, ...]]] = set()
        derivation_trace: List[Dict[str, Any]] = []

        # 1. Parse Axioms
        for ax_str in raw_axioms:
            try:
                atom = parse_atom(ax_str)
            except ValueError as exc:
                violations.append(str(exc))
                continue
            if atom.negated:
                explicit_negations.add(atom.key())
            else:
                positive_facts[atom.key()] = atom

        # 2. Parse Horn Rules (order positive literals before negated ones for safe stratification)
        horn_rules: List[HornRule] = []
        for r_dict in raw_rules:
            try:
                rule = HornRule.from_dict(r_dict)
                ordered_body = tuple(sorted(rule.body, key=lambda b: b.negated))
                horn_rules.append(HornRule(name=rule.name, head=rule.head, body=ordered_body))
            except Exception as exc:
                violations.append(f"Rule parse error in {r_dict!r}: {exc}")

        # 3. Fixed-point Horn forward chaining
        steps = 0
        changed = True
        while changed and steps < self.max_derivation_steps:
            changed = False
            for rule in horn_rules:
                matches = list(self._match_body(rule.body, 0, {}, dict(positive_facts)))
                for subst in matches:
                    derived = _substitute(rule.head, subst)
                    if any(_is_var(a) for a in derived.args):
                        violations.append(
                            f"Rule '{rule.name}' produced ungrounded variable in head: {derived.format()}"
                        )
                        continue
                    if derived.key() not in positive_facts:
                        positive_facts[derived.key()] = derived
                        derivation_trace.append(
                            {
                                "step": steps + 1,
                                "rule": rule.name,
                                "derived": derived.format(),
                                "bindings": subst,
                            }
                        )
                        changed = True
                        steps += 1
                        if steps >= self.max_derivation_steps:
                            break
                if steps >= self.max_derivation_steps:
                    break

        # 4. Logical & Deontic Consistency Checks
        for key in explicit_negations:
            if key in positive_facts:
                violations.append(
                    f"Logical contradiction: both {positive_facts[key].format()} and not {positive_facts[key].format()} hold"
                )

        for _, atom in positive_facts.items():
            if atom.predicate in ("contradiction", "inconsistent", "conflict"):
                violations.append(f"Derived contradiction predicate: {atom.format()}")

        obligated = {atom.args for atom in positive_facts.values() if atom.predicate == "obligatory"}
        forbidden = {atom.args for atom in positive_facts.values() if atom.predicate == "forbidden"}
        executed = {atom.args for atom in positive_facts.values() if atom.predicate == "executed"}

        for args in obligated & forbidden:
            violations.append(f"Deontic conflict: action {args} is both obligatory and forbidden")
        for args in forbidden & executed:
            violations.append(f"Deontic violation: forbidden action {args} was executed")

        for req_pred in raw_invariants.get("required_derived_predicates", []):
            if not any(atom.predicate == req_pred for atom in positive_facts.values()):
                violations.append(f"Required invariant predicate '{req_pred}' was not derived")

        # 5. Contraction & Generator Invariants
        contraction_checks: List[Dict[str, Any]] = []
        if not raw_generators:
            violations.append("Universe must define at least one generative_principle")
        for gen in raw_generators:
            gtype = gen.get("type")
            if gtype in ("ifs_attractor", "ifs_affine"):
                res = verify_ifs_contraction(gen)
                contraction_checks.append(res)
                if not res["valid"]:
                    violations.append(f"IFS Invariant failed ({res['generator']}): {res['reason']}")
            elif gtype == "semantic_recursion":
                res = verify_semantic_recursion(gen)
                contraction_checks.append(res)
                if not res["valid"]:
                    violations.append(
                        f"Semantic recursion invariant failed ({res['generator']}): {res['reason']}"
                    )
            elif gtype == "complex_dynamical":
                family = gen.get("family", "mandelbrot")
                escape_r = float(gen.get("escape_radius", 2.0))
                power = int(gen.get("power", 2))
                ok = family in ("mandelbrot", "julia") and escape_r >= 2.0 and power >= 2
                res = {
                    "generator": gen.get("name", family),
                    "valid": ok,
                    "family": family,
                    "escape_radius": escape_r,
                    "power": power,
                    "reason": "Dynamical escape invariant verified"
                    if ok
                    else "Invalid complex dynamical parameters (require escape_radius >= 2, power >= 2)",
                }
                contraction_checks.append(res)
                if not ok:
                    violations.append(res["reason"])
            else:
                violations.append(f"Unknown generative_principle type: {gtype!r}")

        # 6. SymPy Symbolic Conservation / Symmetry Invariants
        symbolic_proofs: List[Dict[str, Any]] = []
        for sym_dict in raw_invariants.get("symbolic", []):
            try:
                spec = SymbolicInvariantSpec.from_dict(sym_dict)
                proof = verify_symbolic_invariant(spec)
                symbolic_proofs.append(proof)
                if not proof["proved"]:
                    violations.append(
                        f"Symbolic invariant '{spec.name}' failed: residual={proof['residual']}"
                    )
            except Exception as exc:
                violations.append(f"Symbolic invariant error: {exc}")

        derived_list = sorted(a.format() for a in positive_facts.values())
        return VerificationReport(
            valid=(len(violations) == 0),
            universe_name=name,
            derived_facts=derived_list,
            derivation_trace=derivation_trace,
            contraction_checks=contraction_checks,
            symbolic_proofs=symbolic_proofs,
            violations=violations,
        )


def commit_verified_universe(
    store: LocalCASStore,
    universe: Dict[str, Any],
    pin_key: Optional[str] = None,
) -> Tuple[str, VerificationReport]:
    """Verify 4-pillar consistency and commit the full Merkle-DAG into local-first CAS."""
    engine = InferenceEngine()
    report = engine.verify_universe(universe)
    if not report.valid:
        raise ValueError(
            "Universe rejected by Inference & Consistency Engine:\n- "
            + "\n- ".join(report.violations)
        )

    axiom_node = MerkleNode(
        kind="axiom_bundle",
        body={"axioms": sorted(str(a) for a in universe.get("axioms", []))},
    )
    axiom_cid = store.put_node(axiom_node)

    inv_node = MerkleNode(
        kind="invariant_spec",
        body={"invariants": universe.get("invariants", {})},
        links=(axiom_cid,),
    )
    inv_cid = store.put_node(inv_node)

    gen_cids: List[str] = []
    for gen in universe.get("generative_principles", []):
        g_node = MerkleNode(
            kind="generative_rule",
            body=gen,
            links=(axiom_cid, inv_cid),
        )
        gen_cids.append(store.put_node(g_node))

    rule_node = MerkleNode(
        kind="inference_rule_set",
        body={"inference_rules": universe.get("inference_rules", [])},
        links=(axiom_cid,),
    )
    rule_cid = store.put_node(rule_node)

    proof_node = MerkleNode(
        kind="inference_proof",
        body=report.to_dict(),
        links=(axiom_cid, inv_cid, rule_cid, *gen_cids),
    )
    proof_cid = store.put_node(proof_node)

    root_body: Dict[str, Any] = {
        "name": str(universe.get("name", "unnamed-universe")),
        "version": int(universe.get("version", 1)),
        "axiom_cid": axiom_cid,
        "invariant_cid": inv_cid,
        "generator_cids": gen_cids,
        "rule_cid": rule_cid,
        "proof_cid": proof_cid,
    }
    links = [axiom_cid, inv_cid, rule_cid, proof_cid, *gen_cids]
    if universe.get("parent_root_cid"):
        root_body["parent_root_cid"] = str(universe["parent_root_cid"])
        links.append(str(universe["parent_root_cid"]))

    root_node = MerkleNode(
        kind="universe_root",
        body=root_body,
        links=tuple(links),
    )
    root_cid = store.put_node(root_node)

    resolved_pin = pin_key or f"universe/{root_node.body['name']}"
    store.pin_root(resolved_pin, root_cid)
    store.append_event(
        "COMMIT_UNIVERSE",
        root_cid,
        {"name": root_node.body["name"], "derived_count": len(report.derived_facts)},
    )
    return root_cid, report


def evolve_universe(
    store: LocalCASStore,
    root_cid: str,
    additional_axioms: Optional[List[str]] = None,
    additional_rules: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[str, VerificationReport]:
    """Autonomously derive closure theorems, elevate derived facts into successor axioms, and re-commit."""
    root_node = store.get_node(root_cid)
    if root_node is None or root_node.kind != "universe_root":
        raise KeyError(f"Universe root {root_cid} not found in CAS")

    axiom_node = store.get_node(root_node.body["axiom_cid"])
    inv_node = store.get_node(root_node.body["invariant_cid"])
    rule_node = store.get_node(root_node.body["rule_cid"])
    proof_node = store.get_node(root_node.body["proof_cid"])
    assert axiom_node and inv_node and rule_node and proof_node

    generators = []
    for gcid in root_node.body["generator_cids"]:
        gnode = store.get_node(gcid)
        if gnode is None:
            raise KeyError(f"Missing generator {gcid}")
        generators.append(gnode.body)

    evolved_axioms = sorted(
        set(proof_node.body["derived_facts"])
        | set(axiom_node.body["axioms"])
        | set(additional_axioms or [])
    )
    evolved_rules = list(rule_node.body["inference_rules"]) + list(additional_rules or [])
    next_universe = {
        "name": root_node.body["name"],
        "version": int(root_node.body.get("version", 1)) + 1,
        "parent_root_cid": root_cid,
        "axioms": evolved_axioms,
        "invariants": inv_node.body["invariants"],
        "generative_principles": generators,
        "inference_rules": evolved_rules,
    }
    return commit_verified_universe(store, next_universe)
