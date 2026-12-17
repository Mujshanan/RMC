from rmc import (
    CertificateReport,
    Decision,
    Finding,
    RepairMemory,
    RepairPlanner,
)


def test_accept_requires_complete_pass_without_findings() -> None:
    with RepairMemory() as memory:
        planner = RepairPlanner(memory)
        assert planner.decide(CertificateReport(True, True)).decision is Decision.ACCEPT
        assert planner.decide(CertificateReport(False, True)).decision is Decision.ABSTAIN


def test_unknown_repair_mapping_abstains() -> None:
    report = CertificateReport(
        complete=True,
        passed=False,
        findings=(Finding("wrong_sign", "diffusion", suggested_actions=("flip_sign",)),),
    )
    with RepairMemory() as memory:
        plan = RepairPlanner(memory).decide(report)
    assert plan.decision is Decision.ABSTAIN


def test_supported_repair_is_recommended() -> None:
    with RepairMemory() as memory:
        for success in (True, True, True, False):
            memory.record("wrong_sign", "flip_sign", success=success)
        report = CertificateReport(
            complete=True,
            passed=False,
            findings=(
                Finding(
                    "wrong_sign",
                    "diffusion",
                    severity="high",
                    suggested_actions=("flip_sign",),
                ),
            ),
        )
        plan = RepairPlanner(memory).decide(report)
    assert plan.decision is Decision.REPAIR
    assert plan.items[0].action == "flip_sign"
    assert plan.items[0].attempts == 4


def test_multiple_findings_abstain_when_one_is_unknown() -> None:
    with RepairMemory() as memory:
        for _ in range(4):
            memory.record("wrong_sign", "flip_sign", success=True)
        report = CertificateReport(
            complete=True,
            passed=False,
            findings=(
                Finding("wrong_sign", "diffusion", suggested_actions=("flip_sign",)),
                Finding("unknown", "source", suggested_actions=("rewrite",)),
            ),
        )
        assert RepairPlanner(memory).decide(report).decision is Decision.ABSTAIN
