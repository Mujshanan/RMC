import io, json, tarfile, tempfile, unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch
from scripts.claim_court_verifier import (
    AdmissionEvidence, Check, ComparatorResult, ResourceResult, Subtype, Verdict,
    decide, evaluate_comparator_reports, load_comparator_bundle,
    parse_json_no_duplicates, classify_resource_profile, verify_attestation, run,
)
from scripts.create_comparator_binding import create_binding

KERNELS={"Lean default","Lean paranoid","con-leche","con-ron","lean4lean","nanoda"}
def stage(j): return {"judgement":j,"output":{"str":{"string":""}}}
def docs():
    cfg={"challenge_module":"PRAComparator.Challenge","theorem_names":["pra_target"],"permitted_axioms":["propext","Quot.sound","Classical.choice"]}
    common={k:stage("success") for k in ("resolve_dependencies","export_solution","export_challenge","build_solution","build_challenge")}
    pos={"version":"0.1.0","sandboxed":True,"judgement":"accepted","report":dict(common,kernel_reports={k:stage("success") for k in KERNELS},compare_statements=stage("success"),check_axioms=stage("success"),config=dict(cfg,solution_module="PRAComparator.Solution"))}
    ax={"version":"0.1.0","sandboxed":True,"judgement":"failure","report":dict(common,kernel_reports={k:stage("skipped") for k in KERNELS},compare_statements=stage("success"),check_axioms={"judgement":"failure","output":{"str":{"string":"Illegal axiom detected: 'pra_untrusted'"}}},config=dict(cfg,solution_module="PRAComparator.SolutionAxiom"))}
    mm={"version":"0.1.0","sandboxed":True,"judgement":"failure","report":dict(common,kernel_reports={k:stage("skipped") for k in KERNELS},compare_statements={"judgement":"failure","output":{"str":{"string":"Challenge and solution theorem statement do not match: 'pra_target'"}}},check_axioms=stage("skipped"),config=dict(cfg,solution_module="PRAComparator.SolutionMismatch"))}
    return {"positive":pos,"axiom":ax,"mismatch":mm}

def prepare_fixture(root,d):
    (root/"PRAComparator").mkdir()
    (root/"artifacts").mkdir()
    (root/"PRAComparator/Challenge.lean").write_text("theorem pra_target : True := by sorry")
    modules={"positive":"Solution","axiom":"SolutionAxiom","mismatch":"SolutionMismatch"}
    config_files={"positive":"comparator.json","axiom":"comparator-axiom.json","mismatch":"comparator-mismatch.json"}
    for case,mod in modules.items():
        (root/"PRAComparator"/f"{mod}.lean").write_text("theorem pra_target : True := by trivial")
        cfg=d[case]["report"]["config"]
        payload={k:cfg[k] for k in ("challenge_module","solution_module","theorem_names","permitted_axioms")}
        (root/config_files[case]).write_text(json.dumps(payload))
        (root/"artifacts"/f"comparator-{case}.json").write_text(json.dumps(d[case]))
    (root/"lake-manifest.json").write_text("{}")
    (root/"lean-toolchain").write_text("leanprover/lean4:v4.37.0")
def evidence(**kw):
    x=dict(trusted_definition=Check.VALID,claim_identity=Check.VALID,evidence_integrity=Check.VALID,comparator=ComparatorResult.PROOF_ACCEPTED,replay=Check.VALID,resources=ResourceResult.WITHIN_BOUNDS); x.update(kw); return AdmissionEvidence(**x)

class ClaimCourtTests(unittest.TestCase):
    def test_six_valid_conditions_prove(self): self.assertEqual(decide(evidence()).verdict,Verdict.PROVED)
    def test_only_verified_counterexample_refutes(self): self.assertEqual(decide(evidence(comparator=ComparatorResult.COUNTEREXAMPLE_ACCEPTED)).verdict,Verdict.REFUTED)
    def test_fail_closed_precedence(self):
        cases=[({"claim_identity":Check.INVALID},Verdict.REJECT_FAIL,Subtype.CLAIM_IDENTITY_MISMATCH),({"evidence_integrity":Check.INVALID},Verdict.REJECT_FAIL,Subtype.EVIDENCE_TAMPERED),({"comparator":ComparatorResult.REJECTED},Verdict.REJECT_FAIL,Subtype.COMPARATOR_REJECTED),({"replay":Check.INVALID},Verdict.REJECT_FAIL,Subtype.REPLAY_MISMATCH),({"resources":ResourceResult.BOUND_VIOLATION},Verdict.REJECT_FAIL,Subtype.RESOURCE_POLICY_VIOLATION),({"trusted_definition":Check.INVALID},Verdict.ABSTAIN,Subtype.MISSING_TRUSTED_DEFINITION),({"claim_identity":Check.INCOMPLETE},Verdict.UNKNOWN,Subtype.CLAIM_BINDING_MISSING),({"evidence_integrity":Check.INCOMPLETE},Verdict.UNKNOWN,Subtype.ATTESTATION_NOT_ESTABLISHED),({"comparator":ComparatorResult.INCOMPLETE},Verdict.UNKNOWN,Subtype.CHECKER_INCOMPLETE),({"replay":Check.NOT_RUN},Verdict.UNKNOWN,Subtype.INDEPENDENT_REPLAY_MISSING),({"resources":ResourceResult.DECLARED_EXHAUSTION},Verdict.UNKNOWN,Subtype.RESOURCE_EXHAUSTED),({"resources":ResourceResult.INCOMPLETE},Verdict.UNKNOWN,Subtype.RESOURCE_PROFILE_INCOMPLETE)]
        for changes,v,s in cases:
            with self.subTest(changes=changes): self.assertEqual((decide(evidence(**changes)).verdict,decide(evidence(**changes)).subtype),(v,s))
    def test_comparator_reports_classify_attacks_as_rejections(self):
        self.assertEqual(evaluate_comparator_reports(docs()),{"positive":ComparatorResult.PROOF_ACCEPTED,"axiom":ComparatorResult.REJECTED,"mismatch":ComparatorResult.REJECTED})
    def test_mismatch_is_not_refutation(self): self.assertIsNot(evaluate_comparator_reports(docs())["mismatch"],ComparatorResult.COUNTEREXAMPLE_ACCEPTED)
    def test_missing_checker_fails(self):
        d=docs(); del d["positive"]["report"]["kernel_reports"]["nanoda"]
        with self.assertRaises(ValueError): evaluate_comparator_reports(d)
    def test_wrong_axiom_failure_reason_fails(self):
        d=docs(); d["axiom"]["report"]["check_axioms"]["output"]["str"]["string"]="build failed"
        with self.assertRaises(ValueError): evaluate_comparator_reports(d)
    def test_duplicate_json_keys_fail(self):
        with self.assertRaisesRegex(ValueError,"duplicate JSON key"): parse_json_no_duplicates(b'{"x":1,"x":2}')
    def test_attested_tarball_membership_and_reports(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"r.tar.gz"
            with tarfile.open(path,"w:gz") as t:
                for k,v in docs().items():
                    raw=json.dumps(v).encode(); info=tarfile.TarInfo(f"artifacts/comparator-{k}.json"); info.size=len(raw); t.addfile(info,io.BytesIO(raw))
                raw=json.dumps({"schema":"claim-court-comparator-binding/v1"}).encode(); info=tarfile.TarInfo("artifacts/comparator-binding.json"); info.size=len(raw); t.addfile(info,io.BytesIO(raw))
            result,loaded=load_comparator_bundle(path); self.assertEqual(result["positive"],ComparatorResult.PROOF_ACCEPTED); self.assertIn("_binding",loaded); self.assertEqual(set(loaded["_reports"]),set(docs()))
    def test_current_pra_measurements_remain_incomplete(self):
        d={"envelope":{"limits":{"wall_seconds":60,"cpu_seconds":55,"memory_bytes":2**31},"cases":[{"seconds":.2,"timed_out":False}]}}
        self.assertIs(classify_resource_profile(d),ResourceResult.INCOMPLETE)
    def test_timeout_is_unknown_and_overrun_is_rejected(self):
        base={"limits":{"wall_seconds":60,"cpu_seconds":55,"memory_bytes":2**31}}
        self.assertIs(classify_resource_profile({"envelope":dict(base,cases=[{"seconds":60,"timed_out":True,"exit_code":-9}])}),ResourceResult.DECLARED_EXHAUSTION)
        self.assertIs(classify_resource_profile({"envelope":dict(base,cases=[{"seconds":2,"timed_out":False,"exit_code":0,"cpu_seconds_used":56,"peak_memory_bytes":1}])}),ResourceResult.BOUND_VIOLATION)
    def test_attestation_pins_identity_ref_and_commit(self):
        from types import SimpleNamespace
        with patch("scripts.claim_court_verifier.subprocess.run",return_value=SimpleNamespace(returncode=0,stdout="[{}]")) as call:
            result=verify_attestation(Path("x"),"Mujshanan/RMC",".github/workflows/pra-comparator.yml","refs/heads/feat/rmc-pra-003-isolation-provenance","a"*40)
        self.assertIs(result,Check.VALID); self.assertIn("--cert-identity",call.call_args.args[0]); self.assertIn("--source-digest",call.call_args.args[0])
    def test_current_integration_stays_unknown(self):
        d=docs()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            prepare_fixture(root,d)
            binding=create_binding(root,"Mujshanan/RMC","a"*40)
            bundle=root/"r.tar.gz"
            with tarfile.open(bundle,"w:gz") as t:
                for k,v in d.items():
                    raw=json.dumps(v).encode(); info=tarfile.TarInfo(f"artifacts/comparator-{k}.json"); info.size=len(raw); t.addfile(info,io.BytesIO(raw))
                raw=json.dumps(binding).encode(); info=tarfile.TarInfo("artifacts/comparator-binding.json"); info.size=len(raw); t.addfile(info,io.BytesIO(raw))
            pra=root/"pra.json"; pra.write_text(json.dumps({"envelope":{"repository":"Mujshanan/RMC","commit":"a"*40,"limits":{"wall_seconds":60,"cpu_seconds":55,"memory_bytes":2**31},"cases":[{"seconds":.2,"timed_out":False}]}}))
            args=Namespace(repo_root=root,comparator_bundle=bundle,pra_evidence=pra,repository="Mujshanan/RMC",commit="a"*40,source_ref="refs/heads/feat/rmc-pra-003-isolation-provenance",pra_signer_workflow=".github/workflows/pra-isolated-provenance.yml",comparator_signer_workflow=".github/workflows/pra-comparator.yml")
            with patch("scripts.claim_court_verifier.verify_pra_document",return_value=[]),patch("scripts.claim_court_verifier.verify_attestation",return_value=Check.VALID): report=run(args)
        self.assertEqual(report["decision"]["verdict"],"UNKNOWN")
        self.assertEqual(report["acceptance_conditions"]["C2_exact_claim_identity"],"VALID")
        self.assertEqual(report["acceptance_conditions"]["C5_independent_replay"],"NOT_RUN")
        self.assertEqual(report["acceptance_conditions"]["C6_resource_bound_compliance"],"INCOMPLETE")

    def test_exact_byte_binding_detects_adversarial_solution_swap(self):
        d=docs()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); prepare_fixture(root,d)
            binding=create_binding(root,"Mujshanan/RMC","a"*40)
            import hashlib
            loaded={"_binding":binding,"_reports":d,"_report_hashes":{k:hashlib.sha256((root/"artifacts"/f"comparator-{k}.json").read_bytes()).hexdigest() for k in d}}
            from scripts.claim_court_verifier import check_claim_binding
            (root/"PRAComparator/SolutionAxiom.lean").write_text("theorem pra_target : True := by trivial -- changed")
            self.assertIs(check_claim_binding(root,loaded,Path("bundle"),"Mujshanan/RMC","a"*40),Check.INVALID)

    def test_exact_byte_binding_detects_statement_swap(self):
        d=docs()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); prepare_fixture(root,d)
            binding=create_binding(root,"Mujshanan/RMC","a"*40)
            from scripts.claim_court_verifier import check_claim_binding
            import hashlib
            loaded={"_binding":binding,"_reports":d,"_report_hashes":{k:hashlib.sha256((root/"artifacts"/f"comparator-{k}.json").read_bytes()).hexdigest() for k in d}}
            (root/"PRAComparator/Challenge.lean").write_text("theorem pra_target : False := by sorry")
            self.assertIs(check_claim_binding(root,loaded,Path("bundle"),"Mujshanan/RMC","a"*40),Check.INVALID)

if __name__=="__main__": unittest.main(verbosity=2)
