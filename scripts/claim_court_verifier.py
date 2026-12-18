#!/usr/bin/env python3
"""Fail-closed Claim Court adapter for attested PRA and Lean Comparator evidence."""
from __future__ import annotations
import argparse, hashlib, json, math, os, subprocess, sys, tarfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from scripts.verify_comparator_reports import CASES, validate_report_documents

class Verdict(str, Enum):
    PROVED="PROVED"; REFUTED="REFUTED"; UNKNOWN="UNKNOWN"; REJECT_FAIL="REJECT_FAIL"; ABSTAIN="ABSTAIN"
class Check(str, Enum):
    VALID="VALID"; INVALID="INVALID"; INCOMPLETE="INCOMPLETE"; NOT_RUN="NOT_RUN"
class ComparatorResult(str, Enum):
    PROOF_ACCEPTED="PROOF_ACCEPTED"; COUNTEREXAMPLE_ACCEPTED="COUNTEREXAMPLE_ACCEPTED"; REJECTED="REJECTED"; INCOMPLETE="INCOMPLETE"; ERROR="ERROR"; NOT_RUN="NOT_RUN"
class ResourceResult(str, Enum):
    WITHIN_BOUNDS="WITHIN_BOUNDS"; DECLARED_EXHAUSTION="DECLARED_EXHAUSTION"; BOUND_VIOLATION="BOUND_VIOLATION"; INCOMPLETE="INCOMPLETE"
class Subtype(str, Enum):
    PROOF_ACCEPTED="PROOF_ACCEPTED"; COUNTEREXAMPLE_VERIFIED="COUNTEREXAMPLE_VERIFIED"; MISSING_TRUSTED_DEFINITION="MISSING_TRUSTED_DEFINITION"; CLAIM_IDENTITY_MISMATCH="CLAIM_IDENTITY_MISMATCH"; CLAIM_BINDING_MISSING="CLAIM_BINDING_MISSING"; EVIDENCE_TAMPERED="EVIDENCE_TAMPERED"; ATTESTATION_NOT_ESTABLISHED="ATTESTATION_NOT_ESTABLISHED"; COMPARATOR_REJECTED="COMPARATOR_REJECTED"; CHECKER_INCOMPLETE="CHECKER_INCOMPLETE"; INDEPENDENT_REPLAY_MISSING="INDEPENDENT_REPLAY_MISSING"; REPLAY_MISMATCH="REPLAY_MISMATCH"; RESOURCE_EXHAUSTED="RESOURCE_EXHAUSTED"; RESOURCE_POLICY_VIOLATION="RESOURCE_POLICY_VIOLATION"; RESOURCE_PROFILE_INCOMPLETE="RESOURCE_PROFILE_INCOMPLETE"; ENVIRONMENT_FAILURE="ENVIRONMENT_FAILURE"

@dataclass(frozen=True)
class AdmissionEvidence:
    trusted_definition: Check
    claim_identity: Check
    evidence_integrity: Check
    comparator: ComparatorResult
    replay: Check
    resources: ResourceResult
@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    subtype: Subtype
    reason: str
    def as_dict(self): return {"verdict":self.verdict.value,"subtype":self.subtype.value,"reason":self.reason}

def decide(e: AdmissionEvidence) -> Decision:
    def d(v,s,r): return Decision(v,s,r)
    if e.claim_identity is Check.INVALID: return d(Verdict.REJECT_FAIL,Subtype.CLAIM_IDENTITY_MISMATCH,"Claim identity mismatch.")
    if e.evidence_integrity is Check.INVALID: return d(Verdict.REJECT_FAIL,Subtype.EVIDENCE_TAMPERED,"Evidence integrity or provenance failed.")
    if e.comparator is ComparatorResult.REJECTED: return d(Verdict.REJECT_FAIL,Subtype.COMPARATOR_REJECTED,"Comparator rejected this candidate.")
    if e.replay is Check.INVALID: return d(Verdict.REJECT_FAIL,Subtype.REPLAY_MISMATCH,"Independent replay disagreed.")
    if e.resources is ResourceResult.BOUND_VIOLATION: return d(Verdict.REJECT_FAIL,Subtype.RESOURCE_POLICY_VIOLATION,"Actual resource use exceeded policy.")
    if e.trusted_definition is not Check.VALID: return d(Verdict.ABSTAIN,Subtype.MISSING_TRUSTED_DEFINITION,"No trusted formal definition.")
    if e.claim_identity is not Check.VALID: return d(Verdict.UNKNOWN,Subtype.CLAIM_BINDING_MISSING,"Exact claim binding is missing.")
    if e.evidence_integrity is not Check.VALID: return d(Verdict.UNKNOWN,Subtype.ATTESTATION_NOT_ESTABLISHED,"Attestation is not established.")
    if e.comparator in {ComparatorResult.INCOMPLETE,ComparatorResult.ERROR,ComparatorResult.NOT_RUN}: return d(Verdict.UNKNOWN,Subtype.CHECKER_INCOMPLETE,"Authoritative checker did not complete.")
    if e.replay is not Check.VALID: return d(Verdict.UNKNOWN,Subtype.INDEPENDENT_REPLAY_MISSING,"Independent replay is missing.")
    if e.resources is ResourceResult.DECLARED_EXHAUSTION: return d(Verdict.UNKNOWN,Subtype.RESOURCE_EXHAUSTED,"Declared resource budget exhausted.")
    if e.resources is ResourceResult.INCOMPLETE: return d(Verdict.UNKNOWN,Subtype.RESOURCE_PROFILE_INCOMPLETE,"Actual CPU/memory use is not measured.")
    if e.comparator is ComparatorResult.PROOF_ACCEPTED: return d(Verdict.PROVED,Subtype.PROOF_ACCEPTED,"All six acceptance conditions passed.")
    if e.comparator is ComparatorResult.COUNTEREXAMPLE_ACCEPTED: return d(Verdict.REFUTED,Subtype.COUNTEREXAMPLE_VERIFIED,"A counterexample was independently checked.")
    return d(Verdict.UNKNOWN,Subtype.ENVIRONMENT_FAILURE,"No admissible conclusion.")

def _pairs(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise ValueError(f"duplicate JSON key: {k}")
        out[k]=v
    return out
def parse_json_no_duplicates(raw: bytes):
    return json.loads(raw.decode("utf-8"),object_pairs_hook=_pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError(f"non-finite JSON: {x}")))

def evaluate_comparator_reports(documents):
    errors=validate_report_documents(documents)
    if errors: raise ValueError("Invalid Comparator reports: "+"; ".join(errors))
    return {"positive":ComparatorResult.PROOF_ACCEPTED,"axiom":ComparatorResult.REJECTED,"mismatch":ComparatorResult.REJECTED}

def load_comparator_bundle(path: Path):
    expected={f"artifacts/comparator-{case}.json" for case in CASES} | {"artifacts/comparator-binding.json"}; docs={}
    try:
        with tarfile.open(path,"r:gz") as tar:
            members=tar.getmembers(); names=[m.name for m in members]
            if set(names)!=expected or len(names)!=len(expected): raise ValueError("Comparator bundle membership mismatch")
            if sum(m.size for m in members)>24*1024*1024: raise ValueError("Comparator bundle exceeds 24 MiB")
            for m in members:
                if not m.isfile() or m.size>8*1024*1024: raise ValueError("Invalid Comparator bundle member")
                stream=tar.extractfile(m)
                if stream is None: raise ValueError("Cannot read Comparator bundle member")
                case=Path(m.name).stem.removeprefix("comparator-"); raw=stream.read(); doc=parse_json_no_duplicates(raw)
                if not isinstance(doc,dict): raise ValueError("Comparator bundle member must be an object")
                docs["_binding" if case=="binding" else case]=doc
                if case!="binding": docs.setdefault("_report_hashes",{})[case]=hashlib.sha256(raw).hexdigest()
    except (tarfile.TarError,OSError) as exc: raise ValueError(f"Invalid Comparator bundle: {exc}") from exc
    binding=docs.get("_binding")
    if not isinstance(binding,dict) or binding.get("schema")!="claim-court-comparator-binding/v1": raise ValueError("Missing or invalid Comparator binding manifest")
    reports={k:v for k,v in docs.items() if k not in {"_binding","_report_hashes"}}
    outcomes=evaluate_comparator_reports(reports)
    docs["_reports"]=reports
    return outcomes,docs

def verify_pra_document(doc):
    from scripts.pra_verify_evidence import verify
    return verify(doc)

def classify_resource_profile(doc):
    env=doc.get("envelope") if isinstance(doc,dict) else None
    if not isinstance(env,dict): return ResourceResult.INCOMPLETE
    limits,cases=env.get("limits"),env.get("cases")
    if not isinstance(limits,dict) or not isinstance(cases,list) or not cases: return ResourceResult.INCOMPLETE
    wall,cpu_lim,mem_lim=limits.get("wall_seconds"),limits.get("cpu_seconds"),limits.get("memory_bytes")
    if any(isinstance(x,bool) or not isinstance(x,int) or x<=0 for x in (wall,cpu_lim,mem_lim)): return ResourceResult.INCOMPLETE
    for row in cases:
        if not isinstance(row,dict) or not isinstance(row.get("timed_out"),bool): return ResourceResult.INCOMPLETE
        if row["timed_out"]: return ResourceResult.DECLARED_EXHAUSTION
        elapsed,code=row.get("seconds"),row.get("exit_code")
        if isinstance(code,bool) or not isinstance(code,int) or isinstance(elapsed,bool) or not isinstance(elapsed,(int,float)) or not math.isfinite(elapsed) or elapsed<0: return ResourceResult.INCOMPLETE
        if elapsed>wall: return ResourceResult.BOUND_VIOLATION
        cpu,mem=row.get("cpu_seconds_used"),row.get("peak_memory_bytes")
        if isinstance(cpu,bool) or not isinstance(cpu,(int,float)) or isinstance(mem,bool) or not isinstance(mem,int): return ResourceResult.INCOMPLETE
        if not math.isfinite(cpu) or cpu<0 or mem<0: return ResourceResult.INCOMPLETE
        if cpu>cpu_lim or mem>mem_lim: return ResourceResult.BOUND_VIOLATION
    return ResourceResult.WITHIN_BOUNDS

def check_definition(root,docs):
    cfg=docs["positive"].get("report",{}).get("config",{}); mod=cfg.get("challenge_module") if isinstance(cfg,dict) else None
    if not isinstance(mod,str) or not mod or any(p in {"",".",".."} for p in mod.split(".")): return Check.INVALID
    path=root.joinpath(*mod.split(".")).with_suffix(".lean")
    try: path.resolve().relative_to(root.resolve())
    except ValueError: return Check.INVALID
    return Check.VALID if path.is_file() else Check.INCOMPLETE

def check_claim_binding(root,docs,bundle,repository,commit):
    binding=docs.get("_binding") if isinstance(docs,dict) else None
    if not isinstance(binding,dict): return Check.INCOMPLETE
    reports=docs.get("_reports",{})
    configs={"positive":"comparator.json","axiom":"comparator-axiom.json","mismatch":"comparator-mismatch.json"}
    case_configs={case:reports.get(case,{}).get("report",{}).get("config",{}) for case in CASES}
    positive_cfg=case_configs["positive"]
    def safe_module_hash(module):
        if not isinstance(module,str) or not module or any(p in {"",".",".."} for p in module.split(".")): return None
        path=root.joinpath(*module.split(".")).with_suffix(".lean")
        try:
            path.resolve().relative_to(root.resolve())
            return hashlib.sha256(path.read_bytes()).hexdigest()
        except (OSError,ValueError): return None
    def file_hash(path):
        try: return hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError: return None
    solution_modules={case:case_configs[case].get("solution_module") for case in CASES}
    solution_hashes={case:safe_module_hash(module) for case,module in solution_modules.items()}
    config_hashes={case:file_hash(root/filename) for case,filename in configs.items()}
    config_consistency=True
    for case,filename in configs.items():
        try: source_config=parse_json_no_duplicates((root/filename).read_bytes())
        except (OSError,ValueError,json.JSONDecodeError): config_consistency=False; continue
        report_config=case_configs[case]
        if not isinstance(source_config,dict) or not isinstance(report_config,dict):
            config_consistency=False
            continue
        for key in ("challenge_module","solution_module","theorem_names","permitted_axioms"):
            if source_config.get(key)!=report_config.get(key): config_consistency=False
    invocations={case:["lake","comparator",f"--config={filename}","--paranoid","--json"] for case,filename in configs.items()}
    expected={
        "schema":"claim-court-comparator-binding/v1",
        "repository":repository,
        "commit":commit,
        "challenge_module":positive_cfg.get("challenge_module"),
        "challenge_sha256":safe_module_hash(positive_cfg.get("challenge_module")),
        "solution_modules":solution_modules,
        "solution_sha256":solution_hashes,
        "comparator_config_sha256":config_hashes,
        "lake_manifest_sha256":file_hash(root/"lake-manifest.json"),
        "lean_toolchain_sha256":file_hash(root/"lean-toolchain"),
        "invocation":invocations,
        "report_sha256":docs.get("_report_hashes",{}),
    }
    if (not config_consistency or any(v is None for v in expected.values())
            or any(v is None for v in solution_hashes.values())
            or any(v is None for v in config_hashes.values())): return Check.INCOMPLETE
    return Check.VALID if binding==expected else Check.INVALID

def verify_attestation(path,repo,workflow,source_ref,commit):
    identity=f"https://github.com/{repo}/{workflow}@{source_ref}"
    cmd=["gh","attestation","verify",str(path),"--repo",repo,"--cert-identity",identity,"--source-ref",source_ref,"--source-digest",commit,"--cert-oidc-issuer","https://token.actions.githubusercontent.com","--predicate-type","https://slsa.dev/provenance/v1","--format","json"]
    try: result=subprocess.run(cmd,capture_output=True,text=True,timeout=90,check=False)
    except (OSError,subprocess.TimeoutExpired): return Check.INCOMPLETE
    if result.returncode: return Check.INVALID
    try: parsed=json.loads(result.stdout)
    except json.JSONDecodeError: return Check.INVALID
    return Check.VALID if isinstance(parsed,list) and parsed else Check.INVALID

def run(args):
    root=args.repo_root.resolve(); comparator,docs=load_comparator_bundle(args.comparator_bundle)
    pra=parse_json_no_duplicates(args.pra_evidence.read_bytes()); errors=verify_pra_document(pra)
    pra_att=cmp_att=Check.NOT_RUN
    if errors: integrity=Check.INVALID
    else:
        pra_att=verify_attestation(args.pra_evidence,args.repository,args.pra_signer_workflow,args.source_ref,args.commit)
        cmp_att=verify_attestation(args.comparator_bundle,args.repository,args.comparator_signer_workflow,args.source_ref,args.commit)
        integrity=Check.INVALID if Check.INVALID in {pra_att,cmp_att} else Check.VALID if pra_att is cmp_att is Check.VALID else Check.INCOMPLETE
    env=pra.get("envelope",{}) if isinstance(pra,dict) else {}
    if not isinstance(env,dict): env={}
    if not env.get("repository") or not env.get("commit"):
        if integrity is Check.VALID: integrity=Check.INCOMPLETE
    elif env["repository"]!=args.repository or env["commit"]!=args.commit: integrity=Check.INVALID
    evidence=AdmissionEvidence(check_definition(root,docs),check_claim_binding(root,docs,args.comparator_bundle,args.repository,args.commit),integrity,comparator["positive"],Check.NOT_RUN,classify_resource_profile(pra))
    decision=decide(evidence)
    cases={"positive":decision.as_dict(),"axiom":Decision(Verdict.REJECT_FAIL,Subtype.COMPARATOR_REJECTED,"Unauthorized axiom candidate rejected.").as_dict(),"mismatch":Decision(Verdict.REJECT_FAIL,Subtype.CLAIM_IDENTITY_MISMATCH,"Statement-substitution candidate rejected; not a mathematical refutation.").as_dict()}
    return {"schema":"claim-court-decision/v1","repository":args.repository,"commit":args.commit,"acceptance_conditions":{"C1_trusted_definition":evidence.trusted_definition.value,"C2_exact_claim_identity":evidence.claim_identity.value,"C3_evidence_integrity_and_attestation":evidence.evidence_integrity.value,"C4_authoritative_comparator":evidence.comparator.value,"C5_independent_replay":evidence.replay.value,"C6_resource_bound_compliance":evidence.resources.value},"attestations":{"pra_evidence":pra_att.value,"comparator_bundle":cmp_att.value},"pra_evidence_errors":errors,"comparator_cases":{k:v.value for k,v in comparator.items()},"case_decisions":cases,"decision":decision.as_dict(),"limitations":["Binding covers the pilot direct source modules; general transitive import/source closure is not yet implemented.","Independent replay is not implemented.","Current PRA-003 evidence lacks actual CPU and peak-memory measurements.","Current Comparator controls do not contain a verified counterexample."]}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--pra-evidence",type=Path,required=True); p.add_argument("--comparator-bundle",type=Path,required=True); p.add_argument("--repo-root",type=Path,default=Path(".")); p.add_argument("--repository",default=os.getenv("GITHUB_REPOSITORY","Mujshanan/RMC")); p.add_argument("--commit",default=os.getenv("GITHUB_SHA","")); p.add_argument("--source-ref",required=True); p.add_argument("--pra-signer-workflow",default=".github/workflows/pra-isolated-provenance.yml"); p.add_argument("--comparator-signer-workflow",default=".github/workflows/pra-comparator.yml"); p.add_argument("--output",type=Path,default=Path("artifacts/claim-court-decision.json")); a=p.parse_args()
    if len(a.commit)!=40 or any(c not in "0123456789abcdef" for c in a.commit): p.error("--commit must be a 40-character lowercase Git SHA")
    if not a.source_ref.startswith("refs/heads/"): p.error("--source-ref must identify a branch ref")
    try: report=run(a)
    except (OSError,ValueError,json.JSONDecodeError) as exc: print(f"CLAIM COURT INPUT INVALID: {exc}",file=sys.stderr); return 2
    a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(report,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print("Claim Court:",report["decision"]["verdict"],report["decision"]["subtype"])
    for k,v in report["case_decisions"].items(): print(f"{k}: {v['verdict']} ({v['subtype']})")
    return 0 if report["decision"]["verdict"] in {"UNKNOWN","ABSTAIN"} else 1
if __name__=="__main__": raise SystemExit(main())
