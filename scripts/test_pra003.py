"""PRA-003 regression tests for canonical evidence and process isolation."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import pra003_runner, pra_verify_evidence


class EvidenceTests(unittest.TestCase):
    def sample(self):
        return {
            "schema": "pra-evidence/v1",
            "toolchain": {"pinned": "leanprover/lean4:v4.37.0"},
            "limits": {"process_group": True},
            "cases": [{
                "id": cid, "expected": pra_verify_evidence.EXPECTED[cid],
                "got": pra_verify_evidence.EXPECTED[cid], "theorem_name": "x",
                "source": "theorem x : True := by trivial\\n#print axioms x",
                "source_sha256": pra_verify_evidence.digest(
                    b"theorem x : True := by trivial\\n#print axioms x"),
                "stdout_sha256": "a" * 64, "stderr_sha256": "b" * 64, "seconds": 0.1,
            } for cid in sorted(pra_verify_evidence.IDS)],
        }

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

    def test_host_diagnostics_are_json_serializable(self):
        import json
        diagnostics = pra003_runner.host_diagnostics()
        self.assertIn("cpu_count", diagnostics)
        self.assertIn("cgroup_pids_max", diagnostics)
        json.dumps(diagnostics, allow_nan=False)

    def test_accepts_well_formed_envelope(self):
        env = self.sample()
        catalogue = [
            {"id": cid, "expected": pra_verify_evidence.EXPECTED[cid],
             "source_sha256": next(r["source_sha256"] for r in env["cases"] if r["id"] == cid)}
            for cid in pra_verify_evidence.ORDER
        ]
        env["catalogue_sha256"] = pra_verify_evidence.digest(
            pra_verify_evidence.canonical(catalogue))
        doc = {"envelope": env, "envelope_sha256": pra_verify_evidence.digest(
            pra_verify_evidence.canonical(env))}
        self.assertEqual(pra_verify_evidence.verify(doc), [])

    def test_rejects_forged_verdict_even_with_recomputed_digest(self):
        env = self.sample()
        env["cases"][0]["got"] = "UNKNOWN"
        catalogue = [
            {"id": cid, "expected": pra_verify_evidence.EXPECTED[cid],
             "source_sha256": next(r["source_sha256"] for r in env["cases"] if r["id"] == cid)}
            for cid in pra_verify_evidence.ORDER
        ]
        env["catalogue_sha256"] = pra_verify_evidence.digest(
            pra_verify_evidence.canonical(catalogue))
        doc = {"envelope": env, "envelope_sha256": pra_verify_evidence.digest(
            pra_verify_evidence.canonical(env))}
        errors = pra_verify_evidence.verify(doc)
        self.assertTrue(any("actual verdict" in error for error in errors))
    def test_rejects_tampered_envelope(self):
        env = self.sample()
        doc = {"envelope": env, "envelope_sha256": "0" * 64}
        self.assertTrue(any("digest mismatch" in e for e in pra_verify_evidence.verify(doc)))

    def test_rejects_source_tampering_even_with_recomputed_envelope_digest(self):
        env = self.sample()
        env["cases"][0]["source"] = "changed"
        doc = {"envelope": env, "envelope_sha256": pra_verify_evidence.digest(
            pra_verify_evidence.canonical(env))}
        self.assertTrue(any("source hash mismatch" in e for e in pra_verify_evidence.verify(doc)))

    def test_rejects_missing_case(self):
        env = self.sample()
        env["cases"].pop()
        doc = {"envelope": env, "envelope_sha256": pra_verify_evidence.digest(
            pra_verify_evidence.canonical(env))}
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
