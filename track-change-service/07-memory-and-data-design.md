# 07 - Memory and Data Design

**Status:** draft · Related: [02](02-high-level-architecture.md), [05](05-style-engine.md), [08](08-reliability-and-failure-handling.md), [ADR-004](adr/ADR-004-state-in-dynamodb-and-s3.md)
KB: [08 Context engineering and memory](../agentic-ai/08-context-engineering-and-memory.md), [09](../agentic-ai/09-production-agentic-ai.md).

## 1. Short-term vs long-term memory

| Kind (KB ch.08) | What it is here | Where it lives | Lifetime | Write policy |
|---|---|---|---|---|
| Working | Inputs to one LLM call: candidate IDs, excerpts, style slice, rules | In-process Python objects; ADK session state with `temp:` keys | One unit execution | Never persisted except as the call record (hashes and token counts, optionally the redacted prompt in S3) |
| Working (workflow) | ADK `Workflow` node outputs for one unit | `InMemorySessionService`, as QCU does today **[VERIFIED]** | One unit attempt | Discarded; the durable record is our unit artifact |
| Episodic | Job history, per-change outcomes, editor decisions | DynamoDB + S3 | 180 days hot, then S3 only (Q13) | Written by code at defined transitions |
| Semantic | Learned style profiles, schema registry | S3 + DynamoDB pointer | Versioned, immutable | Only through the Style Engine pipeline with human approval |
| Procedural | Instruction rules, skills, prompts, thresholds | DynamoDB (rules), repo (skills, prompts), config (thresholds) | Versioned | Rules after deterministic validation; code through CI |

**Decisions.**
- **No ADK `MemoryService`.** Retrieval is a keyed lookup by `(pub, content_type)` or `(jurisdiction, content_type)`, not a similarity search. A vector store would add infrastructure with no accuracy benefit and a poisoning surface ([KB 08](../agentic-ai/08-context-engineering-and-memory.md) failure table).
- **No persistent ADK session store.** ADK 2.16.1 ships `InMemory`, `Sqlite`, `Database` (SQLAlchemy) and `VertexAi` session services; **none uses DynamoDB** **[VERIFIED in the wheel's `sessions/`]**. `Workflow` can resume from session events, but we do not rely on it: a unit is small and idempotent, so resume = re-run the unit from its last artifact. This avoids introducing a SQL database.
- **Nothing from a document or instruction is ever stored as a "fact".** Only structured rules that passed validation are stored. This is the memory-poisoning defence.

## 2. DynamoDB tables

All on-demand, encryption at rest, deletion protection and 35-day PITR, matching the existing template conventions **[VERIFIED]**. New tables use the prefix `tcs_`. Existing tables stay (see 2.8).

### 2.1 `tcs_jobs`

| Field | Detail |
|---|---|
| PK | `job_id` (S) = the request GUID (unchanged identifier) |
| Core attributes | `schema_version`, `stream` (`pg`/`analytical`), `jurisdiction`, `content_type`, `pub_id`, `release`, `master_guid`, `request_sha256`, `state`, `stage`, `outcome`, `counters` (map: total, applied, already_applied, needs_review, skipped, failed), `units_total`, `units_done`, `s3_prefix` |
| Pins (reproducibility) | `pipeline_version`, `policy_version`, `schema_ref` {id, version, sha256}, `style_ref` {key, version, sha256}, `instruction_ref` {file_version, pub_version}, `models` {role: model string}, `marker_time_ms` |
| Control | `version` (int, optimistic lock), `created_at`, `updated_at`, `active_state` (present only while not terminal) |
| GSI `gsi_master` | PK `master_guid`, SK `created_at`: Analytical lookups by master GUID (the existing JOBS key) |
| GSI `gsi_active` (sparse) | PK `active_state`, SK `updated_at`: the stuck-job sweeper; terminal jobs drop out of the index |
| Item size | Under 10 KB; enforced by Pydantic validators |

### 2.2 `tcs_units`

PK `job_id`, SK `unit_id` (`u0001`...). Attributes: `state` (PENDING/RUNNING/DONE/FAILED), `attempt`, `shard_root` (XML node identity + Word paragraph range), `change_count`, `slice_bytes`, `artifact_prefix`, `worker_id`, `started_at`, `finished_at`, `error_code`, `usage` {llm_calls, tokens_in, tokens_out, usd}. Access: query all units of a job.

### 2.3 `tcs_change_results`

PK `job_id`, SK `change_seq` (zero-padded document order) plus `change_id` attribute (QCU's `event_id`).

| Attribute | Notes |
|---|---|
| `status` | `applied` / `already_applied` / `not_applicable` / `needs_review` / `skipped` / `failed` ([ADR-009](adr/ADR-009-result-contract.md)) |
| `reason_code` | The existing 13 `ReasonCode` values plus new ones in [08](08-reliability-and-failure-handling.md) |
| `confidence`, `confidence_band` | Calibrated value and band (`high`/`medium`/`low`) |
| `decided_by` | `rule` / `llm` / `agent` / `human` |
| `kind`, `markup` | `insert`/`delete`/`replace`/`format`/`move`/`structural`; `add`/`del`/`chgm` |
| `word_loc`, `xml_loc` | Compact locators; detail in S3 |
| `unit_id`, `attempt` | For idempotent overwrite |
| `detail_uri` | S3 pointer for evidence, before/after excerpts, proposals |
| GSI `gsi_status` | PK `job_id#status`, SK `change_seq`: the review queue ("all `needs_review` in order") |
| Item size | At most 4 KB, enforced; excerpts truncated to 300 characters |

Write cost is negligible: 10,000 items x 3 write units is about 30,000 write units per large job.

### 2.4 `tcs_style_profiles`

PK `profile_key` (`pub#{pub_id}#{content_type}` or `family#{family_id}#{content_type}`), SK `v#{n:06d}`, plus two reserved SKs: `ACTIVE` (pointer item `{version}`) and `MEMBERSHIP` (pub -> family assignment, distance, evaluated at version). Attributes: `status` (`draft`, `in_review`, `approved`, `active`, `retired`, `rolled_back`), `s3_uri`, `sha256`, `size_bytes`, `stats_uri`, `sample_manifest_uri`, `eval` {metrics}, `created_by`, `approved_by`, `approved_at`, `supersedes`, `family_ref`. GSI `gsi_status` (PK `status`, SK `created_at`) is the review queue. Activation flips `ACTIVE` in a **transaction** with the status change.

### 2.5 `tcs_instructions`

PK `scope_key` (`file#{job_id}` or `pub#{pub_id}#{content_type}`), SK `v#{n:06d}`. Attributes: `raw_sha256`, `raw_uri` (S3), `rules` (list of structured rules; at most 100 KB, else an S3 pointer), `status` (`pending_confirmation`, `active`, `rejected`, `superseded`), `conflicts` (list: rule id, schema finding), `unparsed_spans`, `created_by`, `approved_by`, `parser_model`, `parser_prompt_hash`.

### 2.6 `tcs_schemas`

PK `schema_id`, SK `v#{n}`: `kind` (`dtd`/`xsd`), `s3_uri`, `sha256`, `applies_to` (profile keys and DOCTYPE basenames), `status`, `markup_aware` (bool: whether it declares `atict` markers; today always false, see Q1).

### 2.7 `tcs_review_decisions`

PK `job_id`, SK `change_id#decision_seq`. Attributes: `decision` (`accept_proposal`, `edit`, `reject`, `mark_wrong`, `mark_right`), `proposal_rank`, `editor_id` (from the OIDC subject), `at`, `comment_uri`. This is both the review log and the feedback stream to evaluation ([10](10-evaluation-and-quality.md)).

### 2.8 Existing tables

| Table | Use now | Change |
|---|---|---|
| `jobs_pg`, `jobs_analytical_document_track` (`MASTER_GUID`+`GUID`) | JOBS handoff (`TAG & MERGE`, `EDITOR_READY`, ...) | **Unchanged**; owned by intake services; policy "confirmed Converted upload sets `EDITOR_READY`" stays |
| `change_updater_{pg,analytical}_metadata` | Per-run status, stage history, counters | Superseded by `tcs_jobs`; keep writing during migration for dashboards, then retire |
| `llm_usage_tracker_{PG,anaytical}` | Token and call usage; stores an `llm_calls` list and a `call_ids` set **inside one item** | **Risk**: DynamoDB items are limited to 400 KB; at about 300 bytes per call a job with more than about 1,300 calls approaches the limit. Move per-call rows to their own items (`PK job_id`, `SK call#id`) or S3 JSONL, keep totals with atomic `ADD` |

## 3. Access patterns

| # | Pattern | Served by |
|---|---|---|
| AP1 | Get job by id | `tcs_jobs` GetItem |
| AP2 | Find jobs for a master GUID | `gsi_master` |
| AP3 | List units of a job | `tcs_units` Query |
| AP4 | Page changes of a job in document order | `tcs_change_results` Query |
| AP5 | List `needs_review` changes of a job | `gsi_status` Query on `job_id#needs_review` |
| AP6 | Active style for (pub, content type), with family fallback | GetItem `ACTIVE` pointer, then profile item; fallback `MEMBERSHIP` -> family pointer |
| AP7 | Style/instruction review queue | `gsi_status` on `tcs_style_profiles`; scan-free |
| AP8 | Rules for file + pub | GetItem on `tcs_instructions` latest `active` version (two reads) |
| AP9 | Stuck-job sweeper | `gsi_active` Query on `active_state` with `updated_at` older than threshold |
| AP10 | Cost roll-up per job | Query usage items; or `usage` totals on `tcs_jobs` |
| AP11 | Decisions for a change or job | `tcs_review_decisions` Query |
| AP12 | Schema for a DOCTYPE basename | `tcs_schemas` (cached in process; small) |

## 4. Write policies

1. **State transitions are conditional.** `UpdateItem ... ConditionExpression: state = :expected AND version = :v`. A worker that loses the race stops without error.
2. **Counters use atomic `ADD`**, never read-modify-write. `units_done` is advisory; the authority is the set of unit rows, and the merger recounts before acting.
3. **Idempotent change writes.** `PutItem` with `attribute_not_exists(job_id) OR attempt <= :a`: a retried unit overwrites its own earlier attempt but never a later one.
4. **Idempotency key for application** is `(job_id, change_id, plan_hash)` ([KB 09](../agentic-ai/09-production-agentic-ai.md)). `plan_hash` is the SHA-256 of the canonical applied edit (operation, target identity, payload). A repeated application is a no-op; QCU's `already_applied` outcome is the same idea.
5. **Governance writes** (style approval, instruction approval, activation) require an authenticated principal and are recorded with `approved_by`/`approved_at`; they are never performed by a worker role.
6. **Hot keys.** `gsi_active` is sparse and small. `tcs_change_results` is partitioned by `job_id`; a 10,000-item job writes at most a few hundred items per second, well inside a partition's limits.

## 5. S3 layout

Bucket `8059-quantum-<env>` is unchanged **[VERIFIED]**. The existing published-output layout is a contract with other services and is **not** changed:
`Conversion/PG/<content_type>/Converted/<guid>/<name>.xml` and `Conversion/analytical-material/<pub>/<release>/Converted/<guid>/<name>.xml`.

New prefix `tcs/` (Phase 1+):

```
tcs/jobs/{job_id}/input/            manuscript.docx|doc, source.xml (copies, SHA-256 recorded)
tcs/jobs/{job_id}/prepare/          normalized.docx, conversion.json, all_changes.json, word_nodes.json,
                                    xml_index.json, plan.json
tcs/jobs/{job_id}/units/{unit_id}/  in/slice.xml, in/changes.json,
                                    a{attempt}/{mapping,patch_results}.json, a{attempt}/slice.out.xml, result.json
tcs/jobs/{job_id}/merge/            merged.xml, validation.json, correctness.json, reconciliation.json
tcs/jobs/{job_id}/result/           result.json, changes.jsonl, output.xml (tracked)
tcs/jobs/{job_id}/audit/            events-{yyyymmddThhmmss}.jsonl   (append-only objects)
tcs/styles/{pub|family}/{ctype}/v{n}/  profile.json, stats.json, sample_manifest.json, evaluation.json
tcs/schemas/{schema_id}/v{n}/       the DTD/XSD files, as published
tcs/instructions/{scope}/v{n}/raw.txt
tcs/eval/{set_id}/                  frozen evaluation sets and labels
```

Rules: every object written has `sha256` in its metadata and is referenced by hash from DynamoDB (as QCU does with `ArtifactRef`); versioning stays on (reprocessing already requires it **[VERIFIED]**); publication keeps `If-None-Match: *` and post-upload verification.

## 6. Where large profiles live, and why

A style profile holds role definitions, hierarchy rules, attribute distributions and exemplar references. With exemplars and evidence it can reach **50-300 KB [ASSUMED]**, and its statistics file several MB. DynamoDB's 400 KB item limit leaves no margin, large items cost more per read, and profiles are immutable versioned documents that humans diff. **Decision:** the profile and statistics live in S3 under an immutable versioned key; DynamoDB holds a small item with pointer, SHA-256, status and metrics. Readers verify the hash after download. Rejected: storing the profile in DynamoDB split across chunk items (complex reads, partial-write risk).

## 7. Secrets Manager

Holds only genuine secrets: the AI-gateway key and endpoint (`AI_GATEWAY_TENANT_KEY`, `AI_GATEWAY_ENDPOINT` in `8059-Quantum-<env>-application-config`), Contenta credentials, OIDC client secrets if the API validates tokens. **Not** stored there: table names, bucket names, queue URLs, thresholds (plain configuration), and AWS credentials (task roles). Secret values are never put in prompts, state, tool arguments or logs; QCU's `redact_secrets()` stays on every outbound error path **[VERIFIED]**.

## 8. Retention and size limits

| Data | Retention [ASSUMED, confirm Q13] | Size limit and enforcement |
|---|---|---|
| `tcs_jobs`, `tcs_units`, `tcs_change_results` | 180 days TTL; S3 `result/` kept longer | Items at most 10 KB / 4 KB, Pydantic validators |
| S3 `prepare/`, `units/` | 30 days lifecycle | Per-object checks in code |
| S3 `result/`, published XML | Per business retention | n/a |
| S3 `audit/` | 7 years; optional S3 Object Lock (compliance mode) | n/a |
| Style profiles, instruction versions | Forever (immutable), `retired` status hides them | Profile at most 2 MB, stats at most 50 MB |
| LLM prompts/responses | Hashes and token counts always; redacted bodies only in a debug-flagged job, 14 days | No document text in logs |
| EFS scratch | 72 h (existing cleanup) | Not a source of truth |

Note: the task role has no `s3:DeleteObject`; expiry therefore uses S3 lifecycle rules, which need no task permission **[VERIFIED role policy]**.

## 9. How it fails and how it is tested

| Failure | Test |
|---|---|
| Lost update on `tcs_jobs` | Concurrent-writer test against DynamoDB Local (the repo has an opt-in `Tests/live/dynamodb.py` harness **[VERIFIED]**) |
| Retried unit writes duplicate rows | Replay a unit twice; assert row set identical |
| Item exceeds 400 KB | Property test on the Pydantic models; load test with 2,000 simulated LLM calls |
| Profile hash mismatch | Corrupt object test; reader must refuse and fall back to family/default |
| Activation flips two profiles | Transaction test with injected failure |
