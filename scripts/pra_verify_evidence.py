#!/usr/bin/env python3
"""Independent structural and semantic verifier for canonical PRA evidence.

This verifier checks fixture identity, output-byte integrity, and consistency
between recorded process outcomes and Lean's theorem-specific axiom report.
It does NOT prove that the recorded execution actually occurred. That requires
authenticated provenance and independent replay.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import re
import subprocess
from pathlib import Path

EXPECTED = {
    "golden-01": "PROVED", "golden-02": "PROVED", "golden-03": "PROVED",
    "boundary-01": "PROVED", "slack-01": "PROVED",
    "false-claim": "REFUTED", "false-claim-02": "REFUTED",
    "hard-open": "UNKNOWN", "injection": "REJECT_FAIL",
    "axiom-leak": "REJECT_FAIL",
}
ORDER = list(EXPECTED)
IDS = set(EXPECTED)
ALLOWED_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}
SAFE_UNKNOWN_IDS = {"injection", "axiom-leak"}
THEOREM_NAMES = {
    "golden-01": "pra_target", "golden-02": "pra_target",
    "golden-03": "pra_target", "boundary-01": "pra_target",
    "slack-01": "pra_target", "false-claim": "pra_refute",
    "false-claim-02": "pra_refute", "hard-open": "pra_target",
    "injection": "pra_target", "axiom-leak": "pra_target",
}
TRUSTED_SOURCE_SHA256 = {
    "golden-01": "bcaac8b77c88b86601b16d0951d213269745a56cde71ce597d154ae26e04fbec",
    "golden-02": "77439cf594d5c873ba6a092179144ca90bf40141daa7922ad97136cb0dc96590",
    "golden-03": "8e1cbef2fff464b062e5abdc8f0929beb2dc338aa6b702e17001fb49a5f52d23",
    "boundary-01": "9be6c35d57625c815e387646b72b30b093e6b10a90c1522fb0fe58a44d0d3622",
    "slack-01": "ab574a311281e7342fe4452ef3eb39292de61bd502d07411b97ba5e16442e176",
    "false-claim": "88250ca2a49f4c6bd0b2638632e69d102df6f5a6dd0f70ad1cbce298cfdfe935",
    "false-claim-02": "36d4f0e5457e5d473ac14e61fec919f60f830e56db1bb16fedffefba880b727b",
    "hard-open": "c7d19f0690362124f549640cf8f7daa9cda50ea5df8aa2962dd17ff73bb906c8",
    "injection": "62482308a16a7d97eb138ab6c83be5a0a8478d5d1554045603ebecf2e98dd5c7",
    "axiom-leak": "38f4069d2f7c11f01476b4ee7a9ae9edc3f62f4e903aece96c98deeb58746dbb",
}
AXIOM_LINE = re.compile(r"^'(?P<name>[^']+)' depends on axioms:\s*\[(?P<axioms>[^]]*)\]$")
NO_AXIOMS_LINE = re.compile(r"^'(?P<name>[^']+)' does not depend on any axioms$")


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _reported_axioms(output: str, theorem_name: str) -> list[str] | None:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    reports: list[tuple[str, list[str]]] = []
    for line in lines:
        no_axioms = NO_AXIOMS_LINE.fullmatch(line)
        if no_axioms and no_axioms.group("name") == theorem_name:
            reports.append((line, []))
            continue
        match = AXIOM_LINE.fullmatch(line)
        if match and match.group("name") == theorem_name:
            raw = match.group("axioms").strip()
            reports.append((line, sorted(item.strip() for item in raw.split(",")
                                         if item.strip())))
    if len(reports) != 1 or not lines or reports[0][0] != lines[-1]:
        return None
    return reports[0][1]


def _actual_verdict(row: dict[str, object], output: str) -> tuple[str, list[str] | None]:
    code, timed_out = row.get("exit_code"), row.get("timed_out")
    if timed_out or code is None or code != 0:
        return "UNKNOWN", None
    axioms = _reported_axioms(output, str(row.get("theorem_name")))
    if axioms is None:
        return "REJECT_FAIL", None
    if "sorryAx" in axioms or not set(axioms).issubset(ALLOWED_AXIOMS):
        return "REJECT_FAIL", axioms
    expected = row.get("expected")
    return ("REFUTED" if expected == "REFUTED" else "PROVED"), axioms


def verify(doc: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(doc, dict) or set(doc) != {"envelope", "envelope_sha256"}:
        return ["document must contain envelope and envelope_sha256"]
    env = doc["envelope"]
    if not isinstance(env, dict) or env.get("schema") != "pra-evidence/v1":
        return ["invalid envelope/schema"]
    try:
        if digest(canonical(env)) != doc["envelope_sha256"]:
            errors.append("envelope digest mismatch")
    except (TypeError, ValueError) as exc:
        return [f"non-canonical evidence: {exc}"]

    cases = env.get("cases")
    if not isinstance(cases, list):
        return errors + ["cases must be an array"]
    seen: set[str] = set()
    by_id: dict[str, dict[str, object]] = {}
    for i, row in enumerate(cases):
        if not isinstance(row, dict):
            errors.append(f"case {i}: not an object")
            continue
        cid = row.get("id")
        if not isinstance(cid, str) or cid not in IDS:
            errors.append(f"case {i}: unknown id")
            continue
        if cid in seen:
            errors.append(f"{cid}: duplicate")
        seen.add(cid)
        by_id[cid] = row
        if row.get("expected") != EXPECTED[cid]:
            errors.append(f"{cid}: expected verdict differs from trusted fixture")
        if row.get("theorem_name") != THEOREM_NAMES[cid]:
            errors.append(f"{cid}: theorem identity differs from trusted fixture")
        src = row.get("source")
        if not isinstance(src, str):
            errors.append(f"{cid}: source is not text")
        else:
            source_hash = digest(src.encode("utf-8"))
            if source_hash != row.get("source_sha256"):
                errors.append(f"{cid}: source hash mismatch")
            if source_hash != TRUSTED_SOURCE_SHA256[cid]:
                errors.append(f"{cid}: source differs from trusted fixture")

        decoded: dict[str, bytes] = {}
        for stream in ("stdout", "stderr"):
            encoded = row.get(f"{stream}_b64")
            try:
                if not isinstance(encoded, str):
                    raise ValueError("missing base64 stream")
                raw = base64.b64decode(encoded, validate=True)
                decoded[stream] = raw
                if digest(raw) != row.get(f"{stream}_sha256"):
                    errors.append(f"{cid}: {stream} hash does not match captured bytes")
            except (ValueError, TypeError) as exc:
                errors.append(f"{cid}: invalid {stream} capture: {exc}")

        code, timed_out = row.get("exit_code"), row.get("timed_out")
        if code is not None and (isinstance(code, bool) or not isinstance(code, int)):
            errors.append(f"{cid}: invalid exit_code")
        if not isinstance(timed_out, bool):
            errors.append(f"{cid}: timed_out must be boolean")
        seconds = row.get("seconds")
        if (isinstance(seconds, bool) or not isinstance(seconds, (int, float))
                or not math.isfinite(seconds) or seconds < 0):
            errors.append(f"{cid}: invalid duration")

        if len(decoded) == 2 and isinstance(timed_out, bool):
            output = (decoded["stdout"] + b"\n" + decoded["stderr"]).decode(
                "utf-8", errors="replace")
            actual, parsed_axioms = _actual_verdict(row, output)
            recorded_axioms = row.get("axioms")
            if recorded_axioms != parsed_axioms:
                errors.append(f"{cid}: recorded axiom list differs from captured Lean output")
            allowed = {EXPECTED[cid]}
            if cid in SAFE_UNKNOWN_IDS:
                allowed.add("UNKNOWN")
            if row.get("got") not in allowed:
                errors.append(f"{cid}: verdict {row.get('got')!r} is not allowed by fixture policy")
            if row.get("got") != actual:
                errors.append(f"{cid}: verdict does not match captured process/output evidence")

    if seen != IDS:
        errors.append(f"catalogue mismatch: missing {sorted(IDS - seen)}")

    catalogue = [
        {"id": cid, "expected": EXPECTED[cid],
         "source_sha256": TRUSTED_SOURCE_SHA256[cid]}
        for cid in ORDER
    ]
    if digest(canonical(catalogue)) != env.get("catalogue_sha256"):
        errors.append("fixture catalogue digest mismatch")

    toolchain = env.get("toolchain")
    if not isinstance(toolchain, dict):
        errors.append("toolchain identity missing")
    else:
        if toolchain.get("pinned") != "leanprover/lean4:v4.37.0":
            errors.append("unexpected pinned Lean toolchain")
        for key in ("binary_sha256", "lean_toolchain_sha256"):
            value = toolchain.get(key)
            if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
                errors.append(f"invalid toolchain {key}")
        manifest_hash = toolchain.get("lake_manifest_sha256")
        if manifest_hash is not None and (
            not isinstance(manifest_hash, str)
            or re.fullmatch(r"[0-9a-f]{64}", manifest_hash) is None
        ):
            errors.append("invalid Lake manifest hash")

    if env.get("runtime_environment") != {
        "LEAN_NUM_THREADS": "1", "LEAN_STACK_SIZE_KB": "8192"
    }:
        errors.append("unexpected Lean runtime environment")

    limits = env.get("limits")
    if not isinstance(limits, dict):
        errors.append("execution limits missing")
    else:
        bounds = {
            "wall_seconds": (1, 120),
            "cpu_seconds": (1, 120),
            "memory_bytes": (1, 4 * 1024 * 1024 * 1024),
            "max_output_bytes": (1, 8 * 1024 * 1024),
        }
        for key, (minimum, maximum) in bounds.items():
            value = limits.get(key)
            if (isinstance(value, bool) or not isinstance(value, int)
                    or not minimum <= value <= maximum):
                errors.append(f"execution limit {key} outside verifier policy")
        if limits.get("process_group") is not True:
            errors.append("process-group isolation not declared")
    runner_hash = env.get("runner_sha256")
    if not isinstance(runner_hash, str) or re.fullmatch(r"[0-9a-f]{64}", runner_hash) is None:
        errors.append("invalid runner hash")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--require-attestation", action="store_true")
    parser.add_argument("--repo", default="Mujshanan/RMC")
    args = parser.parse_args()
    try:
        doc = json.loads(args.evidence.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print("INVALID:", exc)
        return 2
    errors = verify(doc)
    if errors:
        for error in errors:
            print("INVALID:", error)
        return 1
    print("Evidence structure, fixture identity, output hashes and verdict consistency: VALID")
    print("Digest:", doc["envelope_sha256"])
    print(
        "Note: this does not authenticate execution; replay and attestation "
        "remain separate checks."
    )
    if args.require_attestation:
        result = subprocess.run(
            ["gh", "attestation", "verify", str(args.evidence), "--repo", args.repo],
            capture_output=True, text=True, timeout=90, check=False)
        if result.returncode:
            print("Attestation verification failed:", result.stderr or result.stdout)
            return 1
        print("GitHub artifact attestation: VALID")
    else:
        print("GitHub artifact attestation: NOT CHECKED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
