# Composable Verification Ecosystem

Status: architecture baseline / proposed
Date: 2026-12-18
Host workspace: `Mujshanan/RMC`

## 1. Purpose

Build a composable ecosystem for intelligent generation, independent verification, and governed reuse of computational artifacts. The ecosystem is not a monolith and does not merge the identities or repositories of its constituent projects.

The governing separation is:

- **Production plane:** proposes and computes artifacts.
- **Evidence and verification plane:** checks artifacts and evidence independently.
- **Governance plane:** binds identity, provenance, policy, reuse, and final authorization.

Intelligence proposes. Engineering and scientific tools calculate. Independent verifiers challenge. Admission authorities decide. Humans retain responsibility for consequential engineering and operational decisions.

## 2. System ownership

| System | Responsibility | Trust role |
|---|---|---|
| VDC-Core | Bounded certificate court and admission protocol | Small trusted admission boundary, subject to its declared verification profile |
| VDC-MoE | Learned proof-search routing and resource allocation | Untrusted proposal/search component |
| RMC | Scientific search and certificate-generation application | Untrusted producer |
| Lean kernel / Comparator | Mathematical proof checking and challenge comparison | Independent mathematical verification mechanisms |
| PRA | Controlled execution, resource accounting, and provenance | Evidence-producing execution boundary |
| CRT | Dependency closure, validity/staleness, reuse, and withdrawal | Evidence lifecycle and integrity |
| Claim Court | Admission of complete claims under explicit policy | Application-level decision authority |
| Tessera | Structural engineering workflow orchestration | Untrusted coordinator/proposer |
| MovingSpace / CAL | Independent structural-engineering evidence verification | Domain-specific verification authority |

These remain independently versioned systems. Shared interfaces do not imply shared trust or identical verification semantics.

## 3. Architecture

```text
PRODUCTION / SEARCH
  VDC-MoE -> proof experts -> proof candidates
  RMC -> scientific candidates
  Tessera -> engineering candidates
  domain tools / solvers -> computed artifacts
                 |
                 v
EVIDENCE / VERIFICATION
  PRA -> execution evidence and provenance
  Lean kernel / Comparator -> mathematical proof checks
  CAL -> structural engineering checks
  VDC -> certificate admission under a declared profile
                 |
                 v
GOVERNANCE / LIFECYCLE
  CRT -> dependency validity, reuse, invalidation, withdrawal
  Claim Court -> complete-claim policy decision
  human authority -> consequential approval / deployment
```

This is a logical architecture, not a mandatory serial pipeline. Domain-specific verifiers may run before or after certificate packaging. A VDC admission result must never replace a domain authority's substantive verification.

## 4. Shared interfaces

Standardize versioned interfaces, not internal implementations:

1. **Project identity:** project, revision, and immutable execution context.
2. **Artifact identity:** exact inputs, outputs, schemas, and content digests.
3. **Certificate envelope:** schema version, domain payload reference, subject identity, verifier profile, and evidence references.
4. **Verification protocol:** verifier identity/version, checks performed, cost/resource profile, and result.
5. **Provenance envelope:** producer, toolchain, execution identity, environment, and resource accounting.
6. **Reuse manifest:** dependency closure, dependency versions/digests, and validity state.

Domain payloads remain domain-specific. A Lean proof certificate and a structural calculation certificate must not be treated as semantically interchangeable.

## 5. VDC verification profiles

Do not conflate two distinct claims:

- **Strict polynomial profile:** certificate size is polynomially bounded in the encoded instance size, and court cost is polynomially bounded in instance size. This is the profile relevant to the NP-shaped certificate-court claim.
- **Artifact-bounded profile:** verification is bounded relative to the submitted artifact size and explicit resource limits. This supports general large Lean proof artifacts but is not automatically polynomial in the original theorem input size.

Every admission result must identify its profile. A result under the artifact-bounded profile must not be described as an NP verifier result.

VDC checks certificate admissibility and bindings. It does not, by itself, prove that a simulation faithfully models a physical plant or that an engineering solver's mathematical model is physically adequate.

## 6. Trust invariants

1. Proposal components cannot construct trusted court results.
2. Router scores, model confidence, expert consensus, and search success never constitute proof of correctness.
3. Every admitted certificate is bound to its exact subject, inputs, verifier profile, policy, and evidence.
4. Missing, stale, contradictory, malformed, or resource-exhausted evidence cannot become ACCEPT.
5. Timeouts are censored search/verification outcomes, not proofs of nonexistence or invalidity.
6. Dependency changes trigger revalidation or invalidation according to the declared policy.
7. Cryptographic authenticity, storage durability, and physical execution guarantees require explicit implementation/refinement assumptions; Lean types alone do not establish them.
8. CAL retains independent engineering authority; VDC does not absorb CAL internals.
9. Human authorization remains mandatory where the domain's safety or governance policy requires it.

## 7. Integration sequence

### Phase 1 — Stabilize existing proof-admission work
- Preserve PRA-001, PRA-002, and PRA-003 as isolated branches; do not merge or extract them as part of this architecture document.
- Resolve existing challenge/solution/configuration/execution binding and admission-boundary gaps.
- Pin toolchains and record reproducible baselines.
- Define the certificate envelope and provenance fields.

### Phase 2 — Build the proof factory
- Standardize proof-attempt records and expert interfaces.
- Establish static routing and baseline expert measurements.
- Add learned MoE routing only after a static baseline exists.
- Route every candidate through Comparator/kernel checks and VDC admission.
- Record UNKNOWN, timeout, rejection, and admission as distinct outcomes.

### Phase 3 — Generalize
- Connect CRT dependency-aware reuse and invalidation.
- Add a CAL adapter without merging CAL with VDC.
- Evaluate a simulated CPS/ICS change-admission workflow only after proof admission is stable.

### Phase 4 — Research validation
- Compare against Comparator-only and Comparator + provenance baselines.
- Measure false admission, false rejection, UNKNOWN classification, evidence-substitution detection, verification overhead, and resource use.
- Make novelty claims only where experiments and literature review support them.

## 8. Non-goals

- Solving P versus NP.
- Claiming all Lean proof verification is polynomial in theorem-input size.
- Replacing Lean's kernel, Comparator, PRA, CRT, or CAL.
- Treating an AI model or MoE router as a verifier.
- Creating one monolithic repository or universal verifier.
- Automatically deploying safety-critical engineering or ICS changes.

## 9. Repository ownership rule

This document is an architecture baseline maintained in the RMC workspace because RMC is the current active implementation context. It does not make RMC the owner of VDC, PRA, CRT, Tessera, or CAL. Each project retains its own repository, release process, and authority. Cross-project changes should be proposed through versioned schemas and explicit integration pull requests.
