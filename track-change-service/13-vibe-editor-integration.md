# 13 - Vibe Editor Integration (Result and Provenance Contract)

**Status:** draft · Related: [08](08-reliability-and-failure-handling.md) section 2, [07](07-memory-and-data-design.md), [10](10-evaluation-and-quality.md), [ADR-009](adr/ADR-009-result-contract.md)

The Vibe editor is a future UI where legal editors review and adjust output. This document defines **what TCS emits and accepts**; the UI itself is out of scope. Design principles: everything a reviewer needs to decide is in the record; model text is labelled as non-evidence; every field is deterministic code output unless marked otherwise; the contract is versioned and additive.

## 1. Result package

```text
tcs/jobs/{job_id}/result/
  result.json      manifest and summary
  changes.jsonl    one ChangeRecord per extracted Word change, in document order
  output.xml       the tracked-markup XML (also published to Converted/ as today)
```

`accepted` and `rejected` views are **derived on demand** from `output.xml` by the existing `project_changes(accept=True/False)` and are available through the API (not stored). The rejected view equals the original XML byte for byte (a platform invariant, [10](10-evaluation-and-quality.md) section 2.3).

### 1.1 `result.json` (manifest)

```json
{
  "schema_version": "1.0",
  "job_id": "JOB-2026-1209195546341623",
  "master_guid": "…",
  "revision": 1,
  "stream": "pg",
  "profile": {"id": "pg.us.article", "jurisdiction": "us", "content_type": "article"},
  "outcome": "PARTIAL_SUCCESS",
  "job_status": "Success",
  "counters": {"total": 99, "applied": 80, "already_applied": 1, "not_applicable": 0,
               "needs_review": 14, "skipped": 4, "failed": 0},
  "pins": {"pipeline_version": "…", "policy_version": "…-38",
           "schema": {"id": "KnowHow", "version": "3", "sha256": "…"},
           "style": null, "instructions": {"file": null, "pub": null},
           "models": {"resolver": "…", "classifier": "…", "recovery": "…"}},
  "checks": {"rejected_view_equals_source": true, "accepted_schema": "pass",
             "markup_schema": "code_only", "text_invariants": "pass",
             "correctness": "PASSED"},
  "cost": {"usd": 3.42, "tokens_in": 912000, "tokens_out": 61000, "llm_calls": 74},
  "files": {"output_xml": "…", "changes": "…"},
  "created_at": "…", "marker_time_ms": 1796808827856
}
```

`markup_schema: code_only` is the honest statement that no DTD/XSD declares the `atict` markers ([01](01-existing-code-assessment.md) section 5, Q1). If a marker-aware schema becomes available it becomes `pass`/`fail`.

## 2. `ChangeRecord` (one JSON object per line)

```json
{
  "schema_version": "1.0",
  "job_id": "…", "change_id": "rev_d7e5638ea727f11a", "seq": 142,
  "kind": "replace",
  "markup": ["del", "add"],
  "status": "applied",
  "verified": true,
  "reason_code": null,
  "confidence": {"value": 0.97, "band": "high", "calibrated": true, "calibration_id": "cal-2026-12"},
  "decided_by": "rule",
  "tier": "T2",
  "summary": "Replaced \"for the\" with \"from the\" in 4.2, paragraph 3",
  "model_rationale": null,
  "word": {
    "part": "word/document.xml", "paragraph_index": 812, "para_id": "3A4F…",
    "heading_path": ["Chapter 4", "4.2 Remedies"], "char_range": [104, 112],
    "author": "…", "date": "…", "revision_ids": ["12", "13"]
  },
  "xml": {
    "unit_id": "u0007",
    "xpath": "/kh:document/kh:body/core:section[4]/core:para[3]",
    "node_ids": {"id": "…", "lni": null},
    "container_fingerprint": "sha256:…",
    "marker_ordinals": [37, 38]
  },
  "before": {"excerpt": "…remedies available for the claimant…"},
  "after": {"excerpt": "…remedies available from the claimant…"},
  "proposals": [],
  "gates": {"schema_local": "pass", "text_invariant": "pass", "style": "n/a", "instructions": "n/a", "confidence": "pass"},
  "style_rule_ids": [], "instruction_rule_ids": [],
  "audit_ref": "audit/events-20261212T101500.jsonl#L204"
}
```

A `needs_review` record differs in `status`, `reason_code`, and a non-empty `proposals` array:

```json
{
  "status": "needs_review", "reason_code": "TARGET_AMBIGUOUS",
  "confidence": {"value": 0.61, "band": "low", "calibrated": true},
  "decided_by": "llm",
  "model_rationale": {"role": "resolver", "text": "Candidate 2 matches the preceding heading.", "note": "model text, not evidence"},
  "proposals": [
    {"rank": 1, "kind": "retarget", "target": {"xpath": "…", "container_fingerprint": "sha256:…"},
     "markup_preview": "<atict:del …>…</atict:del><atict:add …>…</atict:add>", "schema_valid": true, "confidence": 0.61},
    {"rank": 2, "kind": "retarget", "target": {"xpath": "…"}, "schema_valid": true, "confidence": 0.33}
  ]
}
```

### 2.1 Field rules

| Field | Rule |
|---|---|
| `status` | `applied`, `already_applied`, `not_applicable`, `needs_review`, `skipped`, `failed` ([08](08-reliability-and-failure-handling.md)). Counters in the manifest must equal the sum |
| `reason_code` | Required unless `applied`/`already_applied` |
| `confidence` | Calibrated value and band; `calibrated: false` until the first calibration. Never presented as a probability when uncalibrated |
| `decided_by` | `rule`, `llm`, `agent`, `human` |
| `summary` | **Generated by code** from fields, not by a model, so it cannot hallucinate |
| `model_rationale` | Only when a model was involved; at most 300 characters; always labelled non-evidence; UI shows it visually distinct |
| `word` | Where the change is in the Word file (all of today's `RevisionEvent` locators) |
| `xml.xpath` | Location **in this output revision** |
| `xml.container_fingerprint` | SHA-256 of normalised text of the target container in the source; lets the UI relocate after edits |
| `xml.marker_ordinals` | Zero-based positions of this change's `atict:*` elements in document order in `output.xml` |
| `proposals` | Up to 3; each carries `schema_valid`; empty unless `needs_review`/`skipped` with a possible suggestion |
| `before`/`after` | Excerpts of at most 300 characters; full text is in the Word and XML |
| `gates` | Result of each gate: `pass`, `fail`, `n/a` |
| `audit_ref` | Pointer to the audit event(s) ([09](09-security-and-audit.md)) |

**Stable identity without touching the XML.** Markers carry only `user` and `time` today **[VERIFIED]**, and the downstream pipeline may not tolerate extra attributes (Q8). Therefore identity lives in the **sidecar**: `change_id` (QCU's stable `event_id`), the XPath, the fingerprint and `marker_ordinals`. The UI must relocate by (fingerprint, then XPath, then ordinals) and treat a mismatch as "stale".

## 3. API surface (additive to the current routes)

| Method and path | Purpose |
|---|---|
| `GET /quantum_change_updater/jobs/{job_id}` | Status, counters, outcome, pins, links (extends today's status endpoint) |
| `GET …/jobs/{job_id}/changes?status=needs_review&cursor=…&limit=…` | Page `ChangeRecord`s; served from `tcs_change_results` and S3 detail; filter by `status`, `reason_code`, `kind`, `unit_id`, `confidence_band` |
| `GET …/jobs/{job_id}/changes/{change_id}` | One full record with evidence |
| `GET …/jobs/{job_id}/output?view=tracked\|accepted\|rejected&revision=n` | The XML in the requested view |
| `POST …/jobs/{job_id}/decisions` | Body: list of `{change_id, decision, proposal_rank?, edited_xml?, comment?}`; idempotent by `(job_id, change_id, decision_seq)`; requires `reviewer` role |
| `POST …/jobs/{job_id}/apply-review` | Re-runs the merger over the unit artifacts with the decisions applied; creates `revision n+1`; idempotent |
| `GET …/styles/{profile_key}`, `POST …/styles/{id}/approve` | Style governance (`style_owner` role) |
| `GET/POST …/instructions/{scope}` | Parse, show conflicts, approve (`style_owner` or `submitter` for file scope) |

**Existing contract:** `POST /track_and_update`, `/status`, `/result` keep their fields; new fields are additive. The status route already returns 409 `RESULT_NOT_AVAILABLE` until completion **[VERIFIED]**; the new routes follow the same convention.

## 4. Review decisions and how they are applied

| Decision | Effect |
|---|---|
| `accept_proposal` (rank *k*) | The merger applies that proposal through the **same gates** (schema, invariants); if a gate now fails, the decision is rejected with a reason, not applied silently |
| `edit` | The reviewer's edited XML for that node is validated (schema, well-formedness, fingerprint of the surrounding container); applied as a human-decided change with `decided_by: human` and an `atict` marker built by the same code |
| `reject` | The change stays unapplied and is recorded as resolved by a human (`resolved: true`) |
| `mark_wrong` | On an `applied` change: the edit is reverted in revision n+1 and recorded as a **silent error** for the evaluation set ([10](10-evaluation-and-quality.md)) |
| `mark_right` | Positive confirmation; feeds the audit pool as a weak label |

A human decision never bypasses the schema gate. Reviewer identity is the OIDC subject. Every decision is an audit event and a `tcs_review_decisions` item.

## 5. Revisions

Revision 1 is the service's output. Each `apply-review` creates revision n+1 with its own `result.json` and `changes.jsonl`; prior revisions are immutable. The published `Converted/` object follows the existing publication rules (`If-None-Match`, SHA-256, `<output_revision>` folder) **[VERIFIED]**.

## 6. What the UI must and must not assume

- Must treat `needs_review` and `skipped` as **not applied**.
- Must show `model_rationale` as a hint, never as a reason to accept.
- Must not parse `output.xml` to infer statuses; use `changes.jsonl`.
- Must handle `calibrated: false` and unknown `reason_code` values (forward compatibility).
- May cache by `(job_id, revision)`; records are immutable per revision.

## 7. How it fails and how it is tested

| Failure | Test |
|---|---|
| Manifest counters do not sum | Merger refuses to publish; unit test with a corrupted unit result |
| Record missing for an extracted change | Property test: set of `change_id`s equals the extractor's set |
| Locators stale after review | Relocation tests: mutate XML, assert fingerprint relocation or explicit `stale` |
| Decision replay | Post the same decision twice; one effect |
| Backward compatibility | Contract test: today's fields unchanged; JSON Schema versioned and checked in CI; additive-only diff rule |
| Model text treated as fact | UI conformance checklist; API never puts `model_rationale` in `summary` |
