"""Deterministic repair planning from independent certificate findings."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .memory import RepairMemory


class Decision(StrEnum):
    ACCEPT = "ACCEPT"
    REPAIR = "REPAIR"
    ABSTAIN = "ABSTAIN"


@dataclass(frozen=True, slots=True)
class Finding:
    error_class: str
    term: str
    severity: str = "medium"
    suggested_actions: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CertificateReport:
    """Structured output supplied by an independent certificate engine."""

    complete: bool
    passed: bool
    findings: tuple[Finding, ...] = ()


@dataclass(frozen=True, slots=True)
class RepairItem:
    term: str
    error_class: str
    action: str
    estimated_success: float
    attempts: int


@dataclass(frozen=True, slots=True)
class RepairPlan:
    decision: Decision
    items: tuple[RepairItem, ...]
    reason: str


class RepairPlanner:
    """Recommend repairs; never certify a solver.

    Unknown or weakly supported repair mappings lead to ABSTAIN rather than
    speculative edits. ACCEPT means only that the supplied certificate report
    is complete and passed; downstream CAL admission remains separate.
    """

    def __init__(
        self,
        memory: RepairMemory,
        *,
        min_attempts: int = 3,
        min_success_probability: float = 0.60,
        max_findings: int = 3,
    ) -> None:
        if min_attempts < 0 or max_findings < 1:
            raise ValueError("min_attempts must be >= 0 and max_findings >= 1")
        if not 0.0 <= min_success_probability <= 1.0:
            raise ValueError("min_success_probability must be between 0 and 1")
        self.memory = memory
        self.min_attempts = min_attempts
        self.min_success_probability = min_success_probability
        self.max_findings = max_findings

    def decide(self, report: CertificateReport) -> RepairPlan:
        if not report.complete:
            return RepairPlan(Decision.ABSTAIN, (), "certificate is incomplete")
        if not report.findings:
            if report.passed:
                return RepairPlan(
                    Decision.ACCEPT, (), "complete independent certificate reports pass"
                )
            return RepairPlan(
                Decision.ABSTAIN, (), "certificate failed without actionable findings"
            )
        if report.passed:
            return RepairPlan(
                Decision.ABSTAIN, (), "inconsistent report: passed certificate contains findings"
            )
        if len(report.findings) > self.max_findings:
            return RepairPlan(
                Decision.ABSTAIN, (), "finding count exceeds configured repair limit"
            )

        items: list[RepairItem] = []
        for finding in report.findings:
            if not finding.suggested_actions:
                return RepairPlan(
                    Decision.ABSTAIN, (), f"no constrained repair actions for {finding.error_class}"
                )
            action, estimate = self.memory.best_action(
                finding.error_class, finding.suggested_actions
            )
            if estimate.attempts < self.min_attempts:
                return RepairPlan(
                    Decision.ABSTAIN,
                    (),
                    f"insufficient repair history for {finding.error_class}:{action}",
                )
            if estimate.probability < self.min_success_probability:
                return RepairPlan(
                    Decision.ABSTAIN,
                    (),
                    f"estimated repair success below threshold for {finding.error_class}:{action}",
                )
            items.append(
                RepairItem(
                    term=finding.term,
                    error_class=finding.error_class,
                    action=action,
                    estimated_success=estimate.probability,
                    attempts=estimate.attempts,
                )
            )

        return RepairPlan(
            Decision.REPAIR, tuple(items), "all findings have supported repair actions"
        )
