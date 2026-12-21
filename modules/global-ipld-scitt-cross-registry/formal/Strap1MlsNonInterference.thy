theory Strap1MlsNonInterference
  imports Main
begin

record security_label =
  dv_cleared       :: bool
  compartment_mask :: "nat set"
  strap_tier       :: nat

definition label_dominates :: "security_label ⇒ security_label ⇒ bool" where
  "label_dominates s t ≡
     (dv_cleared s ⟶ dv_cleared t) ∧
     (compartment_mask s ⊆ compartment_mask t) ∧
     (strap_tier s ≤ strap_tier t)"

definition check_mls_flow :: "security_label ⇒ security_label ⇒ bool ⇒ bool" where
  "check_mls_flow s t strapso_cosigned ≡
     if strapso_cosigned then True else label_dominates s t"

theorem mls_flow_non_interference:
  "check_mls_flow s t c ⟹ (label_dominates s t ∨ c)"
proof -
  assume h: "check_mls_flow s t c"
  show "label_dominates s t ∨ c"
  proof (cases c)
    case True
    then show ?thesis by simp
  next
    case False
    with h have "label_dominates s t"
      unfolding check_mls_flow_def by simp
    then show ?thesis by simp
  qed
qed

theorem label_dominates_transitive:
  "⟦ label_dominates a b; label_dominates b c ⟧ ⟹ label_dominates a c"
  unfolding label_dominates_def by auto

end
