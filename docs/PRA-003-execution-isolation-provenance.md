# PRA-003 — Execution Isolation and Evidence Provenance

Status: implementation draft; isolated from the PRA-002 baseline.

## Implemented

- Linux/POSIX process-session isolation for each Lean invocation.
- Wall-clock timeout kills the complete process group, including Lake descendants.
- Child rlimits: CPU time, virtual address space, output file size, and open descriptors.
- Compiler output is file-backed and capped; only a bounded prefix is parsed.
- Lean version is checked against `lean-toolchain`; evidence records compiler executable hash where resolvable, toolchain and Lake manifest hashes.
- Canonical JSON evidence binds runner hash, fixture catalogue, theorem source hashes, stdout/stderr hashes, toolchain identity, resource limits, repository/commit/run metadata and verdicts.
- Separate verifier checks canonical digest, schema, case catalogue, source hashes and required metadata.
- CI signs the evidence artifact using GitHub OIDC artifact attestations and verifies the attestation with GitHub CLI.

## Trust limits

A self-contained SHA-256 digest is not authenticity: an attacker can rewrite the document and recompute it. GitHub's signed artifact attestation provides provenance only when verified against the expected repository/workflow identity. The independent verifier checks evidence integrity, not the Lean kernel or compiler's correctness.

POSIX rlimits and process groups are defense-in-depth, not a complete hostile multi-tenant sandbox. Windows Job Objects, network-disabled OCI/VM execution, independent replay and separately trusted toolchain distribution remain deferred. This branch deliberately rejects non-POSIX hosts rather than silently weakening isolation.

## Exit criteria

- PRA-001 ten-case expected verdicts preserved.
- PRA-002 adversarial tests pass.
- PRA-003 tests verify timeout termination and evidence tamper detection.
- Evidence verifier accepts generated output.
- GitHub artifact attestation is produced and verifiable.
- Existing Python, Rust and Lean checks remain green.
