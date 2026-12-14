# 11 - Observability and Cost

**Status:** draft · Related: [02](02-high-level-architecture.md) section 5.4 (cost model), [08](08-reliability-and-failure-handling.md), [10](10-evaluation-and-quality.md)
KB: [09 Production](../agentic-ai/09-production-agentic-ai.md) (signals table, OpenTelemetry notes).

## 1. What exists today **[VERIFIED]**

- Request-ID logging format `%(asctime)s %(levelname)s [%(request_id)s] %(name)s: ...`, ContextVar propagated to threads; request lifecycle lines ("Started", "Finished", "Crashed").
- One INFO line per stage with duration, per mapping run, per patch run (with `failure_reasons` histogram), and per gate decision (outcome, verified/total, `open_by_issue`, failing conditions) (`CLAUDE.md`).
- Per-run `audit.jsonl` and DynamoDB tracking (`current_stage`, `stage_history`, counters).
- LLM usage rows (`llm_usage_tracker_*`) with tokens, latency, stage, agent, `call_id`, de-duplicated.
- Run budgets: 3,600 s workflow, 40 transitions, 200 LLM calls per run.
- CloudWatch log group per environment, 30-day retention. **No metrics, no tracing, no dashboards, no alarms in the repo.** `opentelemetry-sdk` is pinned only as a dependency of ADK.
- Optional cost variables `LLM_INPUT_COST_PER_1K_TOKENS` / `LLM_OUTPUT_COST_PER_1K_TOKENS` exist but have no defaults.

## 2. Traces

- Use OpenTelemetry. ADK ships a telemetry package and the OpenTelemetry API is a dependency; the exact span and attribute schema was **not verified** (KB 09), so Phase 1 inspects real traces before dashboards depend on attribute names **[UNVERIFIED]**.
- One **trace per job**, linked across services by `trace_id` carried in the SQS message attributes (`job_id`, `unit_id`, `trace_id`). Spans: `api.admit`, `prepare` (children: convert, extract, skeleton, shard), `unit` (children: map, resolve, classify, gate, verify, recover, apply), `merge` (children: splice, global_pass, markup, correctness, schema, gate), `publish`; one span per model call and per tool call.
- Export through an ADOT collector sidecar to the organisation's trace backend (X-Ray or equivalent; the standard is **[UNVERIFIED]**, Q9-adjacent). Sampling: 100% of failed/flagged jobs, 10% of successful ones; the audit trail is the complete record regardless.
- Never put document text in span attributes. Allowed attributes: IDs, hashes, counts, codes, durations.

## 3. Metrics

Emitted as CloudWatch Embedded Metric Format lines from stdout (no extra agents), dimensions kept low-cardinality: `stream`, `stage`, `agent`, `status`, `reason_code`, `error_class`, `profile_family` (not per pub; per-pub is in logs).

| Group | Metrics |
|---|---|
| Job | admitted, completed by outcome, duration p50/p95/p99 by size bucket, queue wait, in-flight |
| Units | duration, changes per unit, attempts, failures, DLQ depth |
| Changes | count by status and reason code, automation rate, review rate |
| Quality proxy | applied-with-LLM share, confidence band histogram, editor edits to applied changes (from Vibe editor) |
| LLM | calls, input/output tokens, latency, 429 count, retries, circuit-breaker state, concurrency in use, cache-hit tokens |
| Tools | duration and error by tool; conversion duration and failures |
| Infra | task CPU/memory, planner RSS peak, SQS age of oldest message, DynamoDB throttles, S3 errors |
| Integrity | merge invariant failures (must be 0), schema failures after merge, rejected-view mismatches |
| Cost | tokens and USD per job, per change, per stream; per-stage split |

## 4. Token and cost tracking per job

1. **Source of truth**: ADK events carry `usage_metadata` (KB 09) and LiteLLM responses carry usage; QCU's `ManagedLiteLlm` already records each call with a de-duplicating `call_id` **[VERIFIED]**. Keep that, and add `job_id`, `unit_id`, `role` (resolver/classifier/recovery/selector/parser/summarizer), `model`, `cache_read_tokens`.
2. **Storage**: per-call rows as their own items or S3 JSONL, **not** a growing list in one DynamoDB item (400 KB limit risk, [07](07-memory-and-data-design.md) section 2.8). Totals by atomic `ADD` on the job and unit rows.
3. **Pricing**: a versioned price table in configuration (per model string, per million input/output/cache tokens), with `price_table_version` pinned in the job. The LiteLLM local map shows `us.anthropic.claude-sonnet-5-5` at 2.2 and 11 USD per million input/output tokens **[VERIFIED in the installed map; confirm against the gateway's invoice, Q9]**. The gateway may bill differently (provisioned/on-demand deployments), so reconciliation against the real bill monthly is a requirement.
4. **Job cost report** in `result.json`: tokens and USD by role, calls, retries, and the share spent on calls that ended `needs_review` (wasted spend).
5. **Budgets**: per-job token ceiling (configurable by size bucket; default scales with changes), per-day fleet ceiling with alarm at 80%. Exceeding the job ceiling degrades gracefully ([08](08-reliability-and-failure-handling.md) section 6).
6. **Compute cost** (Fargate vCPU-hours and memory-hours per job) estimated from task metrics and recorded per job, since for most jobs compute dominates tokens.

## 5. Dashboards

1. **Service health**: admission rate, in-flight jobs, queue ages, error rate by class (agent/tool/orchestration/external), DLQ depths.
2. **Throughput and latency**: job duration by size bucket against targets, unit duration distribution, planner and merger memory.
3. **Quality**: automation rate, review rate, reason-code histogram, confidence-band mix, audited SER with bounds (updated weekly), editor-edit rate.
4. **LLM and cost**: tokens and USD per job/change/stream, concurrency, 429 rate, breaker state, top spenders, wasted spend.
5. **Governance**: styles in `draft`/`in_review`, instruction approvals pending, active versions by family, drift scores.
6. **Per-job drilldown**: stage timeline from `stage_history`, unit grid with status, change table filtered by status (what the Vibe editor shows).

## 6. Alerts

| Alert | Condition (initial, tune in staging) | Severity |
|---|---|---|
| Output integrity failure | Any merge invariant or rejected-view mismatch | Page |
| DLQ not empty | Depth > 0 for 5 min | Page |
| Stuck job | `gsi_active` job with no update for 30 min (planner/merger) or 2 h | Ticket, page if repeated |
| Error rate | Unit failure rate > 5% over 30 min | Page |
| LLM throttling | 429 rate > 20% for 10 min, or breaker open | Ticket |
| Cost | Daily spend > 80% of ceiling; single job > 3x median for its size bucket | Ticket |
| Quality drift | Review rate +50% week over week; confidence-band SER outside tolerance; editor edit rate step | Ticket |
| Planner OOM / task restarts | > 2 per hour | Page |
| Auth anomalies | Spike in 401/403 | Ticket |
| Style governance | Draft style waiting > SLA | Notification |

## 7. How it fails and how it is tested

| Failure | Test |
|---|---|
| Document text leaks to logs/spans | Canary-text job; grep all emitted logs, spans and metrics |
| Trace context lost across SQS | Integration test asserts a single trace spans API, prepare, units, merge |
| Cost under-reported (missing or duplicate call rows) | Replay a job with a stub model; assert row count equals call count and totals equal sum; duplicate delivery does not double-count (`call_id`) |
| Metric cardinality explosion | Lint dimension names; no `change_id`, `pub_id`, `job_id` dimensions |
| Price table stale | Monthly reconciliation job compares computed vs billed |
