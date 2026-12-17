/-!
RMC certificate-gate specification.

This formalizes the logical decision boundary only. It does not prove that
Python computed the supplied facts correctly or that the probe set covers the
continuum PDE.
-/

namespace RMC

/-- Boolean facts that must all be established by the certificate pipeline. -/
structure CertificateFacts where
  complete : Bool
  payloadHashMatches : Bool
  artifactBindingsMatch : Bool
  rankFull : Bool
  wellConditioned : Bool
  residualWithinTolerance : Bool
  coefficientsMatch : Bool
  obligationsPass : Bool
  deriving DecidableEq, Repr

/-- All independent certificate gates must pass. -/
def allGatesPass (facts : CertificateFacts) : Bool :=
  facts.complete &&
    facts.payloadHashMatches &&
    facts.artifactBindingsMatch &&
    facts.rankFull &&
    facts.wellConditioned &&
    facts.residualWithinTolerance &&
    facts.coefficientsMatch &&
    facts.obligationsPass

/-- The runtime gate accepts only a complete certificate with every gate true. -/
inductive Verdict where
  | accept
  | abstain
  deriving DecidableEq, Repr

def decideCertificate (facts : CertificateFacts) : Verdict :=
  if allGatesPass facts = true then Verdict.accept else Verdict.abstain

/-- The central contract: acceptance is equivalent to all eight gates passing. -/
theorem accept_iff_all_gates (facts : CertificateFacts) :
    decideCertificate facts = Verdict.accept ↔ allGatesPass facts = true := by
  simp [decideCertificate]

/-- In particular, acceptance implies certificate completeness. -/
theorem accept_implies_complete (facts : CertificateFacts)
    (h : decideCertificate facts = Verdict.accept) :
    facts.complete = true := by
  have hall : allGatesPass facts = true :=
    (accept_iff_all_gates facts).mp h
  simp [allGatesPass] at hall
  rcases hall with ⟨⟨⟨⟨⟨⟨⟨hcomplete, _⟩, _⟩, _⟩, _⟩, _⟩, _⟩, _⟩
  exact hcomplete

/-- An incomplete report can never be accepted. -/
theorem incomplete_abstains (facts : CertificateFacts)
    (h : facts.complete = false) :
    decideCertificate facts = Verdict.abstain := by
  simp [decideCertificate, allGatesPass, h]

def passingFacts : CertificateFacts where
  complete := true
  payloadHashMatches := true
  artifactBindingsMatch := true
  rankFull := true
  wellConditioned := true
  residualWithinTolerance := true
  coefficientsMatch := true
  obligationsPass := true

example : decideCertificate passingFacts = Verdict.accept := by
  decide

end RMC


namespace RMC

/-- Eight abstract gates for the independent heat-equation benchmark. -/
structure HeatCertificateFacts where
  complete : Bool
  payloadHashMatches : Bool
  artifactBindingsMatch : Bool
  gridWellFormed : Bool
  stabilityPasses : Bool
  initialConditionPasses : Bool
  boundaryConditionPasses : Bool
  discreteResidualPasses : Bool
  deriving DecidableEq, Repr

def heatAllGatesPass (f : HeatCertificateFacts) : Bool :=
  f.complete && f.payloadHashMatches && f.artifactBindingsMatch &&
  f.gridWellFormed && f.stabilityPasses && f.initialConditionPasses &&
  f.boundaryConditionPasses && f.discreteResidualPasses

inductive HeatVerdict where
  | accept
  | abstain
  deriving DecidableEq, Repr

def decideHeatCertificate (f : HeatCertificateFacts) : HeatVerdict :=
  if heatAllGatesPass f = true then .accept else .abstain

theorem heat_accept_iff_all_gates (f : HeatCertificateFacts) :
    decideHeatCertificate f = .accept ↔ heatAllGatesPass f = true := by
  simp [decideHeatCertificate]

theorem heat_incomplete_abstains (f : HeatCertificateFacts)
    (h : f.complete = false) :
    decideHeatCertificate f = .abstain := by
  simp [decideHeatCertificate, heatAllGatesPass, h]

end RMC
