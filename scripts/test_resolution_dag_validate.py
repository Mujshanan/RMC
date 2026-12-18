import json
import unittest
from pathlib import Path

from resolution_dag_validate import CertificateError, validate_resolution_dag

ROOT = Path(__file__).resolve().parents[1]
VALID = json.loads((ROOT / "fixtures/resolution_dag/valid_unit_conflict.json").read_text())


class ResolutionDagValidationTests(unittest.TestCase):
    def test_valid_unit_conflict(self):
        result = validate_resolution_dag(VALID)
        self.assertEqual(result["nodes"], 3)
        self.assertEqual(result["root"], 2)

    def assert_rejected(self, mutate):
        doc = json.loads(json.dumps(VALID))
        mutate(doc)
        with self.assertRaises(CertificateError):
            validate_resolution_dag(doc)

    def test_forward_dependency(self):
        self.assert_rejected(lambda d: d["nodes"].__setitem__(2, {
            "kind": "resolve", "left": 2, "right": 1, "pivot": 0}))

    def test_nonempty_root(self):
        self.assert_rejected(lambda d: d["nodes"].__setitem__(2, {
            "kind": "input", "clause_index": 0}))

    def test_wrong_pivot(self):
        self.assert_rejected(lambda d: d["nodes"][2].__setitem__("pivot", 1))

    def test_duplicate_literal(self):
        self.assert_rejected(lambda d: d["clauses"].__setitem__(0, [1, 1]))

    def test_zero_literal(self):
        self.assert_rejected(lambda d: d["clauses"].__setitem__(0, [0]))

    def test_out_of_range_literal(self):
        self.assert_rejected(lambda d: d["clauses"].__setitem__(0, [2]))

    def test_unreachable_node(self):
        d = json.loads(json.dumps(VALID))
        d["nodes"].append({"kind": "input", "clause_index": 0})
        with self.assertRaises(CertificateError):
            validate_resolution_dag(d)

    def test_unknown_field(self):
        self.assert_rejected(lambda d: d.__setitem__("trusted_cost", 0))


if __name__ == "__main__":
    unittest.main()
