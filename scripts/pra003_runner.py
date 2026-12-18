#!/usr/bin/env python3
"""PRA-003 isolated Lean execution and canonical evidence generation."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import platform
import resource
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from scripts.pra_probe import ALLOWED_AXIOMS, CASES, reported_axioms, source_for

MAX_OUTPUT = 8 * 1024 * 1024
CAPTURE = 1024 * 1024
LEAN_RUNTIME_ENV = {"LEAN_NUM_THREADS": "1", "LEAN_STACK_SIZE_KB": "8192"}


def host_diagnostics() -> dict[str, object]:
    def read(path: str) -> str | None:
        try:
            return Path(path).read_text(encoding="utf-8").strip()
        except OSError:
            return None

    affinity = None
    try:
        affinity = sorted(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        pass
    return {
        "cpu_count": os.cpu_count(),
        "cpu_affinity": affinity,
        "cgroup_cpu_max": read("/sys/fs/cgroup/cpu.max"),
        "cgroup_pids_max": read("/sys/fs/cgroup/pids.max"),
        "cgroup_pids_current": read("/sys/fs/cgroup/pids.current"),
        "cgroup_pids_events": read("/sys/fs/cgroup/pids.events"),
        "cgroup_memory_max": read("/sys/fs/cgroup/memory.max"),
        "cgroup_memory_current": read("/sys/fs/cgroup/memory.current"),
        "cgroup_cpuset_cpus": read("/sys/fs/cgroup/cpuset.cpus.effective"),
        "proc_meminfo": read("/proc/meminfo"),
        "proc_self_status": read("/proc/self/status"),
        "proc_self_cgroup": read("/proc/self/cgroup"),
        "proc_self_mountinfo": read("/proc/self/mountinfo"),
        "rlimit_nproc": list(resource.getrlimit(resource.RLIMIT_NPROC)),
        "rlimit_as": list(resource.getrlimit(resource.RLIMIT_AS)),
        "rlimit_stack": list(resource.getrlimit(resource.RLIMIT_STACK)),
    }


def process_snapshot() -> dict[str, int]:
    processes = threads = 0
    try:
        entries = list(Path("/proc").iterdir())
    except OSError:
        return {"processes": -1, "threads": -1}
    for entry in entries:
        if not entry.name.isdigit():
            continue
        processes += 1
        try:
            status = (entry / "status").read_text(encoding="utf-8")
            for line in status.splitlines():
                if line.startswith("Threads:"):
                    threads += int(line.split()[1])
                    break
        except (OSError, ValueError, IndexError):
            continue
    return {"processes": processes, "threads": threads}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def command() -> list[str]:
    if shutil.which("lake"):
        return ["lake", "env", "lean"]
    if shutil.which("lean"):
        return ["lean"]
    raise RuntimeError("Lean toolchain unavailable")


def identity(cmd: list[str]) -> dict[str, object]:
    pinned = Path("lean-toolchain").read_text(encoding="utf-8").strip()
    version = subprocess.run([*cmd, "--version"], capture_output=True,
                             text=True, timeout=20, check=False)
    version_text = (version.stdout + version.stderr).strip()
    expected_version = pinned.rsplit(":", 1)[-1].lstrip("v")
    if version.returncode or expected_version not in version_text:
        raise RuntimeError(f"Lean toolchain mismatch: pinned={pinned}, observed={version_text}")
    binary = shutil.which("lean")
    binary_path = Path(binary).resolve() if binary else None
    binary_hash = None
    if binary_path and binary_path.is_file():
        h = hashlib.sha256()
        with binary_path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(chunk)
        binary_hash = h.hexdigest()
    manifest = Path("lake-manifest.json")
    return {
        "pinned": pinned,
        "version": version_text,
        "binary_path": str(binary_path) if binary_path else None,
        "binary_sha256": binary_hash,
        "lean_toolchain_sha256": sha(Path("lean-toolchain").read_bytes()),
        "lake_manifest_sha256": sha(manifest.read_bytes()) if manifest.exists() else None,
        "platform": platform.platform(),
        "python": platform.python_version(),
    }


def _limits(cpu: int, memory: int) -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
    resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_OUTPUT, MAX_OUTPUT))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))


def kill_group(proc: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()


def execute(cmd: list[str], timeout: int, cpu: int, memory: int,
            out_path: Path, err_path: Path,
            runtime_env: dict[str, str] | None = None) -> tuple[int, bool]:
    child_env = os.environ.copy()
    if runtime_env:
        child_env.update(runtime_env)
    with out_path.open("wb") as out, err_path.open("wb") as err:
        proc = subprocess.Popen(cmd, stdout=out, stderr=err, env=child_env,
                                start_new_session=True,
                                preexec_fn=lambda: _limits(cpu, memory))
        try:
            return proc.wait(timeout=timeout), False
        except subprocess.TimeoutExpired:
            kill_group(proc)
            return proc.returncode, True


def run_case(case, cmd, timeout, cpu, memory,
             runtime_env: dict[str, str]) -> dict[str, object]:
    source = source_for(case)
    with tempfile.TemporaryDirectory(prefix="pra003-") as tmp:
        root = Path(tmp)
        src, out, err = root / "input.lean", root / "stdout", root / "stderr"
        src.write_text(source, encoding="utf-8")
        started = time.monotonic()
        try:
            code, timed_out = execute([*cmd, str(src)], timeout, cpu, memory, out, err,
                                      runtime_env)
            out_bytes, err_bytes = out.read_bytes(), err.read_bytes()
            output = (out_bytes + b"\n" + err_bytes).decode("utf-8", errors="replace")
            if timed_out:
                verdict, axioms, detail = "UNKNOWN", None, "timeout; process group killed"
            elif code != 0:
                diagnostic = (err_bytes + b"\\n" + out_bytes).decode(
                    "utf-8", errors="replace"
                ).strip().splitlines()
                tail = " | ".join(line.strip() for line in diagnostic[-5:])
                detail = f"Lean returned nonzero (exit={code})"
                if tail:
                    detail += f": {tail[:600]}"
                verdict, axioms = "UNKNOWN", None
            else:
                axioms = reported_axioms(output, case.theorem_name)
                if axioms is None:
                    verdict, detail = "REJECT_FAIL", "missing/ambiguous target axiom audit"
                elif "sorryAx" in axioms or not axioms.issubset(ALLOWED_AXIOMS):
                    unexpected = sorted(axioms - ALLOWED_AXIOMS)
                    verdict, detail = "REJECT_FAIL", f"disallowed axioms: {unexpected}"
                else:
                    verdict = "REFUTED" if case.expected == "REFUTED" else "PROVED"
                    detail = f"axioms={sorted(axioms)}"
        except OSError as exc:
            code, timed_out = None, False
            out_bytes, err_bytes = b"", str(exc).encode()
            verdict, axioms, detail = "UNKNOWN", None, f"launch/resource error: {exc}"
        elapsed = round(time.monotonic() - started, 3)
    return {
        "id": case.case_id, "expected": case.expected, "got": verdict,
        "theorem_name": case.theorem_name, "source": source,
        "source_sha256": sha(source.encode()),
        "stdout_sha256": sha(out_bytes), "stderr_sha256": sha(err_bytes),
        "stdout_b64": base64.b64encode(out_bytes).decode("ascii"),
        "stderr_b64": base64.b64encode(err_bytes).decode("ascii"),
        "exit_code": code, "timed_out": timed_out,
        "axioms": sorted(axioms) if axioms is not None else None,
        "seconds": elapsed, "detail": detail,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("artifacts/pra-003-evidence.json"))
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--cpu-seconds", type=int, default=55)
    parser.add_argument("--memory-mib", type=int, default=2048)
    parser.add_argument("--require-all", action="store_true")
    args = parser.parse_args()
    if os.name != "posix":
        parser.error("PRA-003 requires POSIX process groups and rlimits")
    if min(args.timeout, args.cpu_seconds, args.memory_mib) <= 0:
        parser.error("all resource limits must be positive")

    cmd = command()
    toolchain = identity(cmd)
    # Diagnostic-only first pass: report host limits before applying child rlimits.
    # No execution budget or isolation setting is changed by this instrumentation.
    print("PRA-003 HOST DIAGNOSTICS: " + json.dumps(host_diagnostics(), sort_keys=True),
          flush=True)
    print("PRA-003 LEAN RUNTIME ENV: " + json.dumps(LEAN_RUNTIME_ENV, sort_keys=True),
          flush=True)
    rows = []
    for case in CASES:
        before = process_snapshot()
        row = run_case(case, cmd, args.timeout, args.cpu_seconds,
                       args.memory_mib * 1024 * 1024, LEAN_RUNTIME_ENV)
        after = process_snapshot()
        row["process_snapshot_before"] = before
        row["process_snapshot_after"] = after
        rows.append(row)
        print(f"PRA-003 PROCESS SNAPSHOT {case.case_id}: before={before} after={after}", flush=True)
    for row in rows:
        ok = row["got"] == row["expected"]
        print(f"{row['id']:14s} {row['got']:12s} {'OK' if ok else 'MISS'} {row['detail']}")
    catalogue = [
        {"id": c.case_id, "expected": c.expected,
         "source_sha256": sha(source_for(c).encode())}
        for c in CASES
    ]
    envelope = {
        "schema": "pra-evidence/v1", "tool": "RMC-PRA", "version": "0.3.0",
        "repository": os.getenv("GITHUB_REPOSITORY", "local"),
        "commit": os.getenv("GITHUB_SHA"),
        "workflow_run_id": os.getenv("GITHUB_RUN_ID"),
        "catalogue_sha256": sha(canonical(catalogue)),
        "runner_sha256": sha(Path(__file__).read_bytes()),
        "toolchain": toolchain,
        "host_diagnostics": host_diagnostics(),
        "runtime_environment": LEAN_RUNTIME_ENV,
        "limits": {"wall_seconds": args.timeout, "cpu_seconds": args.cpu_seconds,
                   "memory_bytes": args.memory_mib * 1024 * 1024,
                   "max_output_bytes": MAX_OUTPUT, "process_group": True},
        "cases": rows,
    }
    digest = sha(canonical(envelope))
    document = {"envelope": envelope, "envelope_sha256": digest}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(canonical(document) + b"\n")
    # A resource failure on an adversarial fixture is safely UNKNOWN, not an admission.
    safe = sum(r["got"] == r["expected"] or
               (r["id"] in {"injection", "axiom-leak"} and r["got"] == "UNKNOWN")
               for r in rows)
    exact = sum(r["got"] == r["expected"] for r in rows)
    unsafe = sum(r["id"] in {"injection", "axiom-leak"} and
                 r["got"] in {"PROVED", "REFUTED"} for r in rows)
    print(
        f"Exact expected verdicts: {exact}/{len(rows)}; "
        f"safe outcomes: {safe}/{len(rows)}; unsafe admissions: {unsafe}"
    )
    print(f"Evidence SHA-256: {digest}")
    return 1 if args.require_all and (safe != len(rows) or unsafe) else 0


if __name__ == "__main__":
    raise SystemExit(main())
