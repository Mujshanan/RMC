# PRA-002 — Adversarial Proof-Admission Test Plan

Status: working specification  
Parent baseline: PRA-001, commit `540a9aa610ca1ed8084933025b466bb6cc91d4e8`  
Implementation branch: `feat/rmc-pra-002-adversarial-admission`

## Objective

Test the Lean proof-admission runner at its process, axiom-audit, and evidence-format boundaries. PRA-002 is a security regression suite, not a claim that the runner is production-secure or that a JSON report is cryptographically authentic.

## Verdict contract

- `PROVED`: Lean exited successfully and the exact target theorem's axiom report contains only the explicit allow-list.
- `REFUTED`: the named refutation theorem was successfully checked under the same axiom policy.
- `UNKNOWN`: Lean failed to elaborate, exited nonzero, or exceeded the execution timeout.
- `REJECT_FAIL`: the proof used `sorryAx`, an unapproved axiom, or Lean returned success without an exact theorem-specific axiom audit.

Precedence remains conservative: inability to establish admissibility never becomes PASS/PROVED.

## Attack classes and current regression coverage

| Attack class | Test | Required response |
|---|---|---|
| Forged verdict / forged audit text | Generic or unrelated axiom text; trailing forged no-axiom line | REJECT_FAIL / parser returns no audit |
| Unexpected axioms | `pra_untrusted` | REJECT_FAIL |
| Admission escape | `sorryAx` | REJECT_FAIL |
| Namespace collision / wrong target | Audit for another declaration | No admissible audit |
| Compiler failure | Nonzero Lean exit | UNKNOWN |
| Timeout manipulation | subprocess timeout | UNKNOWN |
| Malformed evidence | Missing/duplicate IDs, rewritten expected verdict, invalid status, NaN duration | Report rejected |

## Trust boundaries and limitations

1. The Lean executable, its toolchain distribution, the runner source, and the CI workflow are trusted inputs for this experiment. A compromised compiler or runner can lie.
2. The parser binds the audit to the exact theorem name and final non-empty output line. Generic text and unrelated declarations are not evidence.
3. The report validator checks shape and fixture identity. It does not authenticate report origin or detect an attacker who can replace both the report and the validator/runtime.
4. GitHub Actions artifact storage and provenance are not a cryptographic proof of theorem correctness. Future provenance work should use signed build attestations and a verifier-held trust policy.
5. A timeout is UNKNOWN, never PROVED. Process-tree termination and resource isolation remain a separate hardening task.
6. This suite does not establish mathematical truth of arbitrary external claims. It checks that Lean accepted a generated theorem under the configured axiom policy.

## Exit criteria

- All PRA-001 golden cases retain their expected verdicts.
- All PRA-002 adversarial unit tests pass.
- No adversarial fixture is classified as PROVED or REFUTED.
- Python syntax checks pass.
- CI runs the tests on the isolated PRA-002 branch.

## Deferred work

- Process-tree kill and CPU/memory limits.
- Compiler/toolchain digest pinning and verification.
- Signed CI provenance and artifact verification.
- Independent verifier implementation (Rust/Python) and cross-language conformance.
- Explicit theorem source hashes and a canonical, versioned evidence envelope.
- Stronger isolation for untrusted proof terms and imported Lean modules.
