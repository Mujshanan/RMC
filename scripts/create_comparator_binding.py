#!/usr/bin/env python3
"""Create the exact-byte manifest for all Lean Comparator pilot cases."""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path

CASES={"positive":"comparator.json","axiom":"comparator-axiom.json","mismatch":"comparator-mismatch.json"}
INVOCATION=["lake","comparator","--paranoid","--json"]

def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def module_path(root: Path, module: str) -> Path:
    if not isinstance(module,str) or not module or any(p in {"",".",".."} for p in module.split(".")):
        raise ValueError("invalid Lean module name")
    path=root.joinpath(*module.split(".")).with_suffix(".lean")
    path.resolve().relative_to(root.resolve())
    return path

def create_binding(root: Path, repository: str, commit: str) -> dict:
    configs={}; report_docs={}; report_hashes={}
    for case,filename in CASES.items():
        config_path=root/filename
        report_path=root/"artifacts"/f"comparator-{case}.json"
        config=json.loads(config_path.read_text(encoding="utf-8"))
        report=json.loads(report_path.read_text(encoding="utf-8"))
        report_config=report.get("report",{}).get("config",{})
        for key in ("challenge_module","solution_module","theorem_names","permitted_axioms"):
            if config.get(key)!=report_config.get(key):
                raise ValueError(f"{case}: report configuration does not match {filename} field {key}")
        configs[case]=config
        report_docs[case]=report
        report_hashes[case]=sha256(report_path)
    challenge_modules={case:configs[case]["challenge_module"] for case in CASES}
    if len(set(challenge_modules.values()))!=1:
        raise ValueError("Comparator cases do not share one exact challenge module")
    solution_modules={case:configs[case]["solution_module"] for case in CASES}
    return {
        "schema":"claim-court-comparator-binding/v1",
        "repository":repository,
        "commit":commit,
        "challenge_module":challenge_modules["positive"],
        "challenge_sha256":sha256(module_path(root,challenge_modules["positive"])),
        "solution_modules":solution_modules,
        "solution_sha256":{case:sha256(module_path(root,module)) for case,module in solution_modules.items()},
        "comparator_config_sha256":{case:sha256(root/filename) for case,filename in CASES.items()},
        "lake_manifest_sha256":sha256(root/"lake-manifest.json"),
        "lean_toolchain_sha256":sha256(root/"lean-toolchain"),
        "invocation":{case:INVOCATION[:2]+[f"--config={filename}"]+INVOCATION[2:] for case,filename in CASES.items()},
        "report_sha256":report_hashes,
    }

def main() -> int:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repository",required=True)
    p.add_argument("--commit",required=True)
    p.add_argument("--repo-root",type=Path,default=Path("."))
    p.add_argument("--output",type=Path,default=Path("artifacts/comparator-binding.json"))
    a=p.parse_args()
    if len(a.commit)!=40 or any(c not in "0123456789abcdef" for c in a.commit): p.error("--commit must be a 40-character lowercase Git SHA")
    try: binding=create_binding(a.repo_root.resolve(),a.repository,a.commit)
    except (OSError,ValueError,json.JSONDecodeError) as exc:
        p.error(str(exc))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(binding,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print("Comparator exact-byte binding manifest:",a.output)
    return 0
if __name__=="__main__": raise SystemExit(main())
