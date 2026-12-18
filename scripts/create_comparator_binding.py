#!/usr/bin/env python3
"""Create the exact-byte manifest for a completed Lean Comparator run."""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path

CASES=("positive","axiom","mismatch")
INVOCATION=["lake","comparator","--config=comparator.json","--paranoid","--json"]

def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def module_path(root: Path, module: str) -> Path:
    if not isinstance(module,str) or not module or any(p in {"",".",".."} for p in module.split(".")):
        raise ValueError("invalid Lean module name")
    path=root.joinpath(*module.split(".")).with_suffix(".lean")
    path.resolve().relative_to(root.resolve())
    return path

def create_binding(root: Path, repository: str, commit: str) -> dict:
    config=json.loads((root/"comparator.json").read_text(encoding="utf-8"))
    challenge=config.get("challenge_module")
    solution=config.get("solution_module")
    if not isinstance(challenge,str) or not isinstance(solution,str):
        raise ValueError("Comparator config must identify challenge and solution modules")
    report_hashes={}
    for case in CASES:
        report=root/"artifacts"/f"comparator-{case}.json"
        report_hashes[case]=sha256(report)
    return {
        "schema":"claim-court-comparator-binding/v1",
        "repository":repository,
        "commit":commit,
        "challenge_module":challenge,
        "challenge_sha256":sha256(module_path(root,challenge)),
        "solution_module":solution,
        "solution_sha256":sha256(module_path(root,solution)),
        "comparator_config_sha256":sha256(root/"comparator.json"),
        "lake_manifest_sha256":sha256(root/"lake-manifest.json"),
        "lean_toolchain_sha256":sha256(root/"lean-toolchain"),
        "invocation":INVOCATION,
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
