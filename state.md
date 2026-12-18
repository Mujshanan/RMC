# RMC implementation status

**Updated:** 2026-12-18  
**Branch:** `feat/rmc-05-heat-equation-benchmark`  
**Overall pilot completion:** **70%** — implementation and CI gates are substantially complete; independent review and assurance work remain. This is a project-management estimate, not a correctness probability.

## Phase tracking

| Phase | Completion | Status | Exit condition |
|---|---:|---|---|
| RMC-01 repair memory and deterministic planner | 100% | Implemented baseline | Existing tests and CI |
| RMC-02 multi-probe certificate | 100% | Implemented baseline | Numerical review remains part of overall audit |
| RMC-03 Lean gate and Rust runtime | 100% | Implemented baseline | Cross-language semantic review |
| RMC-04 hash-bound evidence and profiling | 100% | PR #5 draft | Merge only with parent PR and review |
| RMC-05 finite-grid heat benchmark | 100% | PR #6 draft | Fresh CI plus independent review |
| Shared golden payload and adversarial vectors | 100% | Implemented; CI running | Python/Rust exact digest and vector parity |
| Canonical JSON conformance and parser hardening | 20% | Open | Duplicate-key, Unicode, integer-boundary, negative-zero vectors |
| Independent numerical/security review | 0% | Not started externally | Written review and resolved findings |
| Provenance/source-execution assurance | 0% | Not designed | Explicit evidence model; hashes alone are insufficient |
| CAL admission/integration | 0% | Deferred | Independent review and explicit CAL adapter contract |

## Current evidence

- RMC-04 Lean profiling, Rust formatting/tests, and artifact capture passed on the profiling branch.
- RMC-05 Python tests and Ruff passed on the golden-payload implementation commit.
- RMC-05 Lean build and profiler capture passed on that commit.
- Rust formatting passed; Rust tests were still running at the last status check.
- The latest branch head includes the preliminary audit report; it does not change executable code beyond the CI-tested implementation commit.

## Blocking items

1. Confirm final Rust test result on the golden-payload commit.
2. Add strict cross-language JSON parser conformance, especially duplicate-key rejection.
3. Obtain independent numerical and security review.
4. Keep PRs #5 and #6 draft and unmerged until the review is complete.
5. Do not integrate with CAL before these gates close.

## Assurance boundary

The heat benchmark verifies a supplied finite grid against a pinned FTCS discrete
scheme, initial/boundary conditions, and a stability check. It is not a continuum
PDE proof. SHA-256 bindings establish byte identity, not source execution,
provenance, or physical correctness. Lean proves the abstract decision contract,
not floating-point numerical soundness.
