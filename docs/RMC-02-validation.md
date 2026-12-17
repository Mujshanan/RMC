# RMC-02 validation protocol

## Scope

RMC-02 certifies only finite, explicitly supplied probe data. It does not prove
that a candidate solver implements the intended continuum PDE outside those
probes. The caller is responsible for independently generating and evaluating
the probes and for supplying the expected operator coefficients.

## Numerical checks

1. **Input integrity:** unique probe identifiers, exact term-set agreement, and
   finite scalar values.
2. **Identifiability:** the probe matrix must have full column rank.
3. **Conditioning:** the matrix condition number must remain below the configured
   threshold.
4. **Span residual:** the observed derivative vector must be sufficiently close
   to the span of the declared operator-term columns.
5. **Coefficient agreement:** fitted shared coefficients must agree with the
   expected coefficients under explicit absolute and relative tolerances.
6. **Scalar obligations:** each declared initial-condition, boundary-condition,
   conservation, or other scalar check must satisfy its own tolerance.

## Required adversarial fixtures

- A full-rank, well-conditioned probe set with known coefficients.
- A rank-deficient probe set with duplicate/dependent term columns.
- A nearly collinear probe set that exceeds the condition-number threshold.
- A probe vector with a component outside the declared term span.
- A coefficient mismatch representing a sign or scale error.
- Initial-condition and boundary-condition mismatches.
- Duplicate identifiers, missing terms, and NaN/Inf inputs.

## Interpretation

A passing report means only that the supplied finite-probe and scalar checks
passed. It is not a rigorous error bound, a proof of conservation over the full
domain, a stability theorem, or a certification of a numerical discretization.
The reported least-squares coefficient standard errors are residual-based
diagnostics and must not be interpreted as formal confidence intervals.

Every solver repair invalidates the prior report and requires a fresh run with
the current solver hash, contract hash, configuration hash, probe-set hash, and
environment identity. Those evidence bindings will be implemented in a later
milestone rather than inferred from this in-memory report.
