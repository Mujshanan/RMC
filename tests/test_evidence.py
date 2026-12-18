import json
from pathlib import Path

import pytest

from rmc.certificate import CertificateEngine, ProbeSample, ScalarObligation
from rmc.evidence import (
    EvidencePayloadError,
    build_evidence_payload,
    serialize_evidence_payload,
    verify_evidence_payload,
)

FIXTURES = Path(__file__).parents[1] / "fixtures" / "certificate"
ARTIFACTS = {
    "solver": b"solver source v1",
    "contract": b"equation contract v1",
    "config": b"solver config v1",
    "probe_set": b"probe set v1",
    "environment": b"python numpy environment v1",
}


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_shared_passing_fixture_is_accepted() -> None:
    result = verify_evidence_payload(fixture("pass.json"), ARTIFACTS)
    assert result.accepted
    assert result.payload_sha256 == (
        "98fdd5648f2cadf979db708dc1df69c948e7bcdb80b968b9b06e2f23737bca24"
    )


def test_shared_coefficient_failure_fixture_abstains() -> None:
    result = verify_evidence_payload(fixture("fail_coefficient.json"), ARTIFACTS)
    assert not result.accepted
    assert "coefficient_mismatch:reaction" in result.reasons


def test_tampered_payload_is_rejected() -> None:
    payload = json.loads(fixture("pass.json"))
    payload["decomposition"]["relative_residual"] = "0.1"
    with pytest.raises(EvidencePayloadError, match="payload_sha256 mismatch"):
        verify_evidence_payload(payload, ARTIFACTS)


def test_floating_json_number_is_rejected() -> None:
    payload = json.loads(fixture("pass.json"))
    payload["probe_design"]["probe_count"] = 4.0
    with pytest.raises(EvidencePayloadError, match="floating-point"):
        verify_evidence_payload(payload, ARTIFACTS)


def test_builder_binds_exact_artifact_bytes_and_round_trips() -> None:
    samples = (
        ProbeSample("p1", 1.0, {"diffusion": 1.0, "reaction": 1.0}),
        ProbeSample("p2", 3.0, {"diffusion": 2.0, "reaction": 1.0}),
        ProbeSample("p3", 5.0, {"diffusion": 3.0, "reaction": 1.0}),
        ProbeSample("p4", 4.0, {"diffusion": 1.0, "reaction": -2.0}),
    )
    report = CertificateEngine().certify(
        samples,
        {"diffusion": 2.0, "reaction": -1.0},
        obligations=(ScalarObligation("initial", 0.0, 0.0, category="initial"),),
    )
    payload = build_evidence_payload(
        report,
        {"diffusion": 2.0, "reaction": -1.0},
        ARTIFACTS,
    )
    serialized = serialize_evidence_payload(payload)
    assert verify_evidence_payload(serialized, ARTIFACTS).accepted
    assert payload["probe_design"]["probe_count"] == 4
    assert payload["bindings"]["solver_sha256"] != payload["bindings"]["contract_sha256"]


def test_missing_artifact_binding_is_rejected() -> None:
    samples = (
        ProbeSample("p1", 1.0, {"a": 1.0}),
        ProbeSample("p2", 2.0, {"a": 2.0}),
    )
    report = CertificateEngine().certify(samples, {"a": 1.0})
    with pytest.raises(EvidencePayloadError, match="artifact_bytes"):
        build_evidence_payload(report, {"a": 1.0}, {"solver": b"only one"})

def test_wrong_artifact_bytes_abstain() -> None:
    result = verify_evidence_payload(
        fixture("pass.json"),
        {**ARTIFACTS, "solver": b"changed solver bytes"},
    )
    assert not result.accepted
    assert "artifact_binding_mismatch:solver" in result.reasons

def test_duplicate_json_keys_are_rejected() -> None:
    raw = '{"schema_version":1,"schema_version":1}'
    with pytest.raises(EvidencePayloadError, match="duplicate JSON key"):
        verify_evidence_payload(raw, ARTIFACTS)
