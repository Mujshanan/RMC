"""Independent, deterministic PDE certificate diagnostics.

This module checks sampled operator-term decompositions and scalar obligations.
It is not a proof of continuum correctness: its conclusions are limited to the
supplied probes, expected coefficients, tolerances, and obligations.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import isfinite

import numpy as np

from .planner import CertificateReport, Finding


class CertificateInputError(ValueError):
    """Raised when certificate inputs are malformed or non-finite."""


@dataclass(frozen=True, slots=True)
class ProbeSample:
    """One independently evaluated probe of the candidate PDE operator."""

    probe_id: str
    observed_derivative: float
    term_values: Mapping[str, float]


@dataclass(frozen=True, slots=True)
class DecompositionResult:
    term_names: tuple[str, ...]
    probe_count: int
    coefficients: tuple[float, ...]
    rank: int
    condition_number: float
    residual_norm: float
    relative_residual: float
    coefficient_std_errors: tuple[float | None, ...]
    structurally_passed: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ScalarObligation:
    """A pointwise initial, boundary, conservation, or other scalar obligation."""

    name: str
    observed: float
    expected: float
    category: str = "general"
    absolute_tolerance: float = 1e-8
    relative_tolerance: float = 1e-6

    def __post_init__(self) -> None:
        if not self.name.strip() or not self.category.strip():
            raise CertificateInputError("obligation name and category must be non-empty")
        if not all(
            isfinite(value)
            for value in (
                self.observed,
                self.expected,
                self.absolute_tolerance,
                self.relative_tolerance,
            )
        ):
            raise CertificateInputError("obligation values and tolerances must be finite")
        if self.absolute_tolerance < 0 or self.relative_tolerance < 0:
            raise CertificateInputError("obligation tolerances must be non-negative")

    @property
    def passed(self) -> bool:
        error = abs(self.observed - self.expected)
        allowed = self.absolute_tolerance + self.relative_tolerance * abs(self.expected)
        return error <= allowed


@dataclass(frozen=True, slots=True)
class PDECertificateReport:
    complete: bool
    passed: bool
    decomposition: DecompositionResult
    obligations: tuple[ScalarObligation, ...]
    findings: tuple[Finding, ...]

    def as_repair_report(self) -> CertificateReport:
        """Adapt findings for RMC planning; no repair action is trusted by default."""
        return CertificateReport(
            complete=self.complete,
            passed=self.passed,
            findings=self.findings,
        )


def decompose_terms(
    samples: Sequence[ProbeSample],
    term_names: Sequence[str],
    *,
    max_condition_number: float = 1e10,
    max_relative_residual: float = 1e-6,
    rcond: float | None = None,
) -> DecompositionResult:
    """Fit shared term coefficients across probes and diagnose identifiability.

    The reported standard errors are residual-based least-squares diagnostics,
    not rigorous confidence intervals or mathematical error bounds.
    """
    names = tuple(term_names)
    if not names or any(not name.strip() for name in names):
        raise CertificateInputError("term_names must contain non-empty names")
    if len(set(names)) != len(names):
        raise CertificateInputError("term_names must be unique")
    if not samples:
        raise CertificateInputError("at least one probe sample is required")
    if max_condition_number <= 1 or not isfinite(max_condition_number):
        raise CertificateInputError("max_condition_number must be finite and greater than one")
    if max_relative_residual < 0 or not isfinite(max_relative_residual):
        raise CertificateInputError("max_relative_residual must be finite and non-negative")

    probe_ids = [sample.probe_id for sample in samples]
    if any(not probe_id.strip() for probe_id in probe_ids) or len(set(probe_ids)) != len(
        probe_ids
    ):
        raise CertificateInputError("probe identifiers must be non-empty and unique")

    rows: list[list[float]] = []
    observations: list[float] = []
    for sample in samples:
        if set(sample.term_values) != set(names):
            raise CertificateInputError(
                f"probe {sample.probe_id!r} must provide exactly the declared terms"
            )
        row = [float(sample.term_values[name]) for name in names]
        observed = float(sample.observed_derivative)
        if not all(isfinite(value) for value in (*row, observed)):
            raise CertificateInputError("probe values must all be finite")
        rows.append(row)
        observations.append(observed)

    matrix = np.asarray(rows, dtype=float)
    vector = np.asarray(observations, dtype=float)
    coefficients_array, _, rank, singular_values = np.linalg.lstsq(
        matrix, vector, rcond=rcond
    )
    fitted = matrix @ coefficients_array
    residual_norm = float(np.linalg.norm(vector - fitted))
    scale = max(
        float(np.linalg.norm(vector)),
        float(np.linalg.norm(fitted)),
        float(np.finfo(float).tiny),
    )
    relative_residual = residual_norm / scale

    if rank < len(names) or len(singular_values) < len(names) or singular_values[-1] <= 0:
        condition_number = float("inf")
    else:
        condition_number = float(singular_values[0] / singular_values[-1])

    reasons: list[str] = []
    if rank < len(names):
        reasons.append("rank_deficient")
    if condition_number > max_condition_number:
        reasons.append("ill_conditioned")
    if relative_residual > max_relative_residual:
        reasons.append("out_of_span")

    if rank == len(names) and len(samples) > rank:
        degrees_of_freedom = len(samples) - rank
        residual_variance = residual_norm**2 / degrees_of_freedom
        covariance = residual_variance * np.linalg.pinv(matrix.T @ matrix)
        standard_errors: tuple[float | None, ...] = tuple(
            float(np.sqrt(max(covariance[index, index], 0.0)))
            for index in range(len(names))
        )
    else:
        standard_errors = tuple(None for _ in names)

    return DecompositionResult(
        term_names=names,
        probe_count=len(samples),
        coefficients=tuple(float(value) for value in coefficients_array),
        rank=int(rank),
        condition_number=condition_number,
        residual_norm=residual_norm,
        relative_residual=relative_residual,
        coefficient_std_errors=standard_errors,
        structurally_passed=not reasons,
        reasons=tuple(reasons),
    )


class CertificateEngine:
    """Certify finite-probe operator structure and declared scalar obligations."""

    def __init__(
        self,
        *,
        max_condition_number: float = 1e10,
        max_relative_residual: float = 1e-6,
        coefficient_absolute_tolerance: float = 1e-8,
        coefficient_relative_tolerance: float = 1e-6,
    ) -> None:
        thresholds = (
            max_condition_number,
            max_relative_residual,
            coefficient_absolute_tolerance,
            coefficient_relative_tolerance,
        )
        if not all(isfinite(value) for value in thresholds):
            raise CertificateInputError("certificate thresholds must be finite")
        if max_condition_number <= 1 or min(
            max_relative_residual,
            coefficient_absolute_tolerance,
            coefficient_relative_tolerance,
        ) < 0:
            raise CertificateInputError("invalid certificate thresholds")
        self.max_condition_number = max_condition_number
        self.max_relative_residual = max_relative_residual
        self.coefficient_absolute_tolerance = coefficient_absolute_tolerance
        self.coefficient_relative_tolerance = coefficient_relative_tolerance

    def certify(
        self,
        samples: Sequence[ProbeSample],
        expected_coefficients: Mapping[str, float],
        *,
        obligations: Sequence[ScalarObligation] = (),
    ) -> PDECertificateReport:
        if not expected_coefficients:
            raise CertificateInputError("expected_coefficients must not be empty")
        if any(
            not name.strip() or not isfinite(float(value))
            for name, value in expected_coefficients.items()
        ):
            raise CertificateInputError("expected coefficient names and values must be valid")

        names = tuple(expected_coefficients)
        decomposition = decompose_terms(
            samples,
            names,
            max_condition_number=self.max_condition_number,
            max_relative_residual=self.max_relative_residual,
        )
        findings: list[Finding] = []

        for reason in decomposition.reasons:
            findings.append(
                Finding(error_class=reason, term="operator", severity="high")
            )

        for name, observed in zip(names, decomposition.coefficients, strict=True):
            expected = float(expected_coefficients[name])
            allowed = self.coefficient_absolute_tolerance + (
                self.coefficient_relative_tolerance * abs(expected)
            )
            if abs(observed - expected) > allowed:
                findings.append(
                    Finding(
                        error_class="coefficient_mismatch",
                        term=name,
                        severity="high",
                    )
                )

        checked_obligations = tuple(obligations)
        for obligation in checked_obligations:
            if not obligation.passed:
                findings.append(
                    Finding(
                        error_class=f"{obligation.category}_mismatch",
                        term=obligation.name,
                        severity="high",
                    )
                )

        return PDECertificateReport(
            complete=True,
            passed=not findings,
            decomposition=decomposition,
            obligations=checked_obligations,
            findings=tuple(findings),
        )
