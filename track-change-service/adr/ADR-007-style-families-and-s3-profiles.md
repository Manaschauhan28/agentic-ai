# ADR-007: Style families with base + override; profiles in S3, pointers in DynamoDB

**Status:** Proposed · **Related:** [05](../05-style-engine.md), [07](../07-memory-and-data-design.md)

## Problem
280+ pubs, some sharing a style, need learned styles from clean XML, human-editable and versioned, without 280 independent review burdens. Profiles may be large; DynamoDB items cap at 400 KB.

## Decision
- **Learning**: deterministic statistics first; an LLM only names and describes roles; code verifies every claim against the statistics ([05](../05-style-engine.md)).
- **Families**: cluster `(pub, content type)` by Jensen-Shannon distance over identity-stripped path n-grams, constrained to one DTD family. Family base plus sparse per-pub override; effective profile is a pure merge.
- **Inheritance gate**: a pub inherits without override only if the base reproduces its held-out XMLs above a role-reconstruction threshold; family-base changes are evaluated on every member pub.
- **Storage**: immutable versioned profile and statistics objects in S3 (hashed); DynamoDB stores pointer, status, metrics, approvals, and an `ACTIVE` pointer flipped in a transaction.
- **Retrieval**: resolve once per job (pub, then family, then default), pin `style_ref`, inject a roughly 2,000-token slice, never the whole profile.

## Alternatives rejected
- **Per-pub profiles only.** Reviewing 280+ profiles; sparse pubs would have unstable statistics.
- **One global style.** Pubs differ; silent wrong tags.
- **Free-prose style guides summarised by an LLM.** Not checkable by code; drifts.
- **Vector store of exemplars.** Retrieval is keyed, not semantic; adds infrastructure and poisoning surface.
- **Profiles in DynamoDB.** Size limits and poor diffability.

## Trade-offs
Families add a layer of explanation and a blast radius, bounded by the fan-out evaluation. Learning only from XML cannot learn Word-to-role detectors; those come from priors, document-local alignment, and later editor decisions ([05](../05-style-engine.md) section 5).

## When it fails
Contaminated or sparse corpora (eligibility filter, minimum sample, provenance); a family hides a real pub difference (inheritance gate, audit); activation race (transaction); hash mismatch (reader falls back and flags).

## How it is tested
Verifier rejects unsupported claims; role-reconstruction tests; merge property tests; fan-out gate test with an outlier pub; transaction race test; slice-size test against the token budget.
