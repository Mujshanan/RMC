#!/usr/bin/env python3
"""Fail-closed validation of explicitly selected PRA-004 source workflow runs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


EXPECTED = {
    "pra": ".github/workflows/pra-isolated-provenance.yml",
    "comparator": ".github/workflows/pra-comparator.yml",
}


def load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: run metadata must be an object")
    return value


def validate_run(
    run: dict[str, Any],
    *,
    kind: str,
    expected_id: int,
    repository: str,
    commit: str,
    branch: str,
) -> list[str]:
    errors: list[str] = []
    if kind not in EXPECTED:
        return [f"unknown source kind: {kind}"]
    if run.get("id") != expected_id:
        errors.append(f"{kind}: run ID mismatch")
    repo = run.get("repository")
    if not isinstance(repo, dict) or repo.get("full_name") != repository:
        errors.append(f"{kind}: repository mismatch")
    if run.get("path", "").split("@", 1)[0] != EXPECTED[kind]:
        errors.append(f"{kind}: workflow path mismatch")
    if run.get("head_sha") != commit:
        errors.append(f"{kind}: source commit mismatch")
    if run.get("head_branch") != branch:
        errors.append(f"{kind}: source branch mismatch")
    if run.get("event") not in {"push", "workflow_dispatch"}:
        errors.append(f"{kind}: disallowed source event")
    if run.get("status") != "completed":
        errors.append(f"{kind}: source run is not completed")
    if run.get("conclusion") != "success":
        errors.append(f"{kind}: source run did not succeed")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pra-run", type=Path, required=True)
    parser.add_argument("--comparator-run", type=Path, required=True)
    parser.add_argument("--pra-run-id", type=int, required=True)
    parser.add_argument("--comparator-run-id", type=int, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--branch", required=True)
    args = parser.parse_args()

    try:
        pra = load(args.pra_run)
        comparator = load(args.comparator_run)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"INVALID: {exc}")
        return 2

    errors = validate_run(
        pra, kind="pra", expected_id=args.pra_run_id,
        repository=args.repository, commit=args.commit, branch=args.branch,
    ) + validate_run(
        comparator, kind="comparator", expected_id=args.comparator_run_id,
        repository=args.repository, commit=args.commit, branch=args.branch,
    )
    if errors:
        for error in errors:
            print(f"INVALID: {error}")
        return 1
    print("PRA-004 P1b source run identities: VALID")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
