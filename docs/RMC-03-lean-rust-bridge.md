# RMC-03: Lean/Rust certificate-gate pilot

## What is formalized

Lean defines six Boolean facts required for certificate acceptance:

1. The certificate is complete.
2. The probe design has full column rank.
3. The probe design is sufficiently well-conditioned.
4. The observed derivative residual is within tolerance.
5. Fitted coefficients match the declared expected coefficients.
6. All supplied scalar obligations pass.

Lean proves that the abstract decision function returns ACCEPT if and only if
all six facts are true, and that an incomplete certificate cannot be accepted.

## Runtime implementation

The Rust crate implements the same six-field predicate and returns ACCEPT only
when every field is true. Its tests check the all-true case and each
single-gate-failure case.

## Important limitation

This pilot verifies the logical gate contract, not the numerical calculations
that produce its inputs. Rust currently consumes Boolean facts; it does not
recompute the Python least-squares decomposition or independently validate
the underlying probe samples. Therefore this is not yet an end-to-end
proof that the production Python certificate engine conforms to Lean.

The next assurance step is to define a versioned, hash-bound certificate
payload, add cross-language conformance fixtures, and independently validate
the numerical evidence at the Rust boundary before treating the runtime as a
trusted verifier.

## Acceptance criteria

- Lean kernel successfully checks the theorem library.
- Rust tests establish that every single false gate forces ABSTAIN.
- Both implementations use the same field names and acceptance predicate.
- Python remains the numerical research implementation.
- No RMC or ML component can turn a failed gate into ACCEPT.
