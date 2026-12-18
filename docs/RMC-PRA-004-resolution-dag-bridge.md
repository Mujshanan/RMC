# RMC-PRA-004 — Resolution-DAG certificate bridge

Status: contract and producer-side admission boundary drafted; trusted VDC checker integration and Lean soundness proof pending.

## Ownership

- RMC is the untrusted proposer and serializer. It may construct resolution DAG candidates using fixed-order, min-product, energy-guided, or other heuristics.
- VDC is the trusted bounded certificate court. It owns parsing limits, canonical cost, receipt authentication, fuel-bounded checking, and the final decision.
- Comparator remains responsible for exact theorem/challenge identity where the claim is a Lean theorem.
- This bridge does not move VDC internals into RMC and does not make proposer output trusted.

## Certificate format: resolution-dag/v1

A certificate contains:
- schema identifier and variable count;
- the exact CNF input (or a digest-bound reference to a separately admitted CNF bundle);
- an ordered array of nodes;
- node kinds `input` and `resolve`;
- resolution nodes that reference two strictly earlier node indices and a pivot variable;
- a root node index.

A valid proof requires:
1. all indices are in range;
2. every dependency index is strictly smaller than its consumer index;
3. input nodes exactly identify clauses in the admitted CNF;
4. each resolution node is the canonical resolvent of its two parents on the declared pivot;
5. tautological resolvents are rejected in v1 (the producer must normalize or use a later explicitly versioned rule);
6. the root clause is empty;
7. all nodes are reachable from the root, or unused nodes are charged and explicitly permitted by policy.

Literal encoding is signed integer `±(variable+1)`; zero is forbidden. A clause is a sorted list of unique signed literals. A CNF is a list of clauses. Duplicate literal and variable-range checks are mandatory. The canonical encoding and digest are defined over exact UTF-8 canonical JSON bytes, not parsed-and-reserialized external artifacts.

## Resolution rule

For pivot variable `p`, parent clauses must contain opposite signs of p. The resolvent is the sorted set union of both parents after removing those two pivot literals. If either parent lacks its required pivot literal, the step is invalid.

The checker must verify this rule itself. The proposer’s `valid`, `sound`, or cost fields are never authoritative.

## Admission order

The VDC adapter must preserve the Energy Court V2 order:

1. **Raw transport limit before decoding.** Reject input exceeding a trusted byte cap before JSON parsing.
2. **Canonical structural admission.** Parse with duplicate-key rejection; validate schema, integer bounds, node count, total literal count, dependency count, and canonical cost. No certificate checker runs before this stage.
3. **Receipt authentication.** Verify the signed receipt over the canonical digest and challenge identity using trusted keys.
4. **Fuel-bounded verification.** Check nodes in topological order; fuel is consumed per visited node and per literal operation. The checker is never called for an over-budget certificate.
5. **Decision record.** COMMIT only for a valid empty-root proof; ABSTAIN for invalid, unsupported, or incomplete evidence; OVERBUDGET for admission or execution-budget exhaustion.

The canonical work estimate must be computed by the trusted admission implementation from decoded structure. It must not be a caller-provided field. The raw byte cap is required because counting after decoding does not bound parser exposure.

## Soundness obligations for VDC

- `resolveOn_sound`: any assignment satisfying both parents satisfies the resolvent.
- `checkNode_sound`: a checked resolution node is entailed by the admitted input CNF, assuming its parents are earlier and already entailed.
- `prefixSound_push`: appending a locally valid node preserves the prefix entailment invariant.
- `checkDAG_nodes_entitled`: every accepted node is entailed by the input CNF.
- `checkDAGFuel_sound`: accepted DAG with an empty root implies the input CNF is unsatisfiable.
- `adjudicateDAG_commit_sound`: Energy Court V2 COMMIT for a DAG claim implies the admitted CNF is unsatisfiable.

These are required theorem names/contracts, not claims that proofs have already compiled. The VDC implementation must pin Lean and Mathlib and pass `lake build` before this milestone can be marked complete.

## Adversarial fixtures

Required negative cases:
- parent index out of range;
- forward/self dependency;
- input node references a clause not in the admitted CNF;
- parent missing positive pivot;
- parent missing negative pivot;
- wrong resolvent (omitted non-pivot literal);
- wrong resolvent (injected literal);
- duplicate literal;
- zero literal;
- variable index out of range;
- tautological resolvent;
- non-empty root;
- unreachable oversized junk nodes;
- duplicate JSON keys;
- unknown schema version;
- oversized raw input rejected before decode;
- node/literal/dependency budget exceeded;
- invalid receipt digest;
- invalid signature;
- valid signature for a different challenge;
- fuel exhaustion after admission.

Every rejection must fail closed. Invalid proofs are not UNSAT evidence; timeout/fuel exhaustion is not refutation.

## Cross-language contract

Python proposer and Lean checker consume the same immutable JSON fixtures. Python output is never used as the soundness authority. CI must:
- run Python schema/adversarial tests;
- run `lake build` under the exact pinned Lean toolchain;
- compare canonical digests and structural outcomes on shared fixtures;
- require Lean to accept valid fixtures and reject invalid fixtures;
- preserve fixture hashes in the run artifact.

## Complexity boundary

The checker can establish soundness of a supplied resolution DAG. It does not establish that every UNSAT formula has a polynomial-size resolution DAG, nor that the proposer finds one in polynomial time. Energy-guided construction is a heuristic whose proof-size and search-cost effects must be measured separately. No P vs NP claim follows from this integration.
