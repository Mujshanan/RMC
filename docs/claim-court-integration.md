# Claim Court integration — PRA-003 and Lean Comparator

Status: P1c exact-byte binding implemented for the three-case Comparator pilot; P1b source-run selection is explicit; end-to-end admission validation pending.

## Data flow

1. pra-comparator runs the positive, axiom-injection, and statement-mismatch
   configurations.
2. scripts/create_comparator_binding.py verifies that each report's embedded
   configuration matches its checked-out JSON config, then hashes the exact
   challenge module, all three solution modules, all three config files, Lake
   manifest, Lean toolchain declaration, and raw report bytes.
3. The four-member report/binding archive is attested by the Comparator
   workflow.
4. pra-isolated-provenance emits and attests canonical PRA-003 evidence.
5. pra-admission requires explicit source run IDs. Its run-policy validator
   checks repository, workflow path, exact commit, branch, event, completion,
   and successful conclusion before downloading artifacts.
6. Claim Court validates archive membership, report semantics, exact-byte
   binding, PRA evidence, both artifact attestations, and the six-condition
   admission policy.

A shared Git commit is not treated as exact claim binding. The manifest is
inside the attested Comparator archive, and the verifier recomputes its
contents from the checked-out source and raw report bytes.

## Binding manifest

Schema: claim-court-comparator-binding/v1.

Bound fields:
- repository and exact commit;
- challenge module name and SHA-256;
- each of the positive, axiom-injection, and statement-mismatch solution
  module names and SHA-256 digests;
- each Comparator configuration file and SHA-256 digest;
- Lake manifest and Lean toolchain declaration hashes;
- per-case exact invocation vectors;
- raw SHA-256 digests of all three Comparator report JSON files.

The archive must contain exactly the three report files and the binding
manifest. Duplicate, missing, extra, oversized, or malformed members fail
closed. Config/report disagreement, statement substitution, stale report
bytes, modified solution variants, changed toolchain declaration, or a
different repository/commit causes C2 to fail.

Current limitation: this binds the pilot's direct challenge and solution
modules, not a general transitive source/import closure or arbitrary project
bundle. That broader manifest remains future work.

## Six acceptance conditions

| Condition | Current status | Reason |
|---|---|---|
| C1 Trusted formal definition | VALID after module/path check | Configured challenge module exists in the pinned checkout. This does not establish that the formal statement captures the intended human claim. |
| C2 Exact claim identity | VALID only when manifest recomputation matches | Challenge, all solution variants, configs, toolchain, invocations and reports are bound. |
| C3 Evidence integrity and attestation | VALID only after CI verification | PRA semantic validation plus two pinned artifact attestations and explicit source-run identity checks. |
| C4 Authoritative Comparator | VALID after report validation | Positive case and all six paranoid checkers; attack controls rejected at expected stages. |
| C5 Independent replay | NOT_RUN | A separate replay workflow is not yet implemented. |
| C6 Resource-bound compliance | INCOMPLETE | Declared wall/CPU/memory bounds exist; actual CPU and peak-memory measurements are missing. |

## Current verdict policy

- Positive Comparator acceptance is necessary, not sufficient, for PROVED.
- Axiom injection and statement substitution are REJECT_FAIL candidate outcomes.
  Neither is a mathematical counterexample, so neither yields REFUTED.
- Even with C2 valid, current admission remains UNKNOWN because C5 and C6 are
  incomplete.
- PROVED requires all six conditions to be VALID and authoritative proof
  acceptance. REFUTED requires an independently checked counterexample or
  proof of the negation.

## Explicit non-claims

This integration does not yet implement independent replay, actual CPU/memory
accounting, or a proof that the formal challenge expresses the intended human
claim. It does not modify Lean Comparator or replace its proof kernels.
