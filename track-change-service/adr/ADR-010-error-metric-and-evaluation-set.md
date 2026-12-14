# ADR-010: Silent error rate per change with a confidence bound; probability-sampled audit

**Status:** Proposed · **Related:** [10](../10-evaluation-and-quality.md)

## Problem
"Error below 5%" has no denominator, no treatment of flagged items, and no certainty requirement. There are no historical pairs; the plan to use files without tester comments as the evaluation set is biased toward easy and un-inspected cases.

## Decision
- **Metric:** Silent Error Rate (SER) = (silently wrong + silently omitted) / changes needing action, **per change**; target is a one-sided 95% Clopper-Pearson (cluster-bootstrap by document) upper bound **below 5%** overall and in each primary stratum with sufficient sample. Flagged changes are excluded from SER and tracked by review rate, automation rate and flag precision, always published together.
- **File-level** silent error rate is reported as a secondary metric; stakeholders decide whether it carries a target (Q3). Arithmetic: at 200 changes per file a 1% per-change rate leaves 13% of files clean.
- **Strata:** stream, PG jurisdiction x content type, Analytical style family, change kind, added-content class, `.doc` vs `.docx`, size bucket, decider.
- **Evaluation data:** no-comment files are weak, unlabelled candidates only. Truth comes from **probability-sampled expert audits** (weighted to production), two-labeller adjudicated labels, estimated tester **false-clean rate**, seeded canaries, difficulty tags with a fixed hard slice, and three sets (dev, frozen regression, blind audit).
- **Label-free oracles** (rejected view equals source, accepted text equals Word text, schema validity, no collateral change) run on everything.

## Alternatives rejected
- **Per-file error rate as the only metric.** Dominated by file length; hides which changes fail.
- **Count flagged changes as errors.** Rewards a service that applies silently; contradicts the stated "flagged is acceptable".
- **Tester approval as ground truth.** Survivor and inspection bias.
- **LLM-as-judge for correctness.** Shared blind spots; permitted only for rationale quality, calibrated against humans.
- **Point estimates without bounds.** Strata with 20 samples would look better than they are.

## Trade-offs
Audit labour is the main cost (hundreds to thousands of labelled changes). Cluster-correlation inflates the required sample.

## When it fails
Too few samples in a stratum (report "insufficient"); labeller anchoring (blind-first sampling); drift after a gateway model change (daily canaries); gaming by over-flagging (companion metrics).

## How it is tested
Metric code is unit-tested with synthetic outcomes (known bounds); a simulation checks the estimator against a known generative error rate with clustering; CI gates use non-inferiority tests per stratum.
