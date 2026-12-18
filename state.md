# Ecosystem State

Last updated: 2026-12-18
Workspace: Mujshanan/RMC
Branch: docs/vdc-ecosystem-foundation

## Progress dashboard

See [`docs/architecture/progress.md`](docs/architecture/progress.md) for weighted estimates, step-level exit criteria, and the update policy. Current planning estimate: **14%**; this is not a verified implementation metric.

## Current architecture decision

- [x] Keep VDC as the shared certificate court/admission protocol.
- [x] Keep VDC-MoE as an untrusted proof-search proposer.
- [x] Keep RMC, PRA, CRT, Comparator/Lean, Tessera, and MovingSpace/CAL independently owned.
- [x] Share versioned schemas and protocols rather than merging repositories.
- [x] Keep domain-specific verification authority separate from generic VDC admission.

## Work status

| Workstream | Status | Next gate |
|---|---|---|
| Ecosystem architecture | Drafted in this branch | Review ownership and interfaces |
| VDC-Core | Specification baseline exists in conversation; repository integration not yet performed | Pin Lean/Mathlib and compile; then formal cost model |
| VDC-MoE | Architecture specified; not implemented | Expert API, ProofAttempt schema, static router |
| RMC proof factory | Existing implementation context | Connect proposal output to explicit certificate admission |
| PRA-001 / PRA-002 / PRA-003 | Existing isolated feature branches | Preserve isolation; resolve their stated correctness/security gates |
| Comparator / Lean | Existing proof-checking baseline | Bind challenge, statement, artifact, axioms and verifier identity |
| CRT | Existing reuse/invalidation research | Define versioned dependency manifest and revalidation protocol |
| Tessera / CAL | Separate engineering systems | Later adapter; preserve CAL as independent authority |
| CPS / ICS | Research target only | Consider simulated configuration-admission benchmark after core proof workflow |

## Immediate sequence

1. Review this architecture branch without merging unrelated PRA work.
2. Define the shared certificate envelope and ProofAttempt schema.
3. Establish a static expert router and reproducible benchmark.
4. Compile and validate VDC-Core under a pinned Lean/Mathlib toolchain.
5. Formalize the court cost model and implementation refinement obligations.
6. Connect RMC proof candidates to Comparator and VDC admission.
7. Integrate CRT dependency-aware reuse only after admission identity is stable.

## Status discipline

- Drafted documentation is not implementation.
- A Lean theorem is not considered validated until compiled under the pinned toolchain.
- A successful compiler run is not automatically VDC admission.
- A proof-generation timeout is not a proof of nonexistence.
- No repository merge, branch merge, or security certification is implied by this state file.
