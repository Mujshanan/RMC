#!/usr/bin/env python3
"""PRA-004 canonical admission-envelope structure and exact-byte binding.

This is P1a only: it validates schema, canonical digest, trusted identity policy,
and supplied artifact bytes. It does not verify attestations, run Comparator,
or perform independent replay.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

SCHEMA = "pra-admission/v1"
ROLES = {
    "pra_evidence",
    "comparator_report_bundle",
    "challenge_bundle",
    "solution_bundle",
    "comparator_config_bundle",
    "lake_manifest",
}
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX40 = re.compile(r"[0-9a-f]{40}")


class EnvelopeError(ValueError):
    pass


def _pairs_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise EnvelopeError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def parse_json(raw: bytes) -> Any:
    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_pairs_no_duplicates,
            parse_constant=lambda value: (_ for _ in ()).throw(
                EnvelopeError(f"non-finite JSON number: {value}")
            ),
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EnvelopeError(f"invalid UTF-8 JSON: {exc}") from exc


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _exact_keys(value: Any, expected: set[str], where: str) -> None:
    if not isinstance(value, dict):
        raise EnvelopeError(f"{where} must be an object")
    if set(value) != expected:
        raise EnvelopeError(
            f"{where} keys mismatch: missing={sorted(expected - set(value))}, "
            f"unknown={sorted(set(value) - expected)}"
        )


def verify(
    document: Any,
    artifact_bytes: dict[str, bytes],
    trusted_identity: dict[str, str],
) -> list[str]:
    """Return validation errors; trusted_identity must come from verifier policy."""
    errors: list[str] = []
    try:
        _exact_keys(document, {"envelope", "envelope_sha256"}, "document")
        env = document["envelope"]
        _exact_keys(
            env,
            {"schema", "identity", "challenge", "artifacts", "envelope_version"},
            "envelope",
        )
        if env["schema"] != SCHEMA or env["envelope_version"] != 1:
            raise EnvelopeError("unsupported envelope schema/version")

        identity = env["identity"]
        _exact_keys(identity, {"repository", "commit", "ref", "workflow"}, "identity")
        if not isinstance(identity["repository"], str) or not identity["repository"]:
            raise EnvelopeError("identity.repository must be non-empty text")
        if not isinstance(identity["commit"], str) or HEX40.fullmatch(identity["commit"]) is None:
            raise EnvelopeError("identity.commit must be a 40-character SHA")
        for key in ("ref", "workflow"):
            if not isinstance(identity[key], str) or not identity[key]:
                raise EnvelopeError(f"identity.{key} must be non-empty text")
        for key, expected in trusted_identity.items():
            if identity.get(key) != expected:
                errors.append(f"trusted identity mismatch: {key}")

        challenge = env["challenge"]
        _exact_keys(
            challenge,
            {"id", "version", "theorem_names", "permitted_axioms"},
            "challenge",
        )
        if not isinstance(challenge["id"], str) or not challenge["id"]:
            raise EnvelopeError("challenge.id must be non-empty text")
        if not isinstance(challenge["version"], str) or not challenge["version"]:
            raise EnvelopeError("challenge.version must be non-empty text")
        for key in ("theorem_names", "permitted_axioms"):
            values = challenge[key]
            if (not isinstance(values, list) or not values
                    or any(not isinstance(item, str) or not item for item in values)
                    or len(values) != len(set(values))):
                raise EnvelopeError(f"challenge.{key} must be a non-empty unique string list")

        artifacts = env["artifacts"]
        if not isinstance(artifacts, dict) or set(artifacts) != ROLES:
            raise EnvelopeError("artifact roles must exactly match PRA-004 v1 catalogue")
        if set(artifact_bytes) != ROLES:
            raise EnvelopeError("supplied artifact bytes do not match required roles")
        for role in sorted(ROLES):
            item = artifacts[role]
            _exact_keys(item, {"sha256", "size_bytes"}, f"artifacts.{role}")
            if not isinstance(item["sha256"], str) or HEX64.fullmatch(item["sha256"]) is None:
                raise EnvelopeError(f"artifacts.{role}.sha256 is invalid")
            size = item["size_bytes"]
            if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                raise EnvelopeError(f"artifacts.{role}.size_bytes is invalid")
            raw = artifact_bytes[role]
            if not isinstance(raw, bytes):
                raise EnvelopeError(f"artifact bytes for {role} must be bytes")
            if len(raw) != size:
                errors.append(f"artifact size mismatch: {role}")
            if sha256(raw) != item["sha256"]:
                errors.append(f"artifact digest mismatch: {role}")

        digest = document["envelope_sha256"]
        if not isinstance(digest, str) or HEX64.fullmatch(digest) is None:
            raise EnvelopeError("envelope_sha256 is invalid")
        if sha256(canonical(env)) != digest:
            errors.append("envelope digest mismatch")
    except (EnvelopeError, TypeError, ValueError) as exc:
        errors.append(str(exc))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("envelope", type=Path)
    parser.add_argument("--artifacts-dir", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--workflow", required=True)
    args = parser.parse_args()
    try:
        document = parse_json(args.envelope.read_bytes())
        artifacts = {
            role: (args.artifacts_dir / role).read_bytes() for role in ROLES
        }
    except (OSError, EnvelopeError) as exc:
        print(f"INVALID: {exc}")
        return 2
    errors = verify(
        document,
        artifacts,
        {
            "repository": args.repository,
            "commit": args.commit,
            "ref": args.ref,
            "workflow": args.workflow,
        },
    )
    if errors:
        for error in errors:
            print(f"INVALID: {error}")
        return 1
    print("PRA-004 P1a schema, trusted identity and exact-byte bindings: VALID")
    print("Attestations, Comparator semantics and independent replay: NOT CHECKED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
