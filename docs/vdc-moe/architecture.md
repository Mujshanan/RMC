# VDC-MoE: Gated Proof Proposal Architecture

Status: proposed research/implementation specification
Date: 2026-12-18

## 1. Role

VDC-MoE is an untrusted, adaptive search scheduler for the Proof Automation Factory. It selects and budgets proof-generation experts. It never verifies proofs, issues VDC verdicts, or creates trusted admission evidence.

The central invariant is:

> The gate may decide where to search; it may not decide whether a proof is correct.

VDC-MoE is a proposal-plane component, not part of VDC-Core's trusted computing base.

## 2. Logical pipeline

```text
Lean goal + hypotheses + local context + environment identity
                         |
                         v
               Feature extraction
                         |
                         v
                 Learned router
                         |
               top-k expert selection
                         |
             bounded per-expert budgets
                         |
       +-----------------+-----------------+
       |                 |                 |
   tactic expert    premise expert    LLM proposer
       |                 |                 |
   induction       arithmetic/SMT    algebra/rewriting
       +-----------------+-----------------+
                         |
                candidate aggregation
                         |
              isolated compilation/check
                         |
          Comparator + Lean kernel + VDC
                         |
              admitted / rejected /
             unknown / resource-exhausted
```

## 3. Expert portfolio

Initial heterogeneous portfolio:

- E1: deterministic Lean tactic search.
- E2: premise retrieval and ranking.
- E3: induction/recursion strategies.
- E4: arithmetic and SMT/Presburger tools.
- E5: algebraic normalization and rewriting.
- E6: general LLM proof proposer.
- E7: compiler-error-conditioned proof repair.
- E8: goal decomposition and subgoal planning.

Experts may be deterministic tools, learned models, or external provers. Heterogeneity is intentional; do not require every expert to be a neural network.

## 4. Router contract

Given a feature representation (z), the router emits expert scores and a proposed selection:

[
s=f_\theta(z),\qquad S_k(z)=\operatorname{TopK}(s).
]

The scheduler assigns budgets (B_i) subject to:

[
B_i\geq 0,\qquad \sum_{i\in S_k(z)} B_i\leq B_{\max}.
]

The router output is advisory and untrusted. A deterministic scheduler enforces global budgets, concurrency limits, deadlines, and isolation. Router failure must degrade to a declared static fallback or UNKNOWN; it must not bypass verification.

## 5. ProofAttempt record

Every attempt should produce a machine-readable record with at least:

- attempt ID and theorem/challenge ID;
- exact statement hash and context/environment identity;
- selected expert IDs and expert versions;
- router version and routing scores;
- assigned and consumed resource budgets;
- candidate artifact digests;
- compiler and kernel outcomes;
- repair lineage;
- Comparator result and permitted-axiom result;
- VDC profile and verdict;
- execution/provenance references.

Do not use model-generated metadata as authoritative identity. Bind records to canonical, independently computed artifact digests and trusted execution records.

## 6. Outcome semantics

Keep these outcomes distinct:

- **ADMITTED:** all required checks passed under the named VDC profile.
- **REJECTED:** a required predicate was demonstrably false.
- **UNKNOWN:** evidence is missing, incomplete, stale, or contradictory.
- **RESOURCE_EXHAUSTED:** a declared budget prevented completion.
- **SEARCH_FAILED:** no candidate was produced within the search budget.

A timeout or empty search result is not evidence that no proof exists. Training pipelines must treat timeouts as censored observations rather than negative mathematical labels.

## 7. Learning policy

Train routing to optimize resource-aware search outcomes, not correctness judgments.

Candidate objectives:
- probability of producing a court-admitted candidate within budget;
- expected verification-adjusted search cost;
- expert utilization and load balance;
- diversity of independent candidate strategies.

Use only court-admitted results as positive verified-success labels. Keep compilation failure, court rejection, search failure, UNKNOWN, and timeout as separate labels/outcomes. Avoid training on unverified model self-assessments.

Prevent reward hacking:
- router scores never enter the VDC acceptance predicate;
- expert agreement never substitutes for kernel checking;
- training data is versioned and provenance-bound;
- evaluate on held-out theorem families and adversarially perturbed contexts;
- measure routing regressions and resource exhaustion.

## 8. Evaluation plan

Compare at least:

1. Uniform/static expert allocation.
2. Hand-built rule-based router.
3. Learned top-k MoE router.
4. Learned router with adaptive budget allocation.

Use the same theorem corpus, toolchain, global budget, and verification policy. Report:
- admitted proofs per unit compute;
- success@budget and time-to-first-admitted-proof;
- total search and verification cost separately;
- invalid candidate rate;
- UNKNOWN and resource-exhaustion rates;
- expert utilization and routing stability;
- performance by theorem family;
- held-out generalization.

Do not report only compilation success; the target outcome is VDC-admitted proof under the declared profile.

## 9. Implementation stages

- M0: define expert API and ProofAttempt schema.
- M1: implement static rule-based routing and deterministic budget enforcement.
- M2: benchmark each expert independently and the static portfolio.
- M3: train/evaluate a learned top-k router against static baselines.
- M4: add adaptive budget allocation.
- M5: add repair/decomposition feedback and dependency-aware features.
- M6: evaluate cross-family generalization and adversarial robustness.

No learned router should be introduced before a reproducible static baseline exists.

## 10. Explicit non-goals

- No learned proof correctness classifier in the trusted path.
- No model confidence as a certificate.
- No MoE authority to admit, reject, or certify.
- No assumption that routing makes proof search polynomial.
- No claim that the overall factory solves P versus NP.
