# Claim Court integration plan

Goal: connect the separately attested PRA-003 evidence and Lean Comparator
reports to a fail-closed Claim Court decision record.

Architecture: Comparator remains the mathematical checker; PRA-003 remains a
resource/provenance recorder for its own probe fixtures. A coordinator joins
the two attested artifacts only after successful source workflows on the exact
same commit. A small Python policy layer validates their contents and emits
five-verdict decisions. A shared commit is not accepted as claim binding.

## Constraints

- Work only on feat/rmc-pra-003-isolation-provenance; do not merge to main.
- Do not reimplement Comparator or trust proposer-supplied success flags.
- A candidate rejection or statement mismatch is not mathematical REFUTED.
- Missing claim binding, independent replay, or actual resource measurements
  must prevent PROVED.

## Tasks

- [x] Extract reusable strict Comparator report validation.
- [x] Implement the five verdicts and six-condition fail-closed policy.
- [x] Verify exact attestation identity, source ref, source commit, OIDC issuer,
      and SLSA provenance predicate.
- [x] Add bounded tarball parsing and duplicate-key rejection.
- [x] Reuse the existing PRA evidence semantic validator.
- [x] Add adversarial unit tests and the same-commit CI coordinator.
- [ ] Validate the integrated workflow in GitHub Actions.
- [ ] Confirm the generated decision is UNKNOWN for the current evidence.

Acceptance: positive Comparator accepted; axiom and mismatch candidates rejected;
the current overall admission remains UNKNOWN until C2, C5 and C6 are complete.
