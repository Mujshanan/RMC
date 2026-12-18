# ruff: noqa: E501, E701, E702
"""Python producer and mirror verifier for the finite-grid FTCS heat benchmark."""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from typing import Any

ARTIFACT_NAMES = ("solver", "contract", "config", "environment")
TOP_KEYS = {"schema_version", "physics", "grid", "solution", "bindings", "complete", "payload_sha256"}

_DECIMAL_PATTERN = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\\.[0-9]+)?(?:[eE][+-]?[0-9]+)?\\Z")


def _parse_decimal(value: str) -> float:
    if not isinstance(value, str) or not _DECIMAL_PATTERN.fullmatch(value):
        raise ValueError("invalid decimal string grammar")
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("decimal string must be finite")
    return parsed


def canonical(value: Any) -> str:
    def check(x: Any) -> None:
        if isinstance(x, float): raise ValueError("floating-point JSON numbers are forbidden")
        if isinstance(x, int) and not isinstance(x, bool) and (x < -(2**63) or x > 2**64 - 1):
            raise ValueError("JSON integer is outside the interoperable i64/u64 range")
        if isinstance(x, dict):
            for k, v in x.items():
                if not isinstance(k, str): raise ValueError("JSON keys must be strings")
                check(v)
        elif isinstance(x, list):
            for v in x: check(v)
        elif x is not None and not isinstance(x, (str, int, bool)): raise ValueError("unsupported JSON value")
    check(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

def _strict_integer(token: str) -> int:
    if token == "-0":
        raise ValueError("negative-zero integer encoding is forbidden")
    value = int(token)
    if value < -(2**63) or value > 2**64 - 1:
        raise ValueError("JSON integer is outside the interoperable i64/u64 range")
    return value


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _digest(p: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical({k:v for k,v in p.items() if k != "payload_sha256"}).encode()).hexdigest()

def solve_heat_equation(nx: int = 4, nt: int = 4, alpha: float = .1, dx: float = .25, dt: float = .05) -> list[list[float]]:
    if nx < 2 or nt < 1 or min(alpha, dx, dt) <= 0: raise ValueError("invalid grid or parameters")
    r = alpha*dt/(dx*dx)
    if r > .5: raise ValueError("unstable FTCS configuration")
    rows = [[math.sin(math.pi*i/nx) for i in range(nx+1)]]
    rows[0][0] = rows[0][-1] = 0.0
    for _ in range(nt):
        p=rows[-1]; q=[0.0]*(nx+1)
        for i in range(1,nx): q[i]=p[i]+r*(p[i-1]-2*p[i]+p[i+1])
        rows.append(q)
    return rows

def build_heat_payload(values: list[list[float]], artifacts: Mapping[str, bytes], *, alpha=.1, dx=.25, dt=.05) -> dict[str, Any]:
    if set(artifacts) != set(ARTIFACT_NAMES): raise ValueError("artifact set mismatch")
    nx=len(values[0])-1; nt=len(values)-1
    if nx<2 or nt<1 or any(len(row)!=nx+1 for row in values): raise ValueError("invalid solution shape")
    p={
      "schema_version":1,
      "physics":{"alpha":format(alpha,".17g"),"dx":format(dx,".17g"),"dt":format(dt,".17g"),
        "residual_tolerance":"1e-12","initial_tolerance":"1e-10","boundary_tolerance":"1e-12","grid_tolerance":"1e-12","max_stability_number":"0.5"},
      "grid":{"nx":nx,"nt":nt},
      "solution":[[format(float(x),".17g") for x in row] for row in values],
      "bindings":{f"{k}_sha256":hashlib.sha256(artifacts[k]).hexdigest() for k in ARTIFACT_NAMES},
      "complete":True
    }
    p["payload_sha256"]=_digest(p)
    return p

def verify_heat_payload(payload: Mapping[str, Any] | str, artifacts: Mapping[str, bytes]) -> tuple[bool, tuple[str,...]]:
    if isinstance(payload,str): payload=json.loads(payload, object_pairs_hook=_unique_object, parse_int=_strict_integer)
    if not isinstance(payload,dict) or set(payload)!=TOP_KEYS: raise ValueError("payload key set mismatch")
    if payload["schema_version"]!=1 or isinstance(payload["schema_version"],bool): raise ValueError("unsupported schema")
    if payload["payload_sha256"]!=_digest(payload): raise ValueError("payload digest mismatch")
    if set(artifacts)!=set(ARTIFACT_NAMES): raise ValueError("artifact set mismatch")
    reasons=[]
    b=payload["bindings"]
    if not isinstance(b,dict) or set(b)!={f"{k}_sha256" for k in ARTIFACT_NAMES}: raise ValueError("binding schema mismatch")
    for k in ARTIFACT_NAMES:
        if b[f"{k}_sha256"]!=hashlib.sha256(artifacts[k]).hexdigest(): reasons.append(f"artifact_binding_mismatch:{k}")
    ph=payload["physics"]; g=payload["grid"]; rows=payload["solution"]
    if set(ph)!={"alpha","dx","dt","residual_tolerance","initial_tolerance","boundary_tolerance","grid_tolerance","max_stability_number"}: raise ValueError("physics schema mismatch")
    if set(g)!={"nx","nt"}: raise ValueError("grid schema mismatch")
    nx,nt=g["nx"],g["nt"]
    if not isinstance(nx,int) or isinstance(nx,bool) or not isinstance(nt,int) or isinstance(nt,bool) or nx<2 or nt<1 or (nx+1)*(nt+1)>1_000_000: raise ValueError("invalid or oversized grid")
    if any(not isinstance(value, str) for value in ph.values()): raise ValueError("physics values must be decimal strings")
    alpha,dx,dt,rt,it,bt,gt,mr=(_parse_decimal(ph[k]) for k in ("alpha","dx","dt","residual_tolerance","initial_tolerance","boundary_tolerance","grid_tolerance","max_stability_number"))
    if not all(math.isfinite(x) for x in (alpha,dx,dt,rt,it,bt,gt,mr)) or min(alpha,dx,dt)<=0 or min(rt,it,bt,gt,mr)<0: raise ValueError("invalid numeric contract")
    if (alpha, rt, it, bt, gt, mr) != (0.1, 1e-12, 1e-10, 1e-12, 1e-12, 0.5):
        raise ValueError("payload differs from verifier-pinned heat policy")
    if not isinstance(rows,list) or len(rows)!=nt+1 or any(not isinstance(row,list) or len(row)!=nx+1 for row in rows): raise ValueError("solution shape mismatch")
    if any(not isinstance(x, str) for row in rows for x in row): raise ValueError("solution values must be decimal strings")
    u=[[_parse_decimal(x) for x in row] for row in rows]
    if any(not math.isfinite(x) for row in u for x in row): raise ValueError("non-finite solution")
    r=alpha*dt/(dx*dx)
    if abs(dx-1.0/nx)>gt: reasons.append("grid_spacing_mismatch")
    if r>mr: reasons.append("stability_limit_exceeded")
    if any(abs(u[0][i]-math.sin(math.pi*i/nx))>it for i in range(nx+1)): reasons.append("initial_condition_mismatch")
    if any(abs(row[0])>bt or abs(row[-1])>bt for row in u): reasons.append("boundary_condition_mismatch")
    residual=max((abs(u[n+1][i]-(u[n][i]+r*(u[n][i-1]-2*u[n][i]+u[n][i+1]))) for n in range(nt) for i in range(1,nx)),default=0.0)
    if residual>rt: reasons.append("discrete_pde_residual_exceeded")
    if not isinstance(payload["complete"],bool): raise ValueError("complete must be boolean")
    if not payload["complete"]: reasons.append("incomplete_certificate")
    return not reasons,tuple(reasons)
