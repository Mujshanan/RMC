# PRA-004 — Bound Proof-Admission Envelope

Status: P1a schema validation, P1b explicit-run provenance coordination, and P1c exact-byte Comparator binding implemented for the current pilot. CI/end-to-end validation pending; P2–P4 remain open.

Date: 2026-12-18

## 1. Objective

Bind the existing PRA execution-evidence artifact and Lean Comparator report
bundle into one independently verifiable admission record.

PRA-003 and PRA-Comparator currently produce separately attested artifacts.
A shared Git commit is useful provenance, but it is not a cryptographic
reference from one artifact to the other. This specification defines that
missing binding without reimplementing Comparator or SLSA.

The envelope is an admission protocol, not a new proof checker.

## 2. Trust boundary

- Lean Comparator remains the mathematical proof-validation authority.
- PRA-003 remains a resource-bounded execution recorder for its explicitly
  identified probe fixtures. Its direct Lean probe is not a substitute for
  Comparator's challenge/solution check.
- GitHub artifact attestations authenticate artifact provenance under an
  explicitly pinned repository, workflow path, ref, and issuer policy.
- The admission verifier is a separate consumer. It must not trust a producer's
  self-reported PASS, hashes, checker list, or replay status.
- Independent replay is a separate execution and must retrieve the exact
  referenced bytes rather than reuse producer assertions.

## 3. Envelope contents

The canonical admission envelope MUST bind:

### Challenge identity
- Stable challenge identifier and version.
- Exact challenge bundle bytes and SHA-256. The bundle must include the trusted challenge definition and every transitive source input required to establish its identity.
- Exact solution bundle bytes and SHA-256, including the positive candidate and every adversarial solution variant exercised by the workflow (currently axiom-injection and statement-mismatch).
- Exact Comparator configuration bundle bytes and SHA-256, including every configuration used for the positive and adversarial runs.
- Relevant dependency lock/manifest bytes and SHA-256.
- The theorem names and permitted-axiom policy.

### Comparator result
- Exact Comparator JSON report bytes and SHA-256 for each required case.
- Comparator version and Lean toolchain identity.
- Exact invocation arguments, including paranoid mode.
- Required checker set and each checker's observed judgment.
- Final Comparator judgment and rejection stage, where applicable.

### PRA execution result
- Exact PRA-003 evidence bytes and SHA-256.
- PRA runner source hash and toolchain identity.
- Fixture catalogue identity.
- Declared wall, CPU, memory, output, and descriptor limits.
- Per-process exit status, timeout/resource outcome, captured output hashes,
  and fixture verdict.

### Provenance references
- Attestation subject digest for the Comparator report bundle.
- Attestation subject digest for the PRA-003 evidence artifact.
- Expected repository identity, workflow path, ref, commit, and run identity.
- Verification result for each attestation, including verifier identity/version
  and policy digest.

### Replay result
- Independent replay execution identity and resource policy.
- Exact input digests replayed.
- Comparator and PRA replay judgments.
- Output digest equality or an explicit mismatch/incomplete result.

No field may claim independent replay merely because the original workflow
ran twice or because two artifacts share a commit.

## 4. Canonicalization and digest rules

- Encode as UTF-8 JSON.
- Sort object keys recursively.
- Use compact separators and reject NaN/Infinity.
- Hash the canonical envelope with its own envelope_sha256 field omitted.
- Hash exact artifact bytes, not parsed-and-reserialized JSON, when binding
  external report files.
- Reject duplicate JSON object keys before canonicalization.
- Reject unknown schema versions.
- Reject missing required fields, duplicate artifact roles, malformed digests,
  and ambiguous identities.

The envelope must not contain its own attestation digest. The envelope is
created first, then attested as a subject. Its attestation is verified
externally and referenced by the admission package or verification result,
avoiding a circular hash dependency.

## 5. Admission semantics

Individual checker outcomes are not final mathematical verdicts.

| Checker outcome | Meaning |
|---|---|
| ACCEPT | Checker completed and accepted |
| REJECT | Checker completed and rejected |
| INCOMPLETE | Declared resource limit exhausted |
| ERROR | Checker crashed or produced invalid output |
| NOT_RUN | Required checker was not executed |

Final admission verdicts:

| Verdict | Required interpretation |
|---|---|
| PROVED | Comparator accepted the exact trusted challenge and solution; required checks completed; provenance verified; independent replay matched |
| REFUTED | A counterexample or proof of the negation is independently checked against the exact challenge |
| UNKNOWN | A required check is incomplete, timed out, or exhausted a declared resource bound |
| REJECT_FAIL | Identity, evidence, axiom, provenance, or protocol integrity violates policy |
| ABSTAIN | The intended claim lacks a trusted formal definition or is not adjudicable |

Precedence is fail-closed: integrity/policy violations cannot be converted into
UNKNOWN or PASS; missing required evidence cannot be converted into PROVED.
A checker timeout is UNKNOWN, not REFUTED.

## 6. Verification algorithm

An independent verifier MUST:

1. Parse each input with duplicate-key rejection.
2. Verify exact byte digests for the challenge, solution, configuration,
   dependency manifest, Comparator reports, and PRA evidence.
3. Verify each artifact attestation against pinned repository/workflow/ref
   policy, not merely against any valid GitHub identity.
4. Check that all artifacts refer to the intended commit and challenge identity.
5. Recompute the required checker set and reject missing, extra, or incomplete
   mandatory checks according to policy.
6. Validate the Comparator judgment and its report stages against the exact
   challenge/configuration and solution bytes.
7. Recompute PRA evidence semantics from captured bytes and fixture policy.
8. Fetch and replay the exact bound inputs in an independently controlled
   environment.
9. Compare replay outcomes and output digests.
10. Emit a final verdict plus a machine-readable explanation of every required
    check, failure, incomplete outcome, and trust assumption.

The verifier must not trust a producer-generated field such as
replay_match=true without performing or independently validating replay.

## 7. Required adversarial tests

- PRA evidence from a different commit.
- Comparator report bundle from a different commit.
- Correctly attested artifacts from an unapproved workflow.
- Correct workflow identity but wrong challenge digest.
- Correct challenge with substituted solution bytes.
- Comparator report with a missing mandatory checker.
- Comparator report with a checker marked incomplete.
- PRA timeout represented as REFUTED or PROVED.
- Recomputed envelope digest after evidence tampering.
- Replayed artifact bytes that differ from the attested subject.
- Replay mismatch despite valid original attestations.
- Missing replay result.
- Duplicate JSON keys and duplicate artifact roles.
- Valid artifacts whose formal theorem is not the intended human claim.

Expected outcomes must be specified per test. No test may infer mathematical
refutation from a timeout, crash, missing checker, or malformed report.

## 8. Research comparison

Evaluate three systems on the same adversarial corpus:

A. Lean Comparator with paranoid mode.

B. Comparator plus verified artifact provenance.

C. Comparator plus provenance, bound PRA execution evidence, unified resource
   semantics, and independent replay.

Measure false admission, false rejection, correct UNKNOWN classification,
attack detection, replay reproducibility, runtime, memory, and verification
cost.

The integrated-protocol claim is withdrawn if C does not provide a measurable
security or correctness improvement over B.

## 9. Explicit non-claims

This protocol does not:
- Prove that a formal theorem expresses the intended human claim.
- Prove that a trusted challenge is scientifically or mathematically relevant.
- Replace Lean Comparator or its proof kernels.
- Treat SHA-256 as authentication.
- Treat GitHub provenance as proof of mathematical truth.
- Treat process groups and POSIX rlimits as a complete hostile-code sandbox.
- Claim independent replay until a separate verifier has actually replayed
  the exact bound inputs.

## 10. Implementation gates

- P1a: define and validate the canonical envelope schema. Initial validator `scripts/pra004_envelope.py` and adversarial unit tests `scripts/test_pra004_envelope.py` now enforce exact schema keys, duplicate-key rejection, canonical envelope digest, pinned verifier-supplied identity fields, and exact supplied-byte SHA-256/size bindings for six artifact roles. The three Comparator input roles are explicitly bundles, not single-file placeholders; P1a still does not inspect bundle membership. This is a structural gate only; it does not verify attestations, Comparator semantics, or replay.
- P1b: coordinator at `.github/workflows/pra-admission.yml` requires explicit PRA and Comparator run IDs. `scripts/pra004_run_policy.py` validates each run's exact ID, repository, workflow path, branch, commit, event, completion status, and success conclusion before downloading artifacts from those exact runs. Attestation verification pins exact certificate identity, source ref, source commit, OIDC issuer, and SLSA provenance predicate. The workflow requires GitHub CLI >=2.102.0. CI and end-to-end validation remain pending. This does not establish P1c complete bundle binding or P2 replay.
- P1c: initial exact-byte binding implemented. The attested Comparator archive must contain exactly the three report JSON files plus comparator-binding.json; duplicate, missing, extra, oversized, or malformed members are rejected. The manifest binds the challenge module, all three solution variants, all three Comparator configs, Lake manifest, Lean toolchain declaration, exact invocation vectors, repository/commit, and raw report digests. The verifier recomputes those values from the checked-out commit and attested archive. Current scope binds the pilot's direct challenge/solution modules; transitive source closure and broader project bundle manifests remain future work. End-to-end CI validation is pending.
- P2a: implement a separate fresh-runner replay workflow. It must verify the source Comparator attestation, recompute the P1c binding, rerun all three exact invocations from the pinned commit, compare raw report digests, and attest a replay record bound to source run ID, replay run ID, commit, binding digest, toolchain, and runner image. Any mismatch is not REFUTED; it is a replay-integrity failure.
- P2b: establish a genuinely independent trust domain or independently maintained verifier. A second GitHub-hosted job under the same repository/workflow authority demonstrates repeatability, not full independence. C5 must remain NOT_RUN/INCOMPLETE until the independence assumption is explicitly satisfied.
- P3: formalize verdict aggregation and prove admission soundness under
  explicit trust assumptions.
- P4: run the three-way adversarial comparison and evaluate the falsification
  condition.
