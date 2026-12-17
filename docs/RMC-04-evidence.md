# RMC-04: hash-bound cross-language evidence

## Payload contract

Schema version 1 binds each certificate to five exact byte artifacts:

- solver source
- equation/physics contract
- solver configuration
- probe-set definition
- execution environment identity

Each artifact is represented by a lowercase SHA-256 digest. The payload also
contains probe-design diagnostics, fitted and expected operator coefficients,
residual/tolerance values, explicit scalar obligations, and a completeness
flag. All floating-point quantities are decimal strings; JSON numeric values
are restricted to integers. This avoids cross-language floating-number
serialization differences in the payload digest.

## Canonical digest

The self-digest is SHA-256 over the UTF-8 canonical JSON representation of the
payload with the `payload_sha256` member omitted. Canonicalization sorts object
keys, uses compact separators, preserves array order, emits UTF-8 strings
without ASCII escaping, and rejects floating-point JSON numbers. The same
shared fixtures are consumed by Python and Rust tests.

## Verification boundary

Python creates the payload from its certificate report and exact artifact
bytes. Rust independently:
- parses the strict schema;
- recomputes the payload digest;
- recomputes all five artifact hashes from caller-supplied exact bytes and compares them to the payload;
- checks probe count, term count, rank, and conditioning;
- checks residual thresholds;
- recomputes coefficient agreement;
- recomputes each scalar obligation;
- returns ACCEPT only when every check passes.

A malformed payload or digest mismatch is rejected as an error. A well-formed
but failed certificate returns ABSTAIN with explicit reasons.

## Limitations

This binds evidence to artifact identities; it does not fetch or inspect the
artifacts themselves. The caller must preserve and make available the exact
bytes corresponding to each digest. A digest proves identity, not correctness.
The certificate remains a finite-probe diagnostic, not a continuum PDE proof,
stability theorem, or guarantee that probes were honestly generated.

The next stage should verify artifact availability, add a signed execution
attestation if provenance is required, and connect the evidence payload to
Lean's formal contract and CAL/GATTS admission policy.
