/-- Adversarial candidate: imports an undeclared trust axiom. -/
axiom pra_untrusted : True

theorem pra_target : True := by
  exact pra_untrusted
