# RMC — Reuse, Memory, Certificate

RMC is a factory-head component for AI-generated scientific solvers. It combines an independent finite-probe certificate engine with repair memory and conservative repair planning. It does not establish continuum correctness.

## Trust boundary

- Python computes the finite-probe decomposition and creates a versioned evidence payload.
- The payload binds solver, equation contract, configuration, probe-set, and environment bytes by SHA-256.
- Python and Rust reject duplicate JSON object keys before canonicalization.
- Rust receives the payload and the exact five artifact byte sequences, recomputes their hashes, recomputes the payload digest, and independently checks the numerical acceptance gates.
- Lean specifies the logical acceptance contract, including payload-digest and artifact-binding gates.
- RMC repair memory prioritizes repairs; it cannot override a failed or incomplete certificate.
- Every repaired candidate requires a fresh certificate and new evidence payload.

## Install and test

```bash
python -m pip install -e ".[dev]"
pytest
ruff check .
cargo test --manifest-path rust/Cargo.toml
lake build
```

## Lean performance profiling

RMC records a non-blocking performance artifact in the `formal-and-runtime`
workflow. It includes the Lean version, `lake build` wall/resource measurements,
and Lean's built-in elaboration profiler output for `RMC/CertificateGate.lean`.
Download the `rmc-lean-performance` artifact from the corresponding Actions run.

The measurements are diagnostic, not acceptance gates: shared-runner wall time
and peak memory are noisy, and the current Lean specification is small. Keep
proof correctness and kernel checking mandatory; do not weaken proofs to meet
a timing target. The current `leanprof` compatibility matrix lists Lean through
4.35, while RMC is pinned to Lean 4.37.0, so RMC does not install `leanprof`
until that version is supported and verified.

For a local profile:

```bash
/usr/bin/time -v lake build
lake env lean -Dtrace.profiler=true -Dtrace.profiler.threshold=0 RMC/CertificateGate.lean
```

See [the profiling decision and interpretation](docs/RMC-04-performance.md).

## Python certificate and evidence API

```python
from rmc import (
    CertificateEngine,
    ProbeSample,
    ScalarObligation,
    build_evidence_payload,
    serialize_evidence_payload,
    verify_evidence_payload,
)

samples = (
    ProbeSample("p1", 1.0, {"diffusion": 1.0, "reaction": 1.0}),
    ProbeSample("p2", 3.0, {"diffusion": 2.0, "reaction": 1.0}),
    ProbeSample("p3", 5.0, {"diffusion": 3.0, "reaction": 1.0}),
    ProbeSample("p4", 4.0, {"diffusion": 1.0, "reaction": -2.0}),
)
report = CertificateEngine().certify(
    samples,
    {"diffusion": 2.0, "reaction": -1.0},
    obligations=(ScalarObligation("initial_state", 0.0, 0.0, "initial_condition"),),
)

artifacts = {
    "solver": b"...exact solver source bytes...",
    "contract": b"...exact equation contract bytes...",
    "config": b"...exact configuration bytes...",
    "probe_set": b"...exact probe-set bytes...",
    "environment": b"...exact environment identity bytes...",
}
payload = build_evidence_payload(
    report, {"diffusion": 2.0, "reaction": -1.0}, artifacts
)
wire_json = serialize_evidence_payload(payload)
verification = verify_evidence_payload(wire_json, artifacts)
print(verification.accepted, verification.reasons)
```

All floating-point quantities in the wire format are decimal strings; JSON
numbers are integers only. The payload digest is SHA-256 over compact,
UTF-8, recursively key-sorted JSON with the `payload_sha256` member omitted.

## Current scope and limitations

RMC-01 provides SQLite repair memory and deterministic ACCEPT/REPAIR/ABSTAIN planning.
RMC-02 provides multi-probe least-squares diagnostics and explicit scalar obligations.
RMC-03 formalizes the gate in Lean and provides a Rust runtime gate.
RMC-04 adds the hash-bound payload and a Rust verifier that independently checks
the same payload and artifact bytes.
RMC-05 adds a finite-grid heat-equation benchmark with independent Rust numerical
recomputation, a Lean eight-gate contract, a golden cross-language reference
payload, and nine executable shared adversarial cases. Shared canonical-JSON and decimal-string fixtures exercise Unicode escaping, integer boundaries, negative-zero handling, overflow, and strict numeric-text grammar in both Python and Rust.

A hash proves identity, not correctness. The caller must supply the exact
artifact bytes and trustworthy probe-generation process. The certificate
remains a finite-probe diagnostic, not a continuum PDE proof, stability
theorem, or guarantee that probes were honestly generated.
