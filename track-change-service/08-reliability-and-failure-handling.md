# 08 - Reliability and Failure Handling

**Status:** draft · Related: [02](02-high-level-architecture.md), [06](06-agent-and-workflow-design.md), [07](07-memory-and-data-design.md), [ADR-003](adr/ADR-003-orchestration-layers.md), [ADR-009](adr/ADR-009-result-contract.md)
KB: [09 Production](../agentic-ai/09-production-agentic-ai.md) (failure classes, idempotency), [11 Advanced patterns](../agentic-ai/11-advanced-agentic-patterns.md) (checkpointing).

## 1. Job state machine

```mermaid
stateDiagram-v2
    [*] --> RECEIVED: POST accepted, job row written
    RECEIVED --> PREPARING: prepare message claimed
    PREPARING --> PROCESSING: plan written, units enqueued
    PREPARING --> FAILED: conversion or input failure
    PROCESSING --> MERGING: all units terminal
    PROCESSING --> FAILED: job deadline, poison, cancelled
    MERGING --> PUBLISHING: gate computed
    MERGING --> FAILED: merge invariants broken, no usable output
    PUBLISHING --> COMPLETED: outcome SUCCESS
    PUBLISHING --> COMPLETED_WITH_REVIEW: outcome PARTIAL_SUCCESS or REVIEW_REQUIRED
    COMPLETED --> [*]
    COMPLETED_WITH_REVIEW --> REVIEW_APPLY: editor decisions arrive
    REVIEW_APPLY --> COMPLETED_WITH_REVIEW: new output revision
    REVIEW_APPLY --> COMPLETED: no open items
    FAILED --> [*]
```

Every transition is a conditional DynamoDB write (`state = expected AND version = v`), so two workers cannot both advance a job ([07](07-memory-and-data-design.md)). `stage` records the finer QCU stage (`ACQUIRING_INPUTS`, `NORMALIZING`, `EXTRACTING_CHANGES`, `MAPPING`, `VERIFYING_MAPPING`, `PATCHING`, `XML_CORRECTNESS`, `FINAL_VERIFICATION`, `PUBLISHING` **[VERIFIED]** in `agents/state.py`) so existing dashboards keep working.

**Public contract preserved.** The API keeps `job_status` (`In_Progress` / `Success` / `Failed`) and the existing `file_status` and `process_status` fields **[VERIFIED]**; new fields are additive (`outcome`, `counters`, `result_uri`). JOBS handoff rules are unchanged (a confirmed upload to Converted sets `EDITOR_READY` / `Success`; correctness-review outcomes keep their documented handling).

## 2. Per-change statuses and the result contract

| Status | Meaning | Output effect | Typical `reason_code` |
|---|---|---|---|
| `applied` | Edit made and independently verified | Marker in output | n/a |
| `already_applied` | XML already reflects the change | None | n/a (QCU outcome of the same name) |
| `not_applicable` | Non-content or excluded revision | None | `EXCLUDED_NONCONTENT` |
| `needs_review` | A proposal exists, was **not** applied because a gate failed or confidence is low | None; proposals in the record | `TARGET_AMBIGUOUS`, `PLACEMENT_UNRESOLVED`, `LOW_CONFIDENCE`, `SCHEMA_INVALID`, `INSTRUCTION_CONFLICT`, `STRUCTURE_REVIEW`, `RUN_FORMATTING` |
| `skipped` | No proposal possible, or by instruction | None | `UNSUPPORTED_REVISION`, `SECTION_UNALIGNED`, `UNIT_FAILED`, `MODEL_UNAVAILABLE`, `INSTRUCTION_SKIP` |
| `failed` | A technical error specific to this change; retry may succeed | None | `INTERNAL_ERROR` |

Reason codes extend QCU's 13 (`CONTEXT_SCOPE_UNRESOLVED`, `CONTEXT_SCOPE_MISMATCH`, `DEPENDENCY_UNMET`, `DUPLICATE_CONTENT`, `RUN_FORMATTING`, `TABLE_STRUCTURE`, `FOOTNOTE_STRUCTURE`, `PLACEMENT_UNRESOLVED`, `STRUCTURE_REVIEW`, `TARGET_AMBIGUOUS`, `TARGET_NOT_LOCATED`, `CONTAINER_MISMATCH`, `OTHER` **[VERIFIED]**). `ReasonClassifier` keeps classifying free-text failures; new codes are added there, as the service's house rule requires.

Mapping from today's vocabulary: patch outcomes `patched -> applied`, `already_applied -> already_applied`, `not_applicable -> not_applicable`, `failed -> needs_review` or `skipped` by reason code; gate states `unresolved` / `failed` collapse into the same; `verified` is an attribute (`verified: true`) of `applied`.

**File outcome is derived, never chosen** (the gate remains the only decider):

| Outcome | Rule |
|---|---|
| `SUCCESS` | Every change is `applied`, `already_applied` or `not_applicable`, and all file-level gates pass |
| `PARTIAL_SUCCESS` | At least one `applied`, at least one `needs_review`/`skipped`/`failed`, all file-level gates pass (the output is valid and truthful about what it contains) |
| `REVIEW_REQUIRED` | A file-level gate failed in a way not attributable to one unit (for example correctness `NEEDS_REVIEW`): candidate delivered, no claim of completeness |
| `FAILED` | No usable output (conversion, input, or infrastructure exhaustion) |

**Policy change from today.** QCU's gate treats one unresolved change as failing the file ("release policy fixed in code") **[VERIFIED]**. The new contract makes per-change status primary and the file outcome a summary, because the requirement is partial completion. The *delivery* behaviour (everything uploaded to Converted is handed to `EDITOR_READY`) is already in place; this change makes the report truthful rather than binary.

## 3. Failure taxonomy (KB 09 classes)

| Class | Examples | Detected by | Response | Effect on changes |
|---|---|---|---|---|
| **Agent** | Wrong candidate chosen, hallucinated ID, malformed or oversize output, injection followed | Pydantic validation, closed-set check, post-apply invariants, calibration monitoring | Discard proposal, optional single re-ask, else `needs_review`; log for evaluation | `needs_review` for that change only |
| **Tool** | Extraction exception, patch exception, validator crash, XML parse error | Typed tool errors in the registry, `on_tool_error` | Retry only if the tool is declared idempotent; else fail the unit attempt | Unit re-run; after 3 attempts `skipped(UNIT_FAILED)` |
| **Orchestration** | Wrong route, loop, lost fan-in, duplicate message, stuck job | Route guards, counters, conditional writes, sweeper over `gsi_active` | Bound loops; reconcile from unit rows; requeue or fail with cause | None directly; job `FAILED` only if no merge is possible |
| **External service** | Bedrock/gateway 429/5xx/timeouts, Contenta errors, S3/DynamoDB throttling, SQS redelivery | HTTP codes, SDK exceptions, circuit breaker state | Backoff with jitter, breaker, defer, degrade (see section 6) | Model-dependent changes `skipped(MODEL_UNAVAILABLE)`; deterministic ones proceed |

Every error is tagged with one of the four classes at the point it is caught, so dashboards show where reliability breaks ([11](11-observability-and-cost.md)).

## 4. Retries, timeouts, idempotency keys

| Layer | Retry | Idempotent because |
|---|---|---|
| SQS redelivery | Visibility timeout equal to the step estimate plus heartbeat extension (every 60 s); `maxReceiveCount = 3`; DLQ per queue | Consumers are idempotent by unit/job state and artifact hashes |
| ADK node (`RetryConfig`) | Deterministic nodes: 1 attempt. LLM nodes: transient exceptions only, up to 3, backoff 1 s to 60 s with jitter. Apply node: never auto-retried | Apply keyed by `plan_hash` |
| LLM call | Existing `ManagedLiteLlm`: 429 backoff with jitter, up to 5 retries, cap 60 s; 401/403 refresh credential once **[VERIFIED]** | Read-only proposal |
| boto3 / DynamoDB / S3 | SDK adaptive retry; conditional writes | Conditional puts and `If-None-Match` |
| Contenta | Existing three complete attempts, bounded | Read-only download |
| Whole job | Same request (GUID + fingerprint) returns the existing job (`X-Idempotent-Replay`) **[VERIFIED]**; a deliberate re-run needs a new GUID | Request fingerprint |

Keys: **request** `(guid, request_sha256)`; **unit attempt** `(job_id, unit_id, attempt)`; **change application** `(job_id, change_id, plan_hash)`; **publication** S3 `If-None-Match: *` plus SHA-256 metadata (an existing, different object blocks overwrite) **[VERIFIED]**. A write to JOBS is retried separately and never re-runs conversion (existing behaviour, retained).

## 5. Checkpoint and resume

| Crash point | What survives | Resume |
|---|---|---|
| API after job write, before enqueue | Job row `RECEIVED` | Sweeper finds `RECEIVED` older than 2 min with no `prepare` message sent, enqueues it (message send is idempotent by `job_id`) |
| Planner mid-prepare | Verified artifacts in `prepare/` (each hashed) | Redelivered `prepare` uses `permitted_actions`-style logic: skip any stage whose output hash is intact **[the existing design]** |
| Planner after units written, before all enqueued | Unit rows `PENDING` | Re-enqueue every `PENDING` unit (idempotent: a duplicate message finds the unit `DONE` and acks) |
| Unit worker mid-unit | Prior attempt artifacts | Redelivery starts `attempt + 1`; may reuse hashed intermediate outputs; writes are conditional on attempt |
| Last unit finishes, merge not enqueued | All units `DONE` | Sweeper detects `PROCESSING` with all units terminal and enqueues `merge`; merge itself is guarded by a conditional `PROCESSING -> MERGING` |
| Merger mid-merge | Unit artifacts unchanged | Merge is a pure function of unit artifacts; re-run from scratch is deterministic (fixed `marker_time_ms`) |
| Publish succeeded, status write failed | Output in S3 with hash | Retry the status write only; verify object hash instead of re-uploading |
| Whole task or AZ lost | Everything is in DynamoDB/S3 | Another task claims messages after visibility expiry |

Checkpoint granularity is the **unit** (tens to hundreds of changes, minutes of work). We do not rely on ADK `Workflow` resume from session events, because no persistent session store is used ([06](06-agent-and-workflow-design.md)).

## 6. Throttling and degraded modes

- **Per-call**: existing semaphore and 429 backoff.
- **Fleet**: AIMD controller on the concurrency budget (halve on throttle, +1 per quiet minute); the budget is shared through a small DynamoDB counter with TTL leases so N workers do not each assume the full quota (design option; start with a static `tasks x per-task` cap sized below the quota, Q9).
- **Per-job token budget**: configured ceiling; exceeding it stops new LLM calls and marks remaining model-dependent changes `skipped(MODEL_UNAVAILABLE)`. The job still finishes (partial completion) and a re-run of model steps is possible later (`resume_model_steps` operation).
- **Model outage**: circuit breaker opens after repeated failures; units continue deterministically; model-dependent changes are flagged; alarm fires.
- **Bedrock quota changes** are visible as 429 rate; the dashboard tracks it ([11](11-observability-and-cost.md)).

## 7. Poison files

A poison file crashes or stalls whatever processes it (OOM during extraction, parser bug, pathological table).
1. **Admission screening** rejects with a clear 4xx: size above limit (500 MB today), ZIP checks (entries <= 10,000, uncompressed <= 1 GB, compression ratio <= 200 **[VERIFIED]**), encrypted packages, macro-enabled formats.
2. **Per-attempt isolation**: planner and unit work run with memory and wall-clock guards; the cooperative `ExecutionBudget` deadline already exists **[VERIFIED]**; add an RSS guard that aborts the attempt with `RESOURCE_LIMIT`.
3. **Redelivery cap**: after `maxReceiveCount = 3` the message lands in the DLQ; a DLQ consumer marks the job `FAILED(POISON_JOB)` (planner/merge) or the unit `FAILED` with its changes `skipped(UNIT_FAILED)` and lets the job finish.
4. **Quarantine**: inputs copied to `tcs/quarantine/{job_id}/` for engineers; alarm on any DLQ depth above zero.
5. The same GUID is idempotent for a terminal failure; users resubmit under a new GUID after a fix (existing behaviour).

## 8. Partial results: what is guaranteed

- The output is always a **valid document**: a failed unit's slice stays byte-identical to the source (no markers), so the file's accepted view equals the source there and the rejected view equals the source everywhere.
- The result lists **every extracted change** with a status; the counters add up to `changes_total` (checked by the merger; a mismatch fails the merge, so nothing is lost silently).
- A change is never `applied` unless its text invariant and schema check passed in the final merged file, not only in the unit.

## 9. Timeouts and caps

| Scope | Value [ASSUMED unless noted] |
|---|---|
| Job wall clock | 24 h hard cap, then `FAILED(DEADLINE)` and remaining units cancelled |
| Prepare | 2 h; conversion 300 s kill |
| Unit | 30 min (existing workflow timeout is 3,600 s, **[VERIFIED]**); per-tool timeouts as in `tool_config.py` (120 s default, up to 2,400 s) |
| Merge | 2 h |
| LLM call | 180 s (existing `LLM_TIMEOUT`, **[VERIFIED]**) |
| Recovery | Existing: 40 calls, 3 attempts per change, 8 no-progress calls, 1,800 s |
| Per-job LLM calls | Existing 200 per run for a normal file; scaled by unit count with a job ceiling |

## 10. How it is tested

| Failure | Test |
|---|---|
| Duplicate message delivery for each queue | Deliver twice; assert one artifact set and one state transition |
| Kill a unit worker mid-unit | Fault-injection test (process kill); assert re-run produces identical result |
| Lost fan-in | Delete the merge message; assert the sweeper recovers |
| Conditional-write races | Two workers on the same transition; one wins, the other exits cleanly |
| LLM outage | Stub raising 429/5xx; assert deterministic changes still applied and others `skipped(MODEL_UNAVAILABLE)` |
| Poison input | Oversize/zip-bomb/garbage inputs; assert 4xx or `POISON_JOB`, worker survives |
| Counter integrity | Property test: sum of status counts equals `changes_total` for random unit outcomes |
| Publish retry | Fail status write after upload; assert no second upload and correct final state |
