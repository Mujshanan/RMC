# ruff: noqa: E501, E701, E702
import hashlib
import json
import math
from pathlib import Path

import pytest

from rmc.heat_equation import (
    build_heat_payload,
    canonical,
    _strict_integer,
    _unique_object,
    _parse_decimal,
    solve_heat_equation,
    verify_heat_payload,
)

FIX = Path(__file__).parents[1] / "fixtures" / "heat"
ART = {
    "solver": b"rmc heat solver fixture v1",
    "contract": b"u_t = alpha u_xx; x in [0,1]; zero Dirichlet; sin(pi*x) initial",
    "config": b"nx=4;nt=4;alpha=0.1;dx=0.25;dt=0.05",
    "environment": b"python=3.11;rust=stable;benchmark=ftcs-v1",
}


def resign(payload):
    unsigned = {k: v for k, v in payload.items() if k != "payload_sha256"}
    payload["payload_sha256"] = hashlib.sha256(canonical(unsigned).encode()).hexdigest()


def apply_mutation(payload, mutation):
    if mutation == "reverse_diffusion_update":
        for row in payload["solution"][1:]:
            for i in range(1, 4):
                row[i] = format(-float(row[i]), ".17g")
    elif mutation == "scale_solution_by_1_1":
        for row in payload["solution"]:
            for i in range(1, 4):
                row[i] = format(1.1 * float(row[i]), ".17g")
    elif mutation == "corrupt_initial_interior_value":
        payload["solution"][0][2] = "0.5"
    elif mutation == "corrupt_boundary_value":
        payload["solution"][2][0] = "0.01"
    elif mutation == "increase_dt_above_ftcs_limit":
        payload["physics"]["dt"] = "1"
    elif mutation == "change_dx_without_changing_domain":
        payload["physics"]["dx"] = "0.3"
    elif mutation == "change_alpha_from_pinned_policy":
        payload["physics"]["alpha"] = "0.2"
    elif mutation == "increase_residual_tolerance":
        payload["physics"]["residual_tolerance"] = "1"
    elif mutation == "increase_stability_limit":
        payload["physics"]["max_stability_number"] = "2"
    else:
        raise AssertionError(f"unrecognized catalogue mutation: {mutation}")


def test_reference_solution_passes():
    payload = build_heat_payload(solve_heat_equation(), ART)
    assert verify_heat_payload(payload, ART) == (True, ())


def test_shared_golden_payload_is_byte_canonical_and_accepted():
    raw = (FIX / "reference_payload.json").read_text()
    reference = json.loads(raw)
    produced = build_heat_payload(solve_heat_equation(), ART)
    assert canonical(reference) == canonical(produced)
    assert reference["payload_sha256"] == produced["payload_sha256"]
    assert verify_heat_payload(reference, ART) == (True, ())


def test_every_shared_adversarial_case_is_executed():
    catalogue = json.loads((FIX / "adversarial.json").read_text())
    assert catalogue["schema_version"] == 1
    assert len(catalogue["cases"]) == 9

    for case in catalogue["cases"]:
        payload = build_heat_payload(solve_heat_equation(), ART)
        apply_mutation(payload, case["mutation"])
        resign(payload)

        if case["expected_reason"] == "policy_rejection":
            with pytest.raises(ValueError, match="verifier-pinned heat policy"):
                verify_heat_payload(payload, ART)
        else:
            accepted, reasons = verify_heat_payload(payload, ART)
            assert not accepted, case["id"]
            assert case["expected_reason"] in reasons, case["id"]


def test_solver_rejects_unstable_configuration():
    with pytest.raises(ValueError, match="unstable"):
        solve_heat_equation(dt=1)


def test_numeric_solution_wire_value_is_rejected():
    payload = build_heat_payload(solve_heat_equation(), ART)
    payload["solution"][0][1] = 1
    resign(payload)
    with pytest.raises(ValueError, match="solution values must be decimal strings"):
        verify_heat_payload(payload, ART)


def test_numeric_physics_wire_value_is_rejected():
    payload = build_heat_payload(solve_heat_equation(), ART)
    payload["physics"]["dt"] = 0
    resign(payload)
    with pytest.raises(ValueError, match="physics values must be decimal strings"):
        verify_heat_payload(payload, ART)


def test_python_verifier_enforces_grid_resource_cap():
    payload = build_heat_payload(solve_heat_equation(), ART)
    payload["grid"]["nx"] = 1000
    payload["grid"]["nt"] = 1000
    resign(payload)
    with pytest.raises(ValueError, match="invalid or oversized grid"):
        verify_heat_payload(payload, ART)

def test_duplicate_json_keys_are_rejected():
    raw = '{"schema_version":1,"schema_version":1}'
    with pytest.raises(ValueError, match="duplicate JSON key"):
        verify_heat_payload(raw, ART)


def test_canonical_rejects_integer_outside_rust_json_range():
    with pytest.raises(ValueError, match="interoperable i64/u64 range"):
        canonical({"n": 2**64})


def test_strict_json_parser_rejects_negative_zero_integer():
    raw = '{"schema_version":-0}'
    with pytest.raises(ValueError, match="negative-zero"):
        verify_heat_payload(raw, ART)


def test_strict_json_parser_rejects_integer_outside_u64():
    raw = '{"schema_version":18446744073709551616}'
    with pytest.raises(ValueError, match="interoperable i64/u64 range"):
        verify_heat_payload(raw, ART)


def test_shared_canonical_json_conformance_vectors():
    vectors = json.loads((FIX / "canonical_vectors.json").read_text())
    assert vectors["schema_version"] == 1
    for vector in vectors["vectors"]:
        if vector["valid"]:
            parsed = json.loads(
                vector["raw"],
                object_pairs_hook=_unique_object,
                parse_int=_strict_integer,
            )
            assert canonical(parsed) == vector["canonical"], vector["id"]
        else:
            with pytest.raises(ValueError):
                json.loads(
                    vector["raw"],
                    object_pairs_hook=_unique_object,
                    parse_int=_strict_integer,
                )


def test_shared_decimal_string_grammar_vectors():
    vectors = json.loads((FIX / "decimal_vectors.json").read_text())
    assert vectors["schema_version"] == 1
    for vector in vectors["vectors"]:
        if vector["valid"]:
            assert math.isfinite(_parse_decimal(vector["value"]))
        else:
            with pytest.raises(ValueError):
                _parse_decimal(vector["value"])
