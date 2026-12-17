# RMC-04 Lean performance baseline

## Decision

Use Lean's built-in profiler and OS-level build measurement for the RMC-04
baseline. Do not install `leanprof` yet: its current documented compatibility
matrix ends at Lean 4.35, while RMC pins Lean 4.37.0. Introducing a profiler
that does not claim support for the project's compiler would make the baseline
untrustworthy.

## What is measured

The `formal-and-runtime` GitHub Actions job records:

1. Exact Lean version.
2. `lake build` wall time, CPU time, maximum resident set size, and related
   resource statistics through `/usr/bin/time -v`.
3. Lean built-in profiler output while elaborating
   `RMC/CertificateGate.lean`.

The workflow uploads these files as the `rmc-lean-performance` artifact,
including when a profiling step fails, for 30 days.

## Interpretation

- The Lean build and kernel checks remain mandatory.
- Profiling is diagnostic and does not alter the logical verdict.
- Do not establish hard timing thresholds from a single GitHub-hosted runner.
- Compare repeated runs on the same runner class and Lean version before
  treating a timing change as a regression.
- Record proof-heartbeat changes alongside wall time when proof complexity
  increases; wall time alone is noisy.
- Never weaken a theorem or replace a proof with an axiom to improve a metric.

## Upgrade path

Re-evaluate `leanprof` when its supported Lean matrix includes 4.37 or later.
Then compare its elaboration/heartbeat and memory reports against this baseline
on the same commit. Adopt it only if the report is reproducible and the tool
does not modify the trusted proof-checking path.
