# ADR-005: Tiered deterministic-first mapping, LLM tie-break, calibrated confidence

**Status:** Proposed · **Related:** [03](../03-pg-pipeline.md) section 3, [04](../04-analytical-pipeline.md), [10](../10-evaluation-and-quality.md)

## Problem
No Word-to-XML mapping data exists. Each tracked change must be anchored to one XML location, or reported as unanchorable, with a confidence that means something. Repeated text is common.

## Decision
Use the existing tiers (skeleton alignment, exact text in scope, context windows, fuzzy alignment, structural position for insertions) as deterministic code; escalate only unresolved changes to a **single-turn LLM that must choose one of at most 20 offered candidate IDs** or `none`; then the existing recovery agent for residual failures; then a human. Every anchor is **re-verified by a simulated patch** (accepted text equals the Word accepted text; rejected view equals the source). Replace the heuristic score `0.85*score/100 + 0.15*min(margin/25,1)` as the *decision* variable with a **calibrated** confidence (isotonic or logistic fit on audited outcomes per stream and change kind) built from features: score, margin, scope uniqueness, anchor agreement, tier, `llm_involved`, kind. A model-chosen target is capped at `medium` until verification passes. Document order is never a tie-breaker.

## Alternatives rejected
- **LLM does the mapping** (give it the whole document). Unbounded cost and context; error compounding; unauditable.
- **Embeddings or vector retrieval for candidates.** Adds infrastructure; lexical shortlist plus structure already works (shortlist 90, scored 12 **[VERIFIED]**); revisit only if recall measurements show misses at the shortlist stage.
- **Heuristic score alone as confidence.** Not a probability; thresholds untethered from error targets.
- **Exact identifiers.** None exist between Word and XML (no mapping data).

## Trade-offs
More review items when evidence is thin (acceptable by design). Calibration needs labelled data, so thresholds stay at today's 0.90 until Phase 1's audit provides it.

## When it fails
Duplicated boilerplate with identical contexts (stays ambiguous: flagged); reordered sections (alignment by text, not by order); formatting-heavy paragraphs where text normalisation differs; a model picking a plausible wrong candidate that passes text verification (mitigated by context checks and measured by the audit).

## How it is tested
Unit fixtures for repeated text with and without distinguishing context; stub-model tests that return an out-of-set ID; property tests that applying then rejecting restores the source; calibration reports per band in the evaluation set.
