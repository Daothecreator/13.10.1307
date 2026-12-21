/-
  Sovereign AI-HPC Orchestration Layer — Lean 4 Dependent Type Theory Proof
  Proves MLS non-interference invariant for STRAP1EnclaveNetwork.checkMlsFlow
  and BDOA-SOIM v2.0 dual-rail mutual-exclusion safety.
-/

namespace SovereignIGWEL

structure SecurityLabel where
  dvCleared       : Bool
  compartmentMask : Nat
  strapTier       : Nat
  deriving Repr, DecidableEq

/-- Lattice partial order Label(s) <= Label(t) -/
def labelDominates (s t : SecurityLabel) : Bool :=
  ((!s.dvCleared) || t.dvCleared) &&
  ((s.compartmentMask &&& t.compartmentMask) == s.compartmentMask) &&
  (s.strapTier <= t.strapTier)

/-- Exact model of AlphabetIGWELManifold.checkMlsFlow -/
def checkMlsFlow (s t : SecurityLabel) (strapsoCosigned : Bool) : Bool :=
  if strapsoCosigned then true else labelDominates s t

/-- Primary Non-Interference Invariant:
    ∀ s t c, checkMlsFlow s t c = true → (labelDominates s t = true ∨ c = true) -/
theorem mls_flow_non_interference (s t : SecurityLabel) (c : Bool) :
    checkMlsFlow s t c = true → (labelDominates s t = true ∨ c = true) := by
  intro h
  cases c with
  | true =>
    exact Or.inr rfl
  | false =>
    simp [checkMlsFlow] at h
    exact Or.inl h

/-- Lattice Reflexivity: every label dominates itself -/
theorem label_dominates_refl (s : SecurityLabel) :
    labelDominates s s = true := by
  cases hdv : s.dvCleared <;> simp [labelDominates, hdv, Nat.and_self]

/-- BDOA-SOIM v2.0 Dual-Rail Code Space & Muller C-Element -/
inductive DualRailState where
  | Spacer   -- (0, 0)
  | Valid0   -- (0, 1)
  | Valid1   -- (1, 0)
  deriving Repr, DecidableEq

def dualRailToPair : DualRailState → Bool × Bool
  | DualRailState.Spacer => (false, false)
  | DualRailState.Valid0 => (false, true)
  | DualRailState.Valid1 => (true, false)

def phiMutex (d : Bool × Bool) : Prop :=
  ¬(d.1 = true ∧ d.2 = true)

theorem valid_dual_rail_mutex (st : DualRailState) :
    phiMutex (dualRailToPair st) := by
  cases st <;> simp [dualRailToPair, phiMutex]

def mullerC (a b y : Bool) : Bool :=
  (a && b) || ((a || b) && y)

theorem mullerC_set (y : Bool) : mullerC true true y = true := by
  cases y <;> rfl

theorem mullerC_reset (y : Bool) : mullerC false false y = false := by
  cases y <;> rfl

theorem mullerC_hold_01 (y : Bool) : mullerC false true y = y := by
  cases y <;> rfl

theorem mullerC_hold_10 (y : Bool) : mullerC true false y = y := by
  cases y <;> rfl

end SovereignIGWEL
