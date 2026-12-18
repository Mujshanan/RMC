# RMC-05: independent heat-equation benchmark

## Purpose

RMC-04 validates hash-bound evidence identity. RMC-05 tests whether an independent
verifier can reject a numerically incorrect solver even when the attacker
recomputes the payload digest.

## Benchmark contract

\[
u_t = \alpha u_{xx}, \quad x\in[0,1],\quad t\ge0
\]

with zero Dirichlet boundary values and initial condition
\(u(x,0)=\sin(\pi x)\). The reference method is explicit FTCS:

\[
u_i^{n+1}=u_i^n+r(u_{i-1}^n-2u_i^n+u_{i+1}^n),\quad
r=\alpha\Delta t/\Delta x^2.
\]

The declared stability gate is \(r\le1/2\). Rust must independently
recompute stability, initial condition, boundary condition, and every
interior discrete update residual from the supplied grid.

## Shared adversarial catalogue

The shared catalogue is `fixtures/heat/adversarial.json`. Python and Rust now
iterate the same nine catalogue entries, apply each declared mutation, recompute
the payload digest, and assert the expected rejection reason (or strict policy
rejection). The test suites therefore execute the catalogue rather than merely
checking its entry count.

| Case | Mutation | Expected rejection |
|---|---|---|
| wrong_sign | Reverse discrete diffusion update sign | Discrete PDE residual |
| wrong_scale | Scale solution values by 1.1 | Initial condition |
| bad_initial | Corrupt initial interior value | Initial condition |
| bad_boundary | Corrupt a boundary value | Boundary condition |
| unstable | Increase time step beyond FTCS limit | Stability |
| grid_spacing | Change `dx` without changing the declared domain | Grid consistency |
| wrong_diffusivity | Change the verifier-pinned diffusivity | Pinned policy |
| relaxed_tolerance | Increase the residual tolerance | Pinned policy |
| relaxed_stability | Increase the stability ceiling | Pinned policy |

## Cross-language contract

| Obligation | Python | Rust | Lean |
|---|---|---|---|
| Complete evidence | complete | incomplete_certificate | complete |
| Payload identity | canonical SHA-256 | canonical SHA-256 | payloadHashMatches |
| Artifact identity | four SHA-256 bindings | recomputed bindings | artifactBindingsMatch |
| Grid shape | dimensions and finite values | same | gridWellFormed |
| Stability | alpha*dt/dx^2 <= max_r | same | stabilityPasses |
| Initial condition | sine profile | sine profile | initialConditionPasses |
| Boundary condition | zero endpoints | zero endpoints | boundaryConditionPasses |
| Discrete residual | every FTCS update | every FTCS update | discreteResidualPasses |

Lean proves only the abstract Boolean acceptance contract. It does not prove
floating-point evaluation, source execution, or continuum PDE correctness.

## Trust boundary and acceptance

Python is the evidence producer; Rust is the independent numerical verifier;
Lean specifies the logical decision boundary. Hashes bind bytes but do not
prove correctness, provenance, or execution. The benchmark is finite-grid and
scheme-specific, not a continuum heat-equation proof.

Both Python and Rust enforce the one-million-stored-point resource cap. Required CI: Python tests, Rust tests, Lean kernel build, Ruff and formatting.
Do not integrate with CAL before independent numerical and security review.
