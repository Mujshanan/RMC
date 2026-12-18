# RMC-05 preliminary implementation audit

**Status:** internal preliminary audit; not an independent external review  
**Scope:** finite-grid FTCS heat-equation verifier on `feat/rmc-05-heat-equation-benchmark`  
**Decision:** retain draft status; do not merge or admit into CAL yet.

## Findings fixed in this audit pass

### A-01 — Python/Rust grid resource-cap divergence
- **Severity:** high (resource-control and cross-language consistency)
- **Finding:** Rust enforced a one-million stored-point limit; Python did not.
- **Correction:** Python now rejects when `(nx + 1) * (nt + 1) > 1_000_000`.
- **Regression:** Python test mutates a valid payload to an oversized grid and expects rejection.
- **Status:** code changed; fresh CI required.

### A-02 — adversarial catalogue was not actually shared as executable tests
- **Severity:** medium (test-coverage claim overstated)
- **Finding:** Python exercised six hard-coded mutations and Rust only asserted that the JSON catalogue contained nine entries.
- **Correction:** both language suites now load `fixtures/heat/adversarial.json`, iterate its nine entries, apply the declared mutation, re-digest the payload, and assert the expected rejection reason or pinned-policy rejection.
- **Status:** code changed; fresh CI required.

## Remaining blockers

### A-03 — no golden cross-language payload
- **Severity:** high (cross-language conformance)
- **Finding:** Python and Rust originally constructed independent reference payloads, so matching local tests did not establish shared digest interoperability.
- **Correction:** added `fixtures/heat/reference_payload.json`. Python checks its producer output against the fixture's canonical object and digest; Rust verifies the same checked-in bytes and asserts the exact SHA-256.
- **Status:** code changed; fresh CI required.

### A-04 — artifact hashes are not provenance
The four artifact bindings establish byte identity only. They do not prove that the claimed solver source produced the supplied numerical grid, that the build was reproducible, or that the environment declaration is authentic. Treat provenance as an explicit separate assurance claim; do not upgrade this certificate to source-execution attestation.

### A-05 — Lean is a decision-contract proof, not numerical verification
The Lean theorem proves the Boolean eight-gate decision relation. It does not derive the gate facts from the Rust computation, verify floating-point operations, or prove the FTCS residual bound. Keep this boundary explicit.

### A-06 — canonical JSON edge cases need a conformance suite
Python's JSON parser and Rust's serde parser need shared tests for duplicate object keys, integer boundaries, Unicode escaping, negative zero, malformed decimal strings, and non-finite decimal text. Reject ambiguous encodings rather than allowing parser-specific interpretations.


### A-07 — canonical JSON integer and Unicode parity
- **Severity:** high (cross-language interpretation and resource safety)
- **Finding:** Python accepts arbitrary-precision JSON integers, while Rust's JSON number representation is bounded; the Rust grid parser also used an unchecked `u64 as usize` cast.
- **Correction:** Python now enforces the interoperable signed-i64/unsigned-u64 integer range, rejects the negative-zero integer token, and uses a strict integer parser. Rust grid conversion now uses `usize::try_from`. A shared fixture covers escaped Unicode, the i64 minimum, u64 maximum, negative zero, and u64 overflow; both test suites consume the same vectors.
- **Status:** implemented; Python and Rust shared-vector tests passed on the corrected branch workflows (#50260709329 and #50260709117). The Rust negative-zero vector is exercised by `executes_shared_canonical_json_vectors`.

### A-08 — decimal-string grammar parity remains incomplete
- **Severity:** medium (parser consistency)
- **Finding:** decimal strings are parsed by Python `float` and Rust `f64::from_str`; accepted lexical forms may differ even when both reject non-finite results.
- **Correction:** both implementations now enforce the same ASCII decimal grammar: optional leading minus, canonical integer part, optional fractional part with digits, and optional exponent. Both reject leading plus, whitespace, leading zeros, incomplete fractions/exponents, non-finite tokens, and separators. Shared vectors are consumed by Python and Rust tests.
- **Status:** implemented; Python and Rust decimal grammar vector tests passed on the corrected branch workflows (#50260709329 and #50260709117).

### A-09 — independent implementation review outstanding

A reviewer should derive the FTCS stencil and stability condition independently, inspect both implementations, and test malformed inputs, arithmetic overflow, policy substitution, and artifact binding failures. CI success is not a substitute for this review.

## Required exit criteria

- [x] Golden reference payload consumed by Python and Rust; exact digest asserted.
- [x] Duplicate-key rejection enforced in Python and Rust for both RMC-04 evidence and RMC-05 heat payloads.
- [x] Add shared Unicode and integer-boundary canonical JSON vectors; negative-zero and overflow rejection passed in Python and Rust CI (#50260709329, #50260709117).\n- [x] Add shared malformed-decimal and decimal-grammar conformance vectors; Python and Rust CI passed (#50260709329, #50260709117).
- [x] Shared adversarial vectors executed by both language test suites.
- [x] Canonical JSON and decimal-string conformance vectors pass in both Python and Rust on the observed corrected commit (CI runs #50260709329 and #50260709117).
- [ ] Rust numerical implementation reviewed independently.
- [ ] Python/Rust reason-code mapping reviewed.
- [ ] Lean gate contract reviewed and its boundary documented.
- [ ] Fresh CI passes on the final reviewed commit.
- [ ] External review findings resolved or explicitly accepted with rationale.

## Assurance statement

The current benchmark can establish that a supplied finite grid satisfies the
pinned FTCS discrete update, initial/boundary conditions, and stability check,
subject to the implementation's floating-point arithmetic and trust assumptions.
It does not establish continuum PDE correctness, source execution provenance,
or uniqueness of a reconstructed solution.
