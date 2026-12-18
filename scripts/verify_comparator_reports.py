#!/usr/bin/env python3
"""Validate the isolated Lean Comparator pilot reports."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

REQUIRED_PARANOID_KERNELS={"Lean default","Lean paranoid","con-leche","con-ron","lean4lean","nanoda"}
CASES={"positive":("accepted",None),"axiom":("failure","check_axioms"),"mismatch":("failure","compare_statements")}
EXPECTED_SOLUTION_MODULES={"positive":"PRAComparator.Solution","axiom":"PRAComparator.SolutionAxiom","mismatch":"PRAComparator.SolutionMismatch"}

def validate_report_documents(documents: dict[str,Any]) -> list[str]:
    errors=[]
    if set(documents)!=set(CASES):
        errors.append(f"report cases mismatch: missing={sorted(set(CASES)-set(documents))}, unknown={sorted(set(documents)-set(CASES))}")
        return errors
    challenge_module=None
    for case,(expected,failed_stage) in CASES.items():
        doc=documents[case]
        if not isinstance(doc,dict): errors.append(f"{case}: report must be an object"); continue
        if doc.get("judgement")!=expected: errors.append(f"{case}: expected {expected}, got {doc.get('judgement')!r}")
        if doc.get("sandboxed") is not True: errors.append(f"{case}: Comparator did not report sandboxed execution")
        report=doc.get("report")
        if not isinstance(report,dict): errors.append(f"{case}: missing step report"); continue
        cfg=report.get("config")
        if not isinstance(cfg,dict): errors.append(f"{case}: missing Comparator config")
        else:
            mod=cfg.get("challenge_module")
            if not isinstance(mod,str) or not mod: errors.append(f"{case}: missing challenge module identity")
            elif challenge_module is None: challenge_module=mod
            elif mod!=challenge_module: errors.append(f"{case}: challenge module differs across reports")
            if cfg.get("solution_module")!=EXPECTED_SOLUTION_MODULES[case]: errors.append(f"{case}: unexpected solution module")
            if cfg.get("theorem_names")!=["pra_target"]: errors.append(f"{case}: unexpected theorem identity")
            permitted=cfg.get("permitted_axioms")
            if not isinstance(permitted,list) or any(not isinstance(x,str) for x in permitted) or set(permitted)!={"propext","Quot.sound","Classical.choice"}:
                errors.append(f"{case}: unexpected permitted-axiom policy")
        kernels=report.get("kernel_reports",{})
        if case=="positive":
            if not isinstance(kernels,dict) or set(kernels)!=REQUIRED_PARANOID_KERNELS:
                errors.append(f"positive: required checker set mismatch: {sorted(kernels) if isinstance(kernels,dict) else 'invalid'}")
            elif any(not isinstance(v,dict) or v.get("judgement")!="success" for v in kernels.values()):
                errors.append("positive: one or more required checkers did not accept")
            for stage in ("resolve_dependencies","export_solution","export_challenge","build_solution","build_challenge","compare_statements","check_axioms"):
                value=report.get(stage)
                if not isinstance(value,dict) or value.get("judgement")!="success": errors.append(f"positive: required stage did not succeed: {stage}")
        else:
            for name in ("resolve_dependencies","export_solution","export_challenge","build_solution","build_challenge"):
                value=report.get(name)
                if not isinstance(value,dict) or value.get("judgement")!="success": errors.append(f"{case}: required pre-check stage did not succeed: {name}")
            stage=report.get(failed_stage)
            if not isinstance(stage,dict) or stage.get("judgement")!="failure": errors.append(f"{case}: expected rejection at {failed_stage}")
            else:
                output=stage.get("output"); message=output.get("str",{}).get("string","") if isinstance(output,dict) else ""
                expected_text="Illegal axiom detected: 'pra_untrusted'" if case=="axiom" else "Challenge and solution theorem statement do not match: 'pra_target'"
                if not isinstance(message,str) or expected_text not in message: errors.append(f"{case}: rejection reason does not match the expected attack")
            other="compare_statements" if case=="axiom" else "check_axioms"
            other_result="success" if case=="axiom" else "skipped"
            value=report.get(other)
            if not isinstance(value,dict) or value.get("judgement")!=other_result: errors.append(f"{case}: unexpected {other} result")
            if not isinstance(kernels,dict) or set(kernels)!=REQUIRED_PARANOID_KERNELS or any(not isinstance(v,dict) or v.get("judgement")!="skipped" for v in kernels.values()):
                errors.append(f"{case}: checker set missing or checkers ran after pre-kernel rejection")
    return errors

def main() -> int:
    docs={}
    for case in CASES:
        path=Path("artifacts")/f"comparator-{case}.json"
        try: docs[case]=json.loads(path.read_text(encoding="utf-8"))
        except (OSError,json.JSONDecodeError) as exc: print(f"INVALID {case}: {exc}"); return 1
    errors=validate_report_documents(docs)
    if errors:
        for error in errors: print("INVALID:",error)
        return 1
    print("VALID Comparator report bundle: positive accepted; axiom and mismatch candidates rejected")
    return 0
if __name__=="__main__": raise SystemExit(main())
