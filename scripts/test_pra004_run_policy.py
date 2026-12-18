from __future__ import annotations

import copy
import unittest

from scripts.pra004_run_policy import validate_run


class SourceRunPolicyTests(unittest.TestCase):
    def setUp(self):
        self.run = {
            "id": 123,
            "repository": {"full_name": "Mujshanan/RMC"},
            "path": ".github/workflows/pra-isolated-provenance.yml@refs/heads/feat/rmc-pra-003-isolation-provenance",
            "head_sha": "a" * 40,
            "head_branch": "feat/rmc-pra-003-isolation-provenance",
            "event": "push",
            "status": "completed",
            "conclusion": "success",
        }
        self.policy = {
            "expected_id": 123,
            "repository": "Mujshanan/RMC",
            "commit": "a" * 40,
            "branch": "feat/rmc-pra-003-isolation-provenance",
        }

    def test_accepts_exact_successful_pra_run(self):
        self.assertEqual(validate_run(self.run, kind="pra", **self.policy), [])

    def test_rejects_wrong_run_id(self):
        self.assertTrue(any("run ID" in e for e in validate_run(
            self.run, kind="pra", **dict(self.policy, expected_id=124)
        )))

    def test_rejects_wrong_workflow_even_same_commit(self):
        run = dict(self.run, path=self.run["path"].replace(
            "pra-isolated-provenance.yml", "untrusted.yml"
        ))
        self.assertTrue(any("workflow path" in e for e in validate_run(
            run, kind="pra", **self.policy
        )))

    def test_rejects_commit_branch_and_repository_mismatch(self):
        for changes, expected in [
            ({"head_sha": "b" * 40}, "commit"),
            ({"head_branch": "main"}, "branch"),
            ({"repository": {"full_name": "attacker/fork"}}, "repository"),
        ]:
            run = dict(self.run, **changes)
            self.assertTrue(any(expected in e for e in validate_run(
                run, kind="pra", **self.policy
            )))

    def test_rejects_pr_event_and_failed_run(self):
        for changes, expected in [
            ({"event": "pull_request"}, "event"),
            ({"status": "in_progress"}, "completed"),
            ({"conclusion": "failure"}, "succeed"),
        ]:
            run = dict(self.run, **changes)
            self.assertTrue(any(expected in e for e in validate_run(
                run, kind="pra", **self.policy
            )))

    def test_rejects_unknown_kind(self):
        self.assertTrue(validate_run(self.run, kind="other", **self.policy))


if __name__ == "__main__":
    unittest.main(verbosity=2)
