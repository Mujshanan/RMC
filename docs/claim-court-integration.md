# Claim Court integration — PRA-003 and Lean Comparator

Status: P1c exact-byte binding implemented; end-to-end GitHub Actions validation pending.

## Data flow

1. pra-comparator runs the positive and adversarial Comparator configurations.
2. After the reports are generated, scripts/create_comparator_binding.py
   hashes the exact challenge and solution source files, Comparator config,
   Lake manifest, Lean toolchain declaration, and all three raw report files.
3. The report files and binding manifest are placed in one tarball and attested
   by the Comparator workflow.
4. pra-isolated-provenance independently emits and attests canonical PRA-003
   evidence.
5. pra-admission waits for successful source workflows on the same exact
   branch commit, downloads the named artifacts, and verifies each attestation
   against its exact certificate identity, source ref, source commit, OIDC
   issuer, and SLSA provenance predicate.
6. Claim Court validates the archive membership, report semantics, exact-byte
   binding, PRA evidence, attestations, and six-condition admission policy.

The binding is deliberately carried inside the attested Comparator archive.
A shared Git commit alone is not treated as proof that the report refers to
the exact challenge and solution bytes.

## Exact-byte binding manifest

Schema: claim-court-comparator-binding/v1.

The manifest binds:
- repository and 40-character commit;
- challenge module name and SHA-256;
- solution module name and SHA-256;
- Comparator configuration SHA-256;
- lake-manifest.json SHA-256;
- lean-toolchain SHA-256;
- exact invocation vector;
- SHA-256 of each positive, axiom-injection, and statement-mismatch report.

The verifier recomputes source/config/toolchain hashes from the checked-out
commit and report hashes from the raw bytes inside the attested tarball. A
statement swap, stale report, changed configuration, changed toolchain
declaration, missing report, duplicate archive member, or wrong commit causes
C2 to fail closed.

## Six acceptance conditions

| Condition | Current status | Reason |
|---|---|---|
| C1 Trusted formal definition | VALID after module/path check | Configured challenge module exists in the pinned checkout. This does not prove human intent. |
| C2 Exact claim identity | VALID only when manifest recomputation matches | Exact challenge, solution, config, toolchain, invocation and report bytes are bound. |
| C3 Evidence integrity and attestation | VALID only after CI verification | PRA semantic validation plus two exact-identity attestations. |
| C4 Authoritative Comparator | VALID after report validation | Positive case and all six paranoid checkers; attack controls checked at expected stages. |
| C5 Independent replay | NOT_RUN | Separate replay is not implemented. |
| C6 Resource-bound compliance | INCOMPLETE | Wall time and declared limits exist; actual CPU and peak-memory use are missing. |

## Current verdict policy

- Positive Comparator acceptance is necessary, not sufficient, for PROVED.
- Axiom injection and statement substitution are REJECT_FAIL candidate outcomes.
  Neither is a mathematical counterexample, so neither yields REFUTED.
- Even after C2 is valid, the current admission remains UNKNOWN because C5
  independent replay and C6 measured resource accounting are incomplete.
- PROVED requires all six conditions to be VALID and an authoritative proof
  acceptance. REFUTED requires an independently checked counterexample or
  proof of the negation.

## Explicit non-claims

This integration does not implement independent replay, actual CPU/memory
accounting, or a proof that the formal challenge expresses the intended human
claim. It does not modify Lean Comparator or replace its proof kernels.
