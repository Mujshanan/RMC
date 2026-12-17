import pytest

from rmc.certificate import (
    CertificateEngine,
    CertificateInputError,
    ProbeSample,
    ScalarObligation,
    decompose_terms,
)


def samples_for_coefficients(a: float = 2.0, b: float = -1.0):
    return (
        ProbeSample("p1", 1.0, {"diffusion": 1.0, "reaction": 1.0}),
        ProbeSample("p2", 3.0, {"diffusion": 2.0, "reaction": 1.0}),
        ProbeSample("p3", 5.0, {"diffusion": 3.0, "reaction": 1.0}),
        ProbeSample("p4", 4.0, {"diffusion": 1.0, "reaction": -2.0}),
    )


def test_recovers_coefficients_from_multiple_probes() -> None:
    result = decompose_terms(samples_for_coefficients(), ("diffusion", "reaction"))
    assert result.rank == 2
    assert result.structurally_passed
    assert result.coefficients == pytest.approx((2.0, -1.0))
    assert result.relative_residual < 1e-12
    assert all(error is not None for error in result.coefficient_std_errors)


def test_rank_deficiency_is_rejected() -> None:
    samples = (
        ProbeSample("p1", 2.0, {"a": 1.0, "b": 2.0}),
        ProbeSample("p2", 4.0, {"a": 2.0, "b": 4.0}),
        ProbeSample("p3", 6.0, {"a": 3.0, "b": 6.0}),
    )
    result = decompose_terms(samples, ("a", "b"))
    assert result.rank == 1
    assert not result.structurally_passed
    assert "rank_deficient" in result.reasons


def test_residual_outside_term_span_is_rejected() -> None:
    samples = (
        ProbeSample("p1", 1.0, {"a": 1.0, "b": 0.0}),
        ProbeSample("p2", 2.0, {"a": 0.0, "b": 1.0}),
        ProbeSample("p3", 10.0, {"a": 1.0, "b": 1.0}),
    )
    result = decompose_terms(
        samples, ("a", "b"), max_relative_residual=1e-8
    )
    assert not result.structurally_passed
    assert "out_of_span" in result.reasons


def test_expected_coefficient_mismatch_fails_certificate() -> None:
    report = CertificateEngine().certify(
        samples_for_coefficients(),
        {"diffusion": 2.0, "reaction": 1.0},
    )
    assert report.complete
    assert not report.passed
    assert any(item.error_class == "coefficient_mismatch" for item in report.findings)


def test_initial_and_boundary_obligations_are_checked() -> None:
    report = CertificateEngine().certify(
        samples_for_coefficients(),
        {"diffusion": 2.0, "reaction": -1.0},
        obligations=(
            ScalarObligation(
                "initial_state", 1.0, 1.0, category="initial_condition"
            ),
            ScalarObligation(
                "left_boundary", 0.2, 0.0, category="boundary_condition"
            ),
        ),
    )
    assert not report.passed
    assert {item.error_class for item in report.findings} == {
        "boundary_condition_mismatch"
    }


def test_malformed_or_nonfinite_probe_fails_closed() -> None:
    with pytest.raises(CertificateInputError):
        decompose_terms(
            (ProbeSample("p1", float("nan"), {"a": 1.0}),),
            ("a",),
        )


def test_duplicate_probe_ids_are_rejected() -> None:
    samples = (
        ProbeSample("same", 1.0, {"a": 1.0}),
        ProbeSample("same", 2.0, {"a": 2.0}),
    )
    with pytest.raises(CertificateInputError):
        decompose_terms(samples, ("a",))

def test_ill_conditioned_probe_design_is_rejected() -> None:
    samples = (
        ProbeSample("p1", 1.0, {"a": 1.0, "b": 1.0}),
        ProbeSample("p2", 2.0, {"a": 2.0, "b": 2.0000000001}),
        ProbeSample("p3", 3.0, {"a": 3.0, "b": 3.0000000002}),
        ProbeSample("p4", 4.0, {"a": 4.0, "b": 4.0000000003}),
    )
    result = decompose_terms(
        samples, ("a", "b"), max_condition_number=1e6
    )
    assert not result.structurally_passed
    assert "ill_conditioned" in result.reasons
