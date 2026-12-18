#!/usr/bin/env python3
"""Run one PRA-003 fixture in a fresh process to diagnose repeat-run failures."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.pra003_runner import CASES, command, execute, host_diagnostics, LEAN_RUNTIME_ENV
from scripts.pra_probe import source_for
import tempfile

case = next(c for c in CASES if c.case_id == "axiom-leak")
print("HOST:", json.dumps(host_diagnostics(), sort_keys=True), flush=True)
print("CASE:", case.case_id, flush=True)
with tempfile.TemporaryDirectory(prefix="pra003-isolated-") as tmp:
    root = Path(tmp)
    src, out, err = root / "case.lean", root / "stdout", root / "stderr"
    src.write_text(source_for(case), encoding="utf-8")
    code, timed_out = execute(command() + [str(src)], 60, 55, 2048 * 1024 * 1024,
                              out, err, LEAN_RUNTIME_ENV)
    stdout, stderr = out.read_text(errors="replace"), err.read_text(errors="replace")
    print("EXIT:", code, "TIMEOUT:", timed_out)
    print("STDOUT:", stdout[-4000:])
    print("STDERR:", stderr[-4000:])
    if code != 0 or timed_out:
        raise SystemExit(1)
