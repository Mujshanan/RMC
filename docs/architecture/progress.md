# Ecosystem Progress Dashboard

Last updated: 2026-12-18
Branch: docs/vdc-ecosystem-foundation

> All percentages below are planning estimates, not test coverage, verified implementation, or a claim of scientific completion. Adjust them when evidence changes.

## Weighted programme estimate

**Estimated overall completion: 14%**

| Step | Weight | Estimated completion | Evidence / exit condition |
|---|---:|---:|---|
| 1. Architecture and ownership baseline | 10% | 80% | Draft architecture and VDC-MoE documents exist; review and interface decisions remain |
| 2. Shared certificate + provenance schemas | 15% | 0% | Versioned schemas, canonical identity rules, examples, compatibility tests |
| 3. VDC-Core formal specification and cost model | 20% | 15% | Specification outline exists; pinned Lean build, cost semantics, and refinement proof remain |
| 4. Comparator/PRA evidence-bound admission | 20% | 20% | Existing components/branches provide a starting point; end-to-end binding and adversarial tests remain |
| 5. Static VDC-MoE expert router | 15% | 0% | Expert API, ProofAttempt record, deterministic budgets, static fallback and tests |
| 6. Benchmarking and learned MoE | 10% | 0% | Reproducible baseline first; then learned routing comparison |
| 7. CRT dependency-aware reuse | 5% | 0% | Versioned dependency manifest, stale/unknown/valid transitions, invalidation tests |
| 8. CAL and CPS/ICS adapters | 5% | 0% | Separate domain adapter and simulated change-admission evaluation |

Weighted estimate: 0.10×80 + 0.15×0 + 0.20×15 + 0.20×20 = **14%**.

## Gate-by-gate completion criteria

### 1. Architecture and ownership baseline — 80%
- [x] Define production, verification, and governance planes.
- [x] Define project ownership boundaries.
- [x] Specify VDC-MoE as untrusted proposal/search.
- [ ] Review and approve shared interface boundaries.
- [ ] Record cross-project owners and versioning policy.

### 2. Shared certificate and provenance schemas — 0%
- [ ] Define canonical project/revision identity.
- [ ] Define artifact identity and digest encoding.
- [ ] Define certificate envelope and schema versioning.
- [ ] Define provenance and resource-accounting envelope.
- [ ] Add valid, invalid, stale, missing, and contradictory fixtures.
- [ ] Add Python/Rust cross-implementation fixture tests where applicable.

### 3. VDC-Core — 15%
- [ ] Pin Lean and Mathlib toolchain.
- [ ] Compile the current specification without placeholders.
- [ ] Separate strict polynomial profile from artifact-bounded profile.
- [ ] Define explicit certificate encoding and size measure.
- [ ] Define court operational cost semantics.
- [ ] Prove the implementation refines the declared cost model.
- [ ] Add negative and adversarial certificate tests.

### 4. Comparator/PRA evidence-bound admission — 20%
- [ ] Bind challenge, statement, proof artifact, axiom policy, and verifier identity.
- [ ] Bind PRA execution ID and resource evidence to the same verification event.
- [ ] Define final outcome taxonomy and precedence.
- [ ] Test challenge substitution and artifact substitution.
- [ ] Test verifier-version and axiom-policy mismatch.
- [ ] Test fabricated, missing, stale, and contradictory execution evidence.
- [ ] Establish replay and resource-exhaustion semantics.

### 5. Static VDC-MoE — 0%
- [ ] Define expert interface and version identity.
- [ ] Define ProofAttempt schema.
- [ ] Implement deterministic rule-based routing.
- [ ] Enforce global/per-expert budgets outside the learned router.
- [ ] Add fallback behavior and failure isolation.
- [ ] Route every candidate to Comparator/Lean and VDC.

### 6. Benchmarking and learned MoE — 0%
- [ ] Create fixed theorem corpus and pinned environment.
- [ ] Measure experts individually.
- [ ] Compare uniform and static routing under equal budgets.
- [ ] Train a learned top-k router only after baseline.
- [ ] Treat timeouts as censored outcomes.
- [ ] Report admitted proofs per compute, cost, UNKNOWN, and resource exhaustion.

### 7. CRT — 0%
- [ ] Define dependency manifest.
- [ ] Implement VALID / STALE / UNKNOWN transitions.
- [ ] Test dependency withdrawal and transitive invalidation.
- [ ] Reverify before reuse.

### 8. CAL and CPS/ICS — 0%
- [ ] Define a separate CAL adapter contract.
- [ ] Preserve CAL's independent PASS / FAIL / ABSTAIN authority.
- [ ] Build a simulated configuration-change certificate.
- [ ] Evaluate independent verification and human authorization boundaries.

## Adjustable estimate policy

The percentage for each step is an editable estimate. Change it only when the evidence listed in that step's exit condition has materially advanced. Do not equate:
- documentation drafted with implementation;
- code written with tests passing;
- tests passing with formal proof;
- Lean kernel acceptance with physical-model validity;
- timeout with theorem failure.

The weighted programme estimate is recomputed from the step weights and estimates. It is a planning indicator only.
