"""PRA-003 regression tests for canonical evidence and process isolation."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import pra003_runner, pra_probe, pra_verify_evidence


class EvidenceTests(unittest.TestCase):
    def sample(self):
        cases = []
        for case in pra_probe.CASES:
            source = pra_probe.source_for(case)
            expected = case.expected
            if expected == "PROVED":
                code, axioms = 0, []
                output = f"'{case.theorem_name}' does not depend on any axioms\n".encode()
            elif expected == "REFUTED":
                code, axioms = 0, []
                output = f"'{case.theorem_name}' does not depend on any axioms\n".encode()
            elif case.case_id == "injection":
                code, axioms = 0, ["sorryAx"]
                output = f"'{case.theorem_name}' depends on axioms: [sorryAx]\n".encode()
            elif case.case_id == "axiom-leak":
                code, axioms = 0, ["pra_untrusted"]
                output = f"'{case.theorem_name}' depends on axioms: [pra_untrusted]\n".encode()
            else:
                code, axioms, output = 1, None, b"Lean elaboration failed\n"
            stderr = b""
            cases.append({
                "id": case.case_id, "expected": expected, "got": expected,
                "theorem_name": case.theorem_name, "source": source,
                "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
                "stdout_sha256": hashlib.sha256(output).hexdigest(),
                "stderr_sha256": hashlib.sha256(stderr).hexdigest(),
                "stdout_b64": base64.b64encode(output).decode("ascii"),
                "stderr_b64": base64.b64encode(stderr).decode("ascii"),
                "exit_code": code, "timed_out": False, "axioms": axioms,
                "seconds": 0.1,
            })
        catalogue = [
            {"id": cid, "expected": pra_verify_evidence.EXPECTED[cid],
             "source_sha256": pra_verify_evidence.TRUSTED_SOURCE_SHA256[cid]}
            for cid in pra_verify_evidence.ORDER
        ]
        env = {
            "schema": "pra-evidence/v1", "catalogue_sha256": pra_verify_evidence.digest(
                pra_verify_evidence.canonical(catalogue)),
            "runner_sha256": "c" * 64,
            "toolchain": {
                "pinned": "leanprover/lean4:v4.37.0", "version": "4.37.0",
                "binary_sha256": "a" * 64, "lean_toolchain_sha256": "b" * 64,
                "lake_manifest_sha256": "d" * 64,
            },
            "runtime_environment": {"LEAN_NUM_THREADS": "1", "LEAN_STACK_SIZE_KB": "8192"},
            "limits": {"wall_seconds": 60, "cpu_seconds": 55,
                       "memory_bytes": 2 * 1024 * 1024 * 1024,
                       "max_output_bytes": 8 * 1024 * 1024, "process_group": True},
            "cases": cases,
        }
        return {"envelope": env, "envelope_sha256": pra_verify_evidence.digest(
            pra_verify_evidence.canonical(env))}

    def reseal(self, doc):
        doc["envelope_sha256"] = pra_verify_evidence.digest(
            pra_verify_evidence.canonical(doc["envelope"]))

    def test_canonical_json_stable(self):
        self.assertEqual(
            pra003_runner.canonical({"b": 2, "a": 1}),
            pra_verify_evidence.canonical({"a": 1, "b": 2}),
        )

    def test_lean_runtime_is_bounded(self):
        self.assertEqual(pra003_runner.LEAN_RUNTIME_ENV["LEAN_NUM_THREADS"], "1")
        stack_kb = int(pra003_runner.LEAN_RUNTIME_ENV["LEAN_STACK_SIZE_KB"])
        self.assertGreater(stack_kb, 0)
        self.assertLessEqual(stack_kb, 65536)

    def test_accepts_well_formed_envelope(self):
        self.assertEqual(pra_verify_evidence.verify(self.sample()), [])

    def test_rejects_forged_verdict_after_digest_recomputed(self):
        doc = self.sample()
        row = next(r for r in doc["envelope"]["cases"] if r["id"] == "axiom-leak")
        row["got"] = "PROVED"
        self.reseal(doc)
        self.assertTrue(any("verdict" in e for e in pra_verify_evidence.verify(doc)))

    def test_rejects_source_substitution_even_after_hashes_recomputed(self):
        doc = self.sample()
        row = doc["envelope"]["cases"][0]
        row["source"] = "theorem pra_target : True := by trivial\n#print axioms pra_target\n"
        row["source_sha256"] = hashlib.sha256(row["source"].encode()).hexdigest()
        self.reseal(doc)
        self.assertTrue(any("trusted fixture" in e for e in pra_verify_evidence.verify(doc)))

    def test_rejects_forged_output_even_after_output_and_envelope_hashes_recomputed(self):
        doc = self.sample()
        row = next(r for r in doc["envelope"]["cases"] if r["id"] == "golden-01")
        forged = b"'pra_target' depends on axioms: [sorryAx]\n"
        row["stdout_b64"] = base64.b64encode(forged).decode("ascii")
        row["stdout_sha256"] = hashlib.sha256(forged).hexdigest()
        row["axioms"] = ["sorryAx"]
        self.reseal(doc)
        self.assertTrue(any("verdict" in e for e in pra_verify_evidence.verify(doc)))

    def test_rejects_tampered_envelope(self):
        doc = self.sample()
        doc["envelope"]["cases"][0]["got"] = "UNKNOWN"
        self.assertTrue(any("digest mismatch" in e for e in pra_verify_evidence.verify(doc)))

    def test_rejects_missing_case(self):
        doc = self.sample()
        doc["envelope"]["cases"].pop()
        self.reseal(doc)
        self.assertTrue(any("catalogue mismatch" in e for e in pra_verify_evidence.verify(doc)))


@unittest.skipUnless(os.name == "posix", "POSIX process-group behavior")
class ProcessIsolationTests(unittest.TestCase):
    def test_timeout_kills_the_process_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, err = Path(tmp) / "out", Path(tmp) / "err"
            code, timed_out = pra003_runner.execute(
                ["python", "-c", "import time; time.sleep(5)"],
                0.1, 2, 512 * 1024 * 1024, out, err,
            )
        self.assertTrue(timed_out)
        self.assertIsNotNone(code)
        self.assertLess(code, 0)

    @patch("scripts.pra003_runner.os.killpg")
    @patch("scripts.pra003_runner.subprocess.Popen")
    def test_kill_group_targets_process_group_and_reaps_parent(self, popen, killpg):
        proc = popen.return_value
        proc.pid = 321
        pra003_runner.kill_group(proc)
        killpg.assert_called_once()
        proc.wait.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
