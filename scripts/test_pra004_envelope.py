from __future__ import annotations

import copy
import unittest

from scripts import pra004_envelope as pra


class EnvelopeTests(unittest.TestCase):
    def setUp(self):
        self.artifacts = {role: f"fixture:{role}".encode() for role in pra.ROLES}
        self.identity = {
            "repository": "Mujshanan/RMC",
            "commit": "a" * 40,
            "ref": "refs/heads/feat/rmc-pra-003-isolation-provenance",
            "workflow": ".github/workflows/pra-admission.yml",
        }
        env = {
            "schema": pra.SCHEMA,
            "envelope_version": 1,
            "identity": dict(self.identity),
            "challenge_bundle": {
                "id": "pra-fixture-catalogue",
                "version": "1",
                "theorem_names": ["pra_target", "pra_refute"],
                "permitted_axioms": ["propext", "Classical.choice", "Quot.sound"],
            },
            "artifacts": {
                role: {"sha256": pra.sha256(raw), "size_bytes": len(raw)}
                for role, raw in self.artifacts.items()
            },
        }
        self.document = {
            "envelope": env,
            "envelope_sha256": pra.sha256(pra.canonical(env)),
        }

    def reseal(self):
        self.document["envelope_sha256"] = pra.sha256(
            pra.canonical(self.document["envelope"])
        )

    def test_accepts_exact_bound_artifacts_and_identity(self):
        self.assertEqual(
            pra.verify(self.document, self.artifacts, self.identity), []
        )

    def test_rejects_artifact_substitution_after_resealing(self):
        changed = dict(self.artifacts)
        changed["solution_bundle"] = b"substituted proof"
        self.assertTrue(any(
            "artifact" in error
            for error in pra.verify(self.document, changed, self.identity)
        ))

    def test_rejects_wrong_trusted_commit(self):
        trusted = dict(self.identity, commit="b" * 40)
        self.assertTrue(any(
            "identity mismatch" in error
            for error in pra.verify(self.document, self.artifacts, trusted)
        ))

    def test_rejects_missing_artifact_role(self):
        doc = copy.deepcopy(self.document)
        del doc["envelope"]["artifacts"]["challenge_bundle"]
        self.assertTrue(any(
            "artifact roles" in error
            for error in pra.verify(doc, self.artifacts, self.identity)
        ))

    def test_rejects_unknown_schema_field(self):
        doc = copy.deepcopy(self.document)
        doc["envelope"]["unreviewed"] = True
        self.assertTrue(any(
            "keys mismatch" in error
            for error in pra.verify(doc, self.artifacts, self.identity)
        ))

    def test_rejects_duplicate_json_keys(self):
        raw = b'{"envelope":{},"envelope":{},"envelope_sha256":"' + b"0" * 64 + b'"}'
        with self.assertRaises(pra.EnvelopeError):
            pra.parse_json(raw)

    def test_rejects_non_finite_json(self):
        with self.assertRaises(pra.EnvelopeError):
            pra.parse_json(b'{"value":NaN}')


if __name__ == "__main__":
    unittest.main(verbosity=2)
