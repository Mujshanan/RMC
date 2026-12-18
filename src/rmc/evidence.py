"""Hash-bound, cross-language certificate evidence payloads.

The payload uses integer JSON numbers and decimal strings for all floating-point
quantities so Python and Rust can hash identical canonical JSON bytes.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from typing import Any

from .certificate import PDECertificateReport

_BINDING_NAMES = (
    "solver",
    "contract",
    "config",
    "probe_set",
    "environment",
)
_TOP_LEVEL_KEYS = {
    "schema_version",
    "bindings",
    "probe_design",
    "decomposition",
    "obligations",
    "complete",
    "payload_sha256",
}


class EvidencePayloadError(ValueError):
    """Raised when evidence payloads or their bindings are malformed."""


@dataclass(frozen=True, slots=True)
class EvidenceVerification:
    accepted: bool
    payload_sha256: str
    reasons: tuple[str, ...]


def sha256_hex(data: bytes) -> str:
    """Return the lowercase SHA-256 digest of exact artifact bytes."""
    return hashlib.sha256(data).hexdigest()


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise EvidencePayloadError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _canonical_json(value: Any) -> str:
    """Canonical JSON subset: sorted keys, compact UTF-8, no floating JSON numbers."""

    def check(item: Any) -> None:
        if isinstance(item, float):
            raise EvidencePayloadError("floating-point JSON numbers are forbidden")
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise EvidencePayloadError("JSON object keys must be strings")
                check(child)
        elif isinstance(item, list):
            for child in item:
                check(child)
        elif item is not None and not isinstance(item, (str, int, bool)):
            raise EvidencePayloadError("unsupported JSON value")

    check(value)
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def _number(value: Any, name: str, *, allow_infinity: bool = False) -> float:
    if not isinstance(value, str):
        raise EvidencePayloadError(f"{name} must be a decimal string")
    try:
        parsed = float(value)
    except ValueError as exc:
        raise EvidencePayloadError(f"{name} must be a decimal string") from exc
    if parsed != parsed or (not allow_infinity and not isfinite(parsed)):
        raise EvidencePayloadError(f"{name} must be finite")
    return parsed


def _hash(value: Any, name: str) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _expect_keys(value: Any, expected: set[str], name: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != expected:
        raise EvidencePayloadError(f"{name} must contain exactly {sorted(expected)}")
    return value


def _payload_digest(payload: Mapping[str, Any]) -> str:
    unsigned = {key: value for key, value in payload.items() if key != "payload_sha256"}
    return sha256_hex(_canonical_json(unsigned).encode("utf-8"))


def build_evidence_payload(
    report: PDECertificateReport,
    expected_coefficients: Mapping[str, float],
    artifact_bytes: Mapping[str, bytes],
    *,
    max_condition_number: float = 1e10,
    max_relative_residual: float = 1e-6,
    coefficient_absolute_tolerance: float = 1e-8,
    coefficient_relative_tolerance: float = 1e-6,
) -> dict[str, Any]:
    """Build a payload bound to exact solver/contract/config/probe/environment bytes."""
    if set(artifact_bytes) != set(_BINDING_NAMES):
        raise EvidencePayloadError(
            f"artifact_bytes must contain exactly {list(_BINDING_NAMES)}"
        )
    if not expected_coefficients:
        raise EvidencePayloadError("expected_coefficients must not be empty")
    thresholds = (
        max_condition_number,
        max_relative_residual,
        coefficient_absolute_tolerance,
        coefficient_relative_tolerance,
    )
    if not all(isfinite(value) for value in thresholds):
        raise EvidencePayloadError("thresholds must be finite")
    if max_condition_number <= 1 or min(thresholds[1:]) < 0:
        raise EvidencePayloadError("invalid certificate thresholds")

    decomposition = report.decomposition
    if set(expected_coefficients) != set(decomposition.term_names):
        raise EvidencePayloadError("expected coefficient names do not match fitted terms")

    payload: dict[str, Any] = {
        "schema_version": 1,
        "bindings": {
            f"{name}_sha256": sha256_hex(artifact_bytes[name])
            for name in _BINDING_NAMES
        },
        "probe_design": {
            "probe_count": decomposition.probe_count,
            "term_count": len(decomposition.term_names),
            "rank": decomposition.rank,
            "condition_number": format(decomposition.condition_number, ".17g"),
            "max_condition_number": format(max_condition_number, ".17g"),
        },
        "decomposition": {
            "residual_norm": format(decomposition.residual_norm, ".17g"),
            "relative_residual": format(decomposition.relative_residual, ".17g"),
            "max_relative_residual": format(max_relative_residual, ".17g"),
            "coefficient_absolute_tolerance": format(
                coefficient_absolute_tolerance, ".17g"
            ),
            "coefficient_relative_tolerance": format(
                coefficient_relative_tolerance, ".17g"
            ),
            "coefficients": {
                name: format(value, ".17g")
                for name, value in zip(
                    decomposition.term_names, decomposition.coefficients, strict=True
                )
            },
            "expected_coefficients": {
                name: format(float(expected_coefficients[name]), ".17g")
                for name in decomposition.term_names
            },
        },
        "obligations": [
            {
                "name": item.name,
                "category": item.category,
                "observed": format(item.observed, ".17g"),
                "expected": format(item.expected, ".17g"),
                "absolute_tolerance": format(item.absolute_tolerance, ".17g"),
                "relative_tolerance": format(item.relative_tolerance, ".17g"),
            }
            for item in report.obligations
        ],
        "complete": report.complete,
    }
    payload["payload_sha256"] = _payload_digest(payload)
    return payload


def serialize_evidence_payload(payload: Mapping[str, Any]) -> str:
    """Serialize a payload after verifying its self-digest (not external artifacts)."""
    top = _expect_keys(payload, _TOP_LEVEL_KEYS, "payload")
    digest = top["payload_sha256"]
    if not _hash(digest, "payload_sha256") or digest != _payload_digest(top):
        raise EvidencePayloadError("payload_sha256 mismatch")
    return _canonical_json(dict(payload))


def verify_evidence_payload(
    payload: Mapping[str, Any] | str,
    artifact_bytes: Mapping[str, bytes],
) -> EvidenceVerification:
    """Verify payload schema, digest, bindings, and numerical gates independently."""
    if isinstance(payload, str):
        try:
            decoded = json.loads(payload, object_pairs_hook=_unique_object)
        except json.JSONDecodeError as exc:
            raise EvidencePayloadError("payload is not valid JSON") from exc
        payload = decoded
    top = _expect_keys(payload, _TOP_LEVEL_KEYS, "payload")
    if top["schema_version"] != 1 or isinstance(top["schema_version"], bool):
        raise EvidencePayloadError("unsupported schema_version")
    digest = top["payload_sha256"]
    if not _hash(digest, "payload_sha256"):
        raise EvidencePayloadError("payload_sha256 must be lowercase SHA-256 hex")
    actual_digest = _payload_digest(top)
    if digest != actual_digest:
        raise EvidencePayloadError("payload_sha256 mismatch")

    if set(artifact_bytes) != set(_BINDING_NAMES):
        raise EvidencePayloadError(
            f"artifact_bytes must contain exactly {list(_BINDING_NAMES)}"
        )

    reasons: list[str] = []
    bindings = _expect_keys(
        top["bindings"],
        {f"{name}_sha256" for name in _BINDING_NAMES},
        "bindings",
    )
    for name in _BINDING_NAMES:
        supplied_hash = bindings[f"{name}_sha256"]
        if not _hash(supplied_hash, f"{name}_sha256"):
            reasons.append(f"invalid_binding:{name}")
        elif sha256_hex(artifact_bytes[name]) != supplied_hash:
            reasons.append(f"artifact_binding_mismatch:{name}")

    design = _expect_keys(
        top["probe_design"],
        {
            "probe_count",
            "term_count",
            "rank",
            "condition_number",
            "max_condition_number",
        },
        "probe_design",
    )
    for key in ("probe_count", "term_count", "rank"):
        if not isinstance(design[key], int) or isinstance(design[key], bool):
            raise EvidencePayloadError(f"{key} must be an integer")
    probe_count, term_count, rank = (
        design["probe_count"],
        design["term_count"],
        design["rank"],
    )
    condition = _number(
        design["condition_number"], "condition_number", allow_infinity=True
    )
    max_condition = _number(design["max_condition_number"], "max_condition_number")
    if term_count <= 0 or probe_count < term_count or rank != term_count:
        reasons.append("rank_or_probe_count_failure")
    if max_condition <= 1 or not isfinite(condition) or condition < 1 or condition > max_condition:
        reasons.append("ill_conditioned")

    decomp = _expect_keys(
        top["decomposition"],
        {
            "residual_norm",
            "relative_residual",
            "max_relative_residual",
            "coefficient_absolute_tolerance",
            "coefficient_relative_tolerance",
            "coefficients",
            "expected_coefficients",
        },
        "decomposition",
    )
    residual_norm = _number(decomp["residual_norm"], "residual_norm")
    relative_residual = _number(decomp["relative_residual"], "relative_residual")
    max_relative = _number(decomp["max_relative_residual"], "max_relative_residual")
    abs_tol = _number(
        decomp["coefficient_absolute_tolerance"], "coefficient_absolute_tolerance"
    )
    rel_tol = _number(
        decomp["coefficient_relative_tolerance"], "coefficient_relative_tolerance"
    )
    if min(residual_norm, relative_residual, max_relative, abs_tol, rel_tol) < 0:
        raise EvidencePayloadError("residuals and tolerances must be non-negative")
    if relative_residual > max_relative:
        reasons.append("residual_out_of_tolerance")

    coefficients = decomp["coefficients"]
    expected = decomp["expected_coefficients"]
    if not isinstance(coefficients, dict) or not isinstance(expected, dict):
        raise EvidencePayloadError("coefficient maps must be objects")
    if (
        not coefficients
        or set(coefficients) != set(expected)
        or len(coefficients) != term_count
    ):
        raise EvidencePayloadError(
            "coefficient maps must match each other and term_count"
        )
    for name in sorted(expected):
        observed_value = _number(coefficients[name], f"coefficient {name}")
        expected_value = _number(expected[name], f"expected coefficient {name}")
        if abs(observed_value - expected_value) > abs_tol + rel_tol * abs(expected_value):
            reasons.append(f"coefficient_mismatch:{name}")

    if not isinstance(top["obligations"], list):
        raise EvidencePayloadError("obligations must be an array")
    for index, raw in enumerate(top["obligations"]):
        obligation = _expect_keys(
            raw,
            {
                "name",
                "category",
                "observed",
                "expected",
                "absolute_tolerance",
                "relative_tolerance",
            },
            f"obligations[{index}]",
        )
        if not isinstance(obligation["name"], str) or not obligation["name"]:
            raise EvidencePayloadError("obligation name must be non-empty")
        if not isinstance(obligation["category"], str) or not obligation["category"]:
            raise EvidencePayloadError("obligation category must be non-empty")
        observed_value = _number(obligation["observed"], "obligation observed")
        expected_value = _number(obligation["expected"], "obligation expected")
        obligation_abs = _number(
            obligation["absolute_tolerance"], "obligation absolute_tolerance"
        )
        obligation_rel = _number(
            obligation["relative_tolerance"], "obligation relative_tolerance"
        )
        if min(obligation_abs, obligation_rel) < 0:
            raise EvidencePayloadError("obligation tolerances must be non-negative")
        if abs(observed_value - expected_value) > (
            obligation_abs + obligation_rel * abs(expected_value)
        ):
            reasons.append(f"obligation_mismatch:{obligation['name']}")

    if not isinstance(top["complete"], bool):
        raise EvidencePayloadError("complete must be a boolean")
    if not top["complete"]:
        reasons.append("incomplete_certificate")

    return EvidenceVerification(
        accepted=not reasons,
        payload_sha256=digest,
        reasons=tuple(reasons),
    )
