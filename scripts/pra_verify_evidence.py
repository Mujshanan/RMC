#!/usr/bin/env python3
"""Independent verifier for canonical PRA evidence and GitHub attestations."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path

EXPECTED = {
    "golden-01": "PROVED", "golden-02": "PROVED", "golden-03": "PROVED",
    "boundary-01": "PROVED", "slack-01": "PROVED",
    "false-claim": "REFUTED", "false-claim-02": "REFUTED",
    "hard-open": "UNKNOWN", "injection": "REJECT_FAIL",
    "axiom-leak": "REJECT_FAIL",
}
IDS = set(EXPECTED)
ORDER = list(EXPECTED)
VERDICTS = set(EXPECTED.values()) | {"UNKNOWN", "REJECT_FAIL"}


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify(doc: object) -> list[str]:
    errors = []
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
    seen = set()
    for i, row in enumerate(cases):
        if not isinstance(row, dict):
            errors.append(f"case {i}: not an object")
            continue
        cid = row.get("id")
        if cid not in IDS:
            errors.append(f"case {i}: unknown id")
            continue
        if cid in seen:
            errors.append(f"{cid}: duplicate")
        seen.add(cid)
        if row.get("expected") != EXPECTED[cid]:
            errors.append(f"{cid}: expected verdict differs from independent fixture")
        actual = row.get("got")
        if actual not in VERDICTS:
            errors.append(f"{cid}: invalid verdict")
        elif actual != EXPECTED[cid]:
            errors.append(
                f"{cid}: actual verdict {actual!r} differs from trusted expected "
                f"verdict {EXPECTED[cid]!r}"
            )
        theorem = row.get("theorem_name")
        src = row.get("source")
        declaration_ok = (
            isinstance(theorem, str)
            and isinstance(src, str)
            and f"theorem {theorem} :" in src
        )
        if not declaration_ok:
            errors.append(f"{cid}: theorem declaration/source mismatch")
        elif f"#print axioms {theorem}" not in src:
            errors.append(f"{cid}: source lacks target axiom audit")
        if not isinstance(src, str) or digest(src.encode()) != row.get("source_sha256"):
            errors.append(f"{cid}: source hash mismatch")
        for key in ("stdout_sha256", "stderr_sha256"):
            value = row.get(key)
            if not isinstance(value, str) or len(value) != 64:
                errors.append(f"{cid}: malformed {key}")
        seconds = row.get("seconds")
        if (isinstance(seconds, bool) or not isinstance(seconds, (int, float))
                or not math.isfinite(seconds) or seconds < 0):
            errors.append(f"{cid}: invalid duration")
    if seen != IDS:
        errors.append(f"catalogue mismatch: missing {sorted(IDS - seen)}")
    by_id = {row.get("id"): row for row in cases if isinstance(row, dict)}
    catalogue = [
        {"id": cid, "expected": EXPECTED[cid],
         "source_sha256": by_id[cid].get("source_sha256")}
        for cid in ORDER if cid in by_id
    ]
    if digest(canonical(catalogue)) != env.get("catalogue_sha256"):
        errors.append("fixture catalogue digest mismatch")
    if not isinstance(env.get("toolchain"), dict) or not isinstance(env.get("limits"), dict):
        errors.append("toolchain identity or execution limits missing")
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
    print("Evidence structure and canonical digest: VALID")
    print("Digest:", doc["envelope_sha256"])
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
