"""Untrusted producer-side validator for resolution-dag/v1.

This is a convenience validator for RMC output, NOT the trusted VDC checker.
VDC must independently parse, admit, price, authenticate, and verify certificates.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class CertificateError(ValueError):
    pass


def _canonical_clause(clause: Any, variables: int, where: str) -> tuple[int, ...]:
    if not isinstance(clause, list):
        raise CertificateError(f"{where}: clause must be an array")
    if any(type(x) is not int for x in clause):
        raise CertificateError(f"{where}: literals must be integers")
    if any(x == 0 for x in clause):
        raise CertificateError(f"{where}: zero is not a literal")
    if any(abs(x) > variables for x in clause):
        raise CertificateError(f"{where}: literal outside variable range")
    if len(set(clause)) != len(clause):
        raise CertificateError(f"{where}: duplicate literal")
    if clause != sorted(clause, key=lambda x: (abs(x), x < 0)):
        raise CertificateError(f"{where}: clause is not canonically sorted")
    return tuple(clause)


def validate_resolution_dag(doc: Any) -> dict[str, int]:
    if not isinstance(doc, dict):
        raise CertificateError("document must be an object")
    required = {"schema", "variables", "clauses", "nodes", "root"}
    if set(doc) != required:
        raise CertificateError("missing or unknown top-level fields")
    if doc["schema"] != "resolution-dag/v1":
        raise CertificateError("unsupported schema")
    n = doc["variables"]
    if type(n) is not int or n < 0:
        raise CertificateError("variables must be a nonnegative integer")
    if not isinstance(doc["clauses"], list) or not isinstance(doc["nodes"], list):
        raise CertificateError("clauses and nodes must be arrays")
    if not doc["nodes"]:
        raise CertificateError("nodes must not be empty")

    inputs = [
        _canonical_clause(c, n, f"clauses[{i}]")
        for i, c in enumerate(doc["clauses"])
    ]
    nodes: list[tuple[int, ...]] = []
    edges: list[tuple[int, ...]] = []

    for i, node in enumerate(doc["nodes"]):
        if not isinstance(node, dict) or "kind" not in node:
            raise CertificateError(f"nodes[{i}]: malformed node")
        if node["kind"] == "input":
            if set(node) != {"kind", "clause_index"}:
                raise CertificateError(f"nodes[{i}]: malformed input node")
            j = node["clause_index"]
            if type(j) is not int or not 0 <= j < len(inputs):
                raise CertificateError(f"nodes[{i}]: input clause index out of range")
            nodes.append(inputs[j])
            edges.append(())
        elif node["kind"] == "resolve":
            if set(node) != {"kind", "left", "right", "pivot"}:
                raise CertificateError(f"nodes[{i}]: malformed resolution node")
            left, right, pivot = node["left"], node["right"], node["pivot"]
            if any(type(x) is not int for x in (left, right, pivot)):
                raise CertificateError(f"nodes[{i}]: indices and pivot must be integers")
            if not (0 <= left < i and 0 <= right < i):
                raise CertificateError(f"nodes[{i}]: dependencies must be earlier nodes")
            if not (0 <= pivot < n):
                raise CertificateError(f"nodes[{i}]: pivot outside variable range")
            p = pivot + 1
            a, b = nodes[left], nodes[right]
            if p not in a or -p not in b:
                if -p not in a or p not in b:
                    raise CertificateError(f"nodes[{i}]: complementary pivot missing")
                a, b = b, a
            resolvent = set(a) - {p}
            resolvent |= set(b) - {-p}
            if any(-lit in resolvent for lit in resolvent):
                raise CertificateError(f"nodes[{i}]: tautological resolvent rejected")
            clause = tuple(sorted(resolvent, key=lambda x: (abs(x), x < 0)))
            nodes.append(clause)
            edges.append((left, right))
        else:
            raise CertificateError(f"nodes[{i}]: unknown node kind")

    root = doc["root"]
    if type(root) is not int or not 0 <= root < len(nodes):
        raise CertificateError("root index out of range")
    if nodes[root] != ():
        raise CertificateError("root clause is not empty")

    reachable: set[int] = set()
    stack = [root]
    while stack:
        i = stack.pop()
        if i not in reachable:
            reachable.add(i)
            stack.extend(edges[i])
    if len(reachable) != len(nodes):
        raise CertificateError("unreachable nodes are not permitted in v1")

    literal_count = sum(len(c) for c in inputs) + sum(len(c) for c in nodes)
    dependency_count = sum(len(e) for e in edges)
    return {
        "variables": n,
        "nodes": len(nodes),
        "reachable_nodes": len(reachable),
        "literal_count": literal_count,
        "dependency_count": dependency_count,
        "root": root,
    }


def load_and_validate(path: str | Path) -> dict[str, int]:
    # Python's standard json parser accepts duplicate object keys. Reject them.
    def no_duplicate_keys(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise CertificateError(f"duplicate JSON key: {key}")
            out[key] = value
        return out

    with Path(path).open("r", encoding="utf-8") as f:
        doc = json.load(f, object_pairs_hook=no_duplicate_keys)
    return validate_resolution_dag(doc)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("certificate")
    args = parser.parse_args()
    print(json.dumps(load_and_validate(args.certificate), sort_keys=True))
