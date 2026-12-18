#!/usr/bin/env python3
"""Validate the isolated Lean Comparator pilot reports."""
from __future__ import annotations

import json
from pathlib import Path

REQUIRED_PARANOID_KERNELS = {
    "Lean default", "Lean paranoid", "con-leche", "con-ron", "lean4lean", "nanoda"
}

CASES = {
    "positive": ("accepted", None),
    "axiom": ("failure", "check_axioms"),
    "mismatch": ("failure", "compare_statements"),
}


def main() -> int:
    root = Path("artifacts")
    for case, (expected, failed_stage) in CASES.items():
        path = root / f"comparator-{case}.json"
        try:
            report_doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"INVALID {case}: {exc}")
            return 1
        if report_doc.get("judgement") != expected:
            print(f"INVALID {case}: expected {expected}, got {report_doc.get('judgement')!r}")
            return 1
        if report_doc.get("sandboxed") is not True:
            print(f"INVALID {case}: Comparator did not report sandboxed execution")
            return 1
        report = report_doc.get("report")
        if not isinstance(report, dict):
            print(f"INVALID {case}: missing step report")
            return 1
        kernels = report.get("kernel_reports", {})
        if case == "positive":
            if not isinstance(kernels, dict) or not kernels:
                print("INVALID positive: no kernel reports")
                return 1
            missing = REQUIRED_PARANOID_KERNELS - set(kernels)
            if missing:
                print(f"INVALID positive: missing paranoid checkers: {sorted(missing)}")
                return 1
            failed = [
                name for name, result in kernels.items()
                if not isinstance(result, dict) or result.get("judgement") != "success"
            ]
            if failed:
                print(f"INVALID positive: checkers did not all accept: {failed}")
                return 1
            print(f"VALID positive: accepted; checkers={sorted(kernels)}")
        else:
            stage = report.get(failed_stage)
            if not isinstance(stage, dict) or stage.get("judgement") == "success":
                print(f"INVALID {case}: expected rejection at {failed_stage}")
                return 1
            names = sorted(kernels) if isinstance(kernels, dict) else []
            print(f"VALID {case}: rejected at {failed_stage}; checkers={names}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
