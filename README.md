# RMC — Reuse, Memory, Certificate

RMC is a factory-head component for AI-generated scientific solvers. It combines an independent, finite-probe certificate engine with repair memory and a conservative repair planner. It does not establish continuum correctness and cannot override a failed or incomplete certificate.

## Trust boundary

- The certificate engine evaluates supplied probe data, expected operator coefficients, and explicit scalar obligations.
- RMC uses certificate findings and historical repair outcomes to prioritize repair attempts.
- Every repaired candidate must receive a fresh, independent certificate.
- RMC never converts a failed or incomplete certificate into PASS.
- The finite-probe checks are diagnostics over declared probes and tolerances, not proofs of the PDE over its full domain.

## Install

```bash
python -m pip install -e ".[dev]"
pytest
ruff check .
```

## Multi-probe certificate example

```python
from rmc import CertificateEngine, ProbeSample, ScalarObligation

probes = (
    ProbeSample("p1", 1.0, {"diffusion": 1.0, "reaction": 1.0}),
    ProbeSample("p2", 3.0, {"diffusion": 2.0, "reaction": 1.0}),
    ProbeSample("p3", 5.0, {"diffusion": 3.0, "reaction": 1.0}),
    ProbeSample("p4", 4.0, {"diffusion": 1.0, "reaction": -2.0}),
)
report = CertificateEngine().certify(
    probes,
    {"diffusion": 2.0, "reaction": -1.0},
    obligations=(
        ScalarObligation(
            "initial_state", 0.0, 0.0, category="initial_condition"
        ),
    ),
)
print(report.passed)
```

The decomposition checks rank, condition number, residual outside the declared term span, and agreement with expected coefficients. Residual-based coefficient standard errors are descriptive diagnostics, not rigorous confidence intervals. Scalar obligations can represent initial conditions, boundary conditions, conservation checks, or other explicitly supplied pointwise requirements.

## Repair planning

```python
from rmc import RepairMemory, RepairPlanner

memory = RepairMemory("rmc.sqlite")
plan = RepairPlanner(memory).decide(report.as_repair_report())
print(plan.decision)
```

Unknown repair mappings and insufficient history lead to ABSTAIN. The planner's ACCEPT means only that the supplied certificate report passed; downstream CAL admission remains separate.

## Current scope

- RMC-01: SQLite repair memory, Beta-Bernoulli estimates, deterministic repair planning.
- RMC-02: multi-probe least-squares decomposition, rank and conditioning checks, residual diagnostics, expected-coefficient checks, and scalar obligations.
- Not yet implemented: automatic probe generation, rigorous continuum bounds, full conservation/energy identities, spectral and long-horizon stability analysis, calibrated cost prediction, live LLM integration, Lean proofs, or Rust runtime.

## Roadmap

1. RMC-01 — deterministic core and Bayesian repair memory.
2. RMC-02 — independent finite-probe certificate engine.
3. RMC-03 — structured initial/boundary and conservation/energy obligations.
4. RMC-04 — stability diagnostics and cost prediction.
5. RMC-05 — calibrated abstention and held-out evaluation.
6. RMC-06 — optional CatBoost comparison.
7. RMC-07 — Lean/Rust bridge evaluation and CAL/GATTS evidence integration.
