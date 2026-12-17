# RMC — Reuse, Memory, Certificate

RMC is a small factory-head component for AI-generated scientific solvers. It stores repair outcomes, estimates repair success with a transparent Beta-Bernoulli model, and recommends **REPAIR** or **ABSTAIN**. It does not establish mathematical correctness and cannot override a certificate.

## Trust boundary

- The independent certificate engine measures solver conformance.
- RMC uses certificate findings and historical repair outcomes to prioritize repair attempts.
- Every repaired candidate must receive a fresh certificate.
- RMC never converts a failed or incomplete certificate into PASS.

RMC-01 is deterministic and has no ML or neural-network dependency. The SQLite evidence store is separate from model artifacts. A future CatBoost model is optional and must be benchmarked against this baseline before adoption.

## Install

```bash
python -m pip install -e ".[dev]"
pytest
ruff check .
```

## Minimal use

```python
from rmc import CertificateReport, Finding, RepairMemory, RepairPlanner

report = CertificateReport(
    complete=True,
    passed=False,
    findings=(Finding(
        error_class="wrong_sign",
        term="diffusion",
        suggested_actions=("flip_sign",),
    ),),
)
memory = RepairMemory(":memory:")
memory.record("wrong_sign", "flip_sign", success=True)
plan = RepairPlanner(memory, min_attempts=1).decide(report)
print(plan.decision)  # REPAIR
```

A report is data from the independent certificate engine, not a claim made by the LLM. In production, bind it to contract, solver, configuration, probe-set, and environment hashes in an external evidence ledger.

## Current scope

RMC-01 includes typed certificate findings, SQLite repair memory, Beta-Bernoulli estimates, deterministic repair planning, and tests. It does not yet implement PDE term decomposition, probe generation, boundary/conservation/stability certificates, live LLM integration, or formal proof.

## Roadmap

1. RMC-01 — deterministic core and Bayesian memory.
2. RMC-02 — certificate contracts and multi-probe decomposition.
3. RMC-03 — initial/boundary, conservation, and energy obligations.
4. RMC-04 — stability diagnostics and cost prediction.
5. RMC-05 — calibrated abstention and held-out evaluation.
6. RMC-06 — optional CatBoost comparison.
7. RMC-07 — LLM repair adapter and CAL/GATTS evidence integration.
