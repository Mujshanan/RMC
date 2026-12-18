#!/usr/bin/env python3
"""Run one PRA-003 fixture in a fresh process for runtime diagnosis."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from scripts.pra003_runner import (
    CASES,
    LEAN_RUNTIME_ENV,
    command,
    execute,
    host_diagnostics,
)
from scripts.pra_probe import source_for

case_id = os.environ.get("PRA003_CASE_ID", "axiom-leak")
case = next((item for item in CASES if item.case_id == case_id), None)
if case is None:
    raise SystemExit(f"unknown PRA-003 case: {case_id}")

print("HOST:", json.dumps(host_diagnostics(), sort_keys=True), flush=True)
print("CASE:", case.case_id, flush=True)
with tempfile.TemporaryDirectory(prefix="pra003-isolated-") as tmp:
    root = Path(tmp)
    src, out, err = root / "case.lean", root / "stdout", root / "stderr"
    src.write_text(source_for(case), encoding="utf-8")
    code, timed_out = execute(
        command() + [str(src)],
        60,
        55,
        2048 * 1024 * 1024,
        out,
        err,
        LEAN_RUNTIME_ENV,
    )
    stdout = out.read_text(errors="replace")
    stderr = err.read_text(errors="replace")
    print("EXIT:", code, "TIMEOUT:", timed_out)
    print("STDOUT:", stdout[-4000:])
    print("STDERR:", stderr[-4000:])
    if code != 0 or timed_out:
        raise SystemExit(1)
