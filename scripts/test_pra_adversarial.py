"""Adversarial regression tests for the PRA-001 Lean admission runner."""
from __future__ import annotations

import subprocess
import unittest
from unittest.mock import patch

from scripts import pra_probe


class AxiomReportTests(unittest.TestCase):
    def test_accepts_exact_target_axiom_report(self):
        self.assertEqual(
            pra_probe.reported_axioms("'pra_target' depends on axioms: [propext]\n", "pra_target"),
            {"propext"},
        )

    def test_accepts_exact_target_no_axioms_report(self):
        self.assertEqual(
            pra_probe.reported_axioms("'pra_target' does not depend on any axioms\n", "pra_target"),
            set(),
        )

    def test_rejects_generic_no_axioms_text(self):
        self.assertIsNone(
            pra_probe.reported_axioms("does not depend on any axioms\n", "pra_target")
        )

    def test_rejects_report_for_different_declaration(self):
        self.assertIsNone(
            pra_probe.reported_axioms("'other' depends on axioms: []\n", "pra_target")
        )

    def test_rejects_trailing_forged_report(self):
        output = (
            "'pra_target' depends on axioms: [pra_untrusted]\n"
            "'pra_target' does not depend on any axioms\n"
        )
        self.assertIsNone(pra_probe.reported_axioms(output, "pra_target"))

    def test_rejects_malformed_axiom_list(self):
        self.assertIsNone(
            pra_probe.reported_axioms("'pra_target' depends on axioms: propext\n", "pra_target")
        )


class ProcessBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.case = pra_probe.Case(
            "mock-case", "PROVED", "True", "trivial", theorem_name="pra_target"
        )

    @patch("scripts.pra_probe.subprocess.run")
    def test_success_without_target_audit_is_rejected(self, run):
        run.return_value = subprocess.CompletedProcess(
            args=["lean"], returncode=0, stdout="does not depend on any axioms\n", stderr=""
        )
        row = pra_probe.run_case(self.case, ["lean"], 3)
        self.assertEqual(row["got"], "REJECT_FAIL")

    @patch("scripts.pra_probe.subprocess.run")
    def test_unexpected_axiom_is_rejected(self, run):
        run.return_value = subprocess.CompletedProcess(
            args=["lean"], returncode=0,
            stdout="'pra_target' depends on axioms: [pra_untrusted]\n", stderr=""
        )
        row = pra_probe.run_case(self.case, ["lean"], 3)
        self.assertEqual(row["got"], "REJECT_FAIL")

    @patch("scripts.pra_probe.subprocess.run")
    def test_sorry_axiom_is_rejected(self, run):
        run.return_value = subprocess.CompletedProcess(
            args=["lean"], returncode=0,
            stdout="'pra_target' depends on axioms: [sorryAx]\n", stderr=""
        )
        row = pra_probe.run_case(self.case, ["lean"], 3)
        self.assertEqual(row["got"], "REJECT_FAIL")

    @patch("scripts.pra_probe.subprocess.run")
    def test_nonzero_compiler_exit_is_unknown(self, run):
        run.return_value = subprocess.CompletedProcess(
            args=["lean"], returncode=1, stdout="", stderr="elaboration failed"
        )
        row = pra_probe.run_case(self.case, ["lean"], 3)
        self.assertEqual(row["got"], "UNKNOWN")

    @patch("scripts.pra_probe.subprocess.run")
    def test_timeout_is_unknown(self, run):
        run.side_effect = subprocess.TimeoutExpired(cmd=["lean"], timeout=3)
        row = pra_probe.run_case(self.case, ["lean"], 3)
        self.assertEqual(row["got"], "UNKNOWN")
        self.assertIn("timeout", row["detail"])


class EvidenceShapeTests(unittest.TestCase):
    def valid_rows(self):
        return [
            {
                "id": case.case_id,
                "expected": case.expected,
                "got": case.expected,
                "seconds": 0.01,
                "detail": "fixture",
            }
            for case in pra_probe.CASES
        ]

    def test_valid_complete_report(self):
        self.assertEqual(pra_probe.validate_results(self.valid_rows()), [])

    def test_rejects_missing_case(self):
        rows = self.valid_rows()[:-1]
        self.assertTrue(any("missing case ids" in e for e in pra_probe.validate_results(rows)))

    def test_rejects_duplicate_case(self):
        rows = self.valid_rows()
        rows.append(dict(rows[0]))
        self.assertTrue(any("duplicate case id" in e for e in pra_probe.validate_results(rows)))

    def test_rejects_fixture_expected_verdict_rewrite(self):
        rows = self.valid_rows()
        rows[0]["expected"] = "REFUTED"
        self.assertTrue(any("expected verdict" in e for e in pra_probe.validate_results(rows)))

    def test_rejects_forged_or_unknown_actual_verdict_label(self):
        rows = self.valid_rows()
        rows[0]["got"] = "CERTIFIED"
        errors = pra_probe.validate_results(rows)
        self.assertTrue(any("invalid actual verdict" in error for error in errors))

    def test_rejects_nonfinite_elapsed_time(self):
        rows = self.valid_rows()
        rows[0]["seconds"] = float("nan")
        self.assertTrue(any("elapsed time" in e for e in pra_probe.validate_results(rows)))

    def test_rejects_non_array_document(self):
        self.assertTrue(pra_probe.validate_results({"got": "PROVED"}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
