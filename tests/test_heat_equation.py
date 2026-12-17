# ruff: noqa: E501, E701, E702
import hashlib
import json
from pathlib import Path

import pytest

from rmc.heat_equation import (
    build_heat_payload,
    canonical,
    solve_heat_equation,
    verify_heat_payload,
)

FIX=Path(__file__).parents[1]/"fixtures"/"heat"
ART={"solver":b"rmc heat solver fixture v1","contract":b"u_t = alpha u_xx; x in [0,1]; zero Dirichlet; sin(pi*x) initial","config":b"nx=4;nt=4;alpha=0.1;dx=0.25;dt=0.05","environment":b"python=3.11;rust=stable;benchmark=ftcs-v1"}
def resign(p):
 p["payload_sha256"]=hashlib.sha256(canonical({k:v for k,v in p.items() if k!="payload_sha256"}).encode()).hexdigest()
def test_reference_solution_passes():
 p=build_heat_payload(solve_heat_equation(),ART)
 assert verify_heat_payload(p,ART)==(True,())
@pytest.mark.parametrize("case,reason",[("wrong_sign","discrete_pde_residual_exceeded"),("wrong_scale","initial_condition_mismatch"),("bad_initial","initial_condition_mismatch"),("bad_boundary","boundary_condition_mismatch"),("unstable","stability_limit_exceeded"),("grid_spacing","grid_spacing_mismatch")])
def test_shared_adversarial_catalogue(case,reason):
 cat=json.loads((FIX/"adversarial.json").read_text())
 assert any(x["id"]==case for x in cat["cases"])
 p=build_heat_payload(solve_heat_equation(),ART)
 if case=="wrong_sign":
  for row in p["solution"][1:]:
   for i in range(1,4): row[i]=format(-float(row[i]),".17g")
 elif case=="wrong_scale":
  for row in p["solution"]:
   for i in range(1,4): row[i]=format(1.1*float(row[i]),".17g")
 elif case=="bad_initial": p["solution"][0][2]="0.5"
 elif case=="bad_boundary": p["solution"][2][0]="0.01"
 elif case=="unstable": p["physics"]["dt"]="1"
 else: p["physics"]["dx"]="0.3"
 resign(p);ok,reasons=verify_heat_payload(p,ART)
 assert not ok and reason in reasons
def test_solver_rejects_unstable_configuration():
 with pytest.raises(ValueError,match="unstable"): solve_heat_equation(dt=1)

def test_numeric_solution_wire_value_is_rejected():
 p=build_heat_payload(solve_heat_equation(),ART)
 p["solution"][0][1]=1
 resign(p)
 with pytest.raises(ValueError,match="solution values must be decimal strings"):
  verify_heat_payload(p,ART)

def test_numeric_physics_wire_value_is_rejected():
 p=build_heat_payload(solve_heat_equation(),ART)
 p["physics"]["dt"]=0
 resign(p)
 with pytest.raises(ValueError,match="physics values must be decimal strings"):
  verify_heat_payload(p,ART)

@pytest.mark.parametrize(
    "field,value",
    [
        ("alpha", "0.2"),
        ("residual_tolerance", "1"),
        ("max_stability_number", "2"),
    ],
)
def test_verifier_rejects_payload_policy_relaxation(field, value):
    p = build_heat_payload(solve_heat_equation(), ART)
    p["physics"][field] = value
    resign(p)
    with pytest.raises(ValueError, match="verifier-pinned heat policy"):
        verify_heat_payload(p, ART)
