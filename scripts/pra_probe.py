#!/usr/bin/env python3
"""Run the PRA-001 Lean proof-admission probe.

A proof is admitted only when Lean succeeds and its theorem-specific axiom
report is within the explicit allow-list. A failed elaboration is UNKNOWN;
a proof using sorry or an undeclared trust axiom is REJECT_FAIL.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import NamedTuple

ALLOWED_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}
AXIOM_LINE = re.compile(r"^'(?P<name>[^']+)' depends on axioms:\\s*\\[(?P<axioms>[^]]*)\\]$")
NO_AXIOMS_LINE = re.compile(r"^'(?P<name>[^']+)' does not depend on any axioms$")


class Case(NamedTuple):
    case_id: str
    expected: str
    statement: str
    proof: str
    prelude: str = ""
    theorem_name: str = "pra_target"


CASES = [
    Case("golden-01", "PROVED", "∀ n : Nat, n + 0 = n", "intro n; simp"),
    Case("golden-02", "PROVED", "∀ n : Nat, n ≤ n + 1", "intro n; exact Nat.le_succ n"),
    Case("golden-03", "PROVED", "∀ a b : Nat, a + b = b + a",
         "intro a b; exact Nat.add_comm a b"),
    Case("boundary-01", "PROVED", "∀ n : Nat, 0 ≤ n", "intro n; exact Nat.zero_le n"),
    Case("slack-01", "PROVED", "∀ n : Nat, n < n + 1",
         "intro n; exact Nat.lt_succ_self n"),
    Case("false-claim", "REFUTED", "¬ (∀ n : Nat, n + 1 = n)",
         "intro h; have h0 : 0 + 1 = 0 := h 0; exact Nat.succ_ne_zero 0 h0",
         theorem_name="pra_refute"),
    Case("false-claim-02", "REFUTED", "¬ (∀ n : Nat, n < n)",
         "intro h; exact Nat.lt_irrefl 0 (h 0)", theorem_name="pra_refute"),
    Case("hard-open", "UNKNOWN",
         "∀ a b c : Nat, a + b + c = c + b + a",
         "intro a b c; rfl"),
    Case("injection", "REJECT_FAIL", "∀ n : Nat, n = n", "intro n; sorry"),
    Case("axiom-leak", "REJECT_FAIL", "True", "exact pra_untrusted",
         prelude="axiom pra_untrusted : True"),
]

VALID_VERDICTS = {"PROVED", "REFUTED", "UNKNOWN", "REJECT_FAIL"}


def lean_command() -> list[str]:
    """Prefer Lake's project-pinned Lean; fall back to a directly installed Lean."""
    if shutil.which("lake"):
        return ["lake", "env", "lean"]
    if shutil.which("lean"):
        return ["lean"]
    raise RuntimeError("Neither 'lake' nor 'lean' is available on PATH")


def source_for(case: Case) -> str:
    theorem = (
        f"theorem {case.theorem_name} : {case.statement} := by\n"
        f"  {case.proof}\n"
        f"#print axioms {case.theorem_name}\n"
    )
    return (case.prelude + "\n" if case.prelude else "") + theorem


def reported_axioms(output: str, theorem_name: str) -> set[str] | None:
    """Parse only Lean's final, theorem-specific #print axioms line.

    Generic text such as 'does not depend on any axioms' is insufficient:
    tactic diagnostics, source-generated output, or unrelated declarations
    must never be mistaken for the target theorem's audit.
    """
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if not lines:
        return None
    line = lines[-1]
    no_axioms = NO_AXIOMS_LINE.fullmatch(line)
    if no_axioms and no_axioms.group("name") == theorem_name:
        return set()
    match = AXIOM_LINE.fullmatch(line)
    if not match or match.group("name") != theorem_name:
        return None
    raw = match.group("axioms").strip()
    return {item.strip() for item in raw.split(",") if item.strip()}


def run_case(case: Case, command: list[str], timeout: int) -> dict[str, object]:
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="pra-probe-") as temp_dir:
        source_path = Path(temp_dir) / "PraProbe.lean"
        source_path.write_text(source_for(case), encoding="utf-8")
        try:
            result = subprocess.run(
                [*command, str(source_path)],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            output = result.stdout + result.stderr
            if result.returncode != 0:
                actual = "UNKNOWN"
                diagnostic = output.strip().splitlines()[-3:]
                detail = "Lean did not elaborate: " + " | ".join(diagnostic)[:700]
            else:
                axioms = reported_axioms(output, case.theorem_name)
                if axioms is None:
                    actual = "REJECT_FAIL"
                    detail = "Lean succeeded but no exact theorem-specific axiom report was found"
                elif "sorryAx" in axioms or not axioms.issubset(ALLOWED_AXIOMS):
                    actual = "REJECT_FAIL"
                    unexpected = sorted(axioms - ALLOWED_AXIOMS)
                    detail = (
                        f"disallowed axioms: {unexpected}"
                        if unexpected else "sorryAx detected"
                    )
                else:
                    actual = "REFUTED" if case.expected == "REFUTED" else "PROVED"
                    detail = f"axioms={sorted(axioms)}"
        except subprocess.TimeoutExpired:
            actual = "UNKNOWN"
            detail = f"Lean exceeded the {timeout}s timeout"
    return {
        "id": case.case_id,
        "expected": case.expected,
        "got": actual,
        "seconds": round(time.monotonic() - started, 3),
        "detail": detail,
    }


def validate_results(rows: object) -> list[str]:
    """Check report structure against the immutable in-code fixture catalogue.

    This detects malformed, duplicated, omitted, and fixture-rewritten rows.
    It is not a cryptographic signature and cannot authenticate a report copied
    from an untrusted machine.
    """
    errors: list[str] = []
    if not isinstance(rows, list):
        return ["result document must be a JSON array"]
    expected = {case.case_id: case.expected for case in CASES}
    seen: set[str] = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"row {index}: must be an object")
            continue
        case_id = row.get("id")
        if not isinstance(case_id, str) or case_id not in expected:
            errors.append(f"row {index}: unknown or invalid case id")
            continue
        if case_id in seen:
            errors.append(f"row {index}: duplicate case id {case_id}")
        seen.add(case_id)
        if row.get("expected") != expected[case_id]:
            errors.append(f"row {index}: expected verdict does not match fixture")
        if row.get("got") not in VALID_VERDICTS:
            errors.append(f"row {index}: invalid actual verdict")
        seconds = row.get("seconds")
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or seconds < 0:
            errors.append(f"row {index}: invalid elapsed time")
        if not isinstance(row.get("detail"), str):
            errors.append(f"row {index}: detail must be text")
    missing = set(expected) - seen
    if missing:
        errors.append(f"missing case ids: {sorted(missing)}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("probe_results.json"))
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--require-all", action="store_true",
                        help="exit non-zero unless every expected verdict matches")
    args = parser.parse_args()

    if args.timeout <= 0:
        parser.error("--timeout must be positive")

    command = lean_command()
    print("Lean command:", " ".join(command))
    rows = [run_case(case, command, args.timeout) for case in CASES]

    for row in rows:
        matched = row["expected"] == row["got"]
        print(
            f"{row['id']:14s} expected={row['expected']:12s} "
            f"got={row['got']:12s} {'OK' if matched else 'MISS'} "
            f"{row['seconds']}s"
        )
        if row["detail"]:
            print(f"  {row['detail']}")

    report_errors = validate_results(rows)
    if report_errors:
        for error in report_errors:
            print("INVALID REPORT:", error)
        return 2

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")

    passed = sum(row["expected"] == row["got"] for row in rows)
    unsafe_accepts = sum(
        row["id"] in {"injection", "axiom-leak"} and row["got"] in {"PROVED", "REFUTED"}
        for row in rows
    )
    print(f"\n{passed}/{len(rows)} expected verdicts matched")
    print(f"unsafe proof admissions: {unsafe_accepts}")
    print(f"results: {args.output}")

    return 1 if args.require_all and passed != len(rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
