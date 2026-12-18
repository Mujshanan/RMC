# Claim Court integration — PRA-003 and Lean Comparator

Status: initial fail-closed integration; end-to-end GitHub Actions validation pending.

## Data flow

1. pra-comparator produces and attests the Comparator report tarball.
2. pra-isolated-provenance produces and attests canonical PRA-003 evidence.
3. pra-admission waits for both successful source workflows on the same exact
   branch commit, downloads their named artifacts, and verifies each attestation
   against its exact certificate identity, source ref, source commit, OIDC
   issuer, and SLSA provenance predicate.
4. The Claim Court adapter validates the attested Comparator JSON reports,
   invokes the existing PRA evidence verifier, and applies the six-condition
   admission policy.

A shared commit is not treated as exact claim binding. PRA-003 currently runs
a fixed Lean probe catalogue; it does not execute or bind the Comparator
challenge and solution bytes. C2 therefore remains INCOMPLETE.

## Six acceptance conditions

| Condition | Current status | Reason |
|---|---|---|
| C1 Trusted formal definition | VALID | Configured challenge module exists in the pinned checkout. This does not prove human intent. |
| C2 Exact claim identity | INCOMPLETE | PRA-003 does not bind exact Comparator challenge/solution/configuration bytes. |
| C3 Evidence integrity and attestation | VALID only after CI verification | PRA semantic validation plus two exact-identity attestations. |
| C4 Authoritative Comparator | VALID after report validation | Positive case and all six paranoid checkers; attack controls checked at expected stages. |
| C5 Independent replay | NOT_RUN | Separate replay is not implemented. |
| C6 Resource-bound compliance | INCOMPLETE | Wall time and declared limits exist; actual CPU and peak-memory use are missing. |

## Current verdict policy

- Positive Comparator acceptance is necessary, not sufficient, for PROVED.
- Axiom injection and statement substitution are REJECT_FAIL candidate outcomes.
  Neither is a mathematical counterexample, so neither yields REFUTED.
- The current positive admission must remain UNKNOWN while C2, C5 and C6 are
  incomplete.
- PROVED requires all six conditions to be VALID and an authoritative proof
  acceptance. REFUTED requires an independently checked counterexample or
  proof of the negation.

## Explicit non-claims

This integration does not implement independent replay, deterministic
challenge/solution bundle manifests, actual CPU/memory accounting, or a proof
that the formal challenge expresses the intended human claim. It does not
modify Lean Comparator or replace its proof kernels.
