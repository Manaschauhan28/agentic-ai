# ADR-009: Per-change status is primary; file outcome is derived

**Status:** Proposed · **Related:** [08](../08-reliability-and-failure-handling.md) section 2, [13](../13-vibe-editor-integration.md)

## Problem
The requirement is **partial completion**: apply everything safe, flag the rest, say why. Today's gate fails the file when any change is unresolved ("release policy fixed in code") and reports a file outcome (`SUCCESS`, `PARTIAL_SUCCESS`, `REVIEW_REQUIRED`, `FAILED`) from named conditions **[VERIFIED]**. The review UI needs per-change status, confidence, reason and location.

## Decision
- Every extracted Word change gets exactly one record with status `applied`, `already_applied`, `not_applicable`, `needs_review`, `skipped` or `failed`, a `reason_code` (existing 13 plus new), calibrated confidence, locators and proposals ([13](../13-vibe-editor-integration.md)).
- The completion gate **derives** the file outcome from the statuses and file-level gates (rules in [08](../08-reliability-and-failure-handling.md)). The gate remains the only decider; no model output is evidence.
- The merger refuses to publish if the status counts do not equal the number of extracted changes, if a change has no record, or if an `applied` change fails any final-file check.
- Public API fields (`file_status`, `process_status`, `job_status`) keep their meanings; `outcome`, `counters` and `result_uri` are additive. JOBS handoff rules are unchanged.

## Alternatives rejected
- **All-or-nothing files.** Contradicts the requirement; wastes correct work.
- **Free-form per-change messages.** Not machine-consumable by the UI or metrics.
- **Let the model summarise outcomes.** Violates "the agent must not claim success unless a tool confirms it".
- **Apply low-confidence edits inside a distinct marker.** Downstream expects only `add/del/chgm` and no extra attributes (Q8).

## Trade-offs
More records and a stricter merger; some files that failed wholesale today will deliver partial output that editors must review. `UF` (unnecessary flags) cost review time.

## When it fails
A status/reality mismatch (a change marked `applied` that is not in the file) is a silent error: the merger's text-invariant and counter checks exist to prevent it, and the blind audit measures it.

## How it is tested
Property tests on counters; fixtures for each status and reason; contract test for backward-compatible fields; replay of today's corpus to compare derived outcomes with today's gate decisions and review every difference.
