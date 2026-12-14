# 12 - Deployment and Operations

**Status:** draft · Related: [02](02-high-level-architecture.md) section 6, [07](07-memory-and-data-design.md), [09](09-security-and-audit.md), [14](14-roadmap-and-risks.md)

> **House rule.** `CLAUDE.md` forbids DevOps, Infrastructure and Docker changes from assistant sessions. Everything below is a **proposal for the platform team**; nothing here was applied.

## 1. Today's deployment **[VERIFIED]**

| Item | Value |
|---|---|
| Service | One Fargate service for PG and Analytical; ALB path `/quantum_change_updater/*`; health check `/quantum_change_updater/health` |
| Image | `python:3.13.18-slim-bookworm`, LibreOffice Writer, non-root `appuser`, `gunicorn -k uvicorn.workers.UvicornWorker --timeout 3600 -w 4` on port 8096 |
| Size | Template tiers 1 vCPU/2 GB up to 4 vCPU/8 GB; the pipeline forces 4 vCPU/8 GB per the infrastructure inspection |
| Scaling | Min 1, max 4 tasks; CPU 60% and memory 70% targets; scale-out cooldown 60 s, scale-in 300 s |
| State | Required EFS mount (access point, IAM auth, TLS), 72 h retention |
| Concurrency | `MAX_ACTIVE_WORKFLOWS = 5` slots shared fleet-wide by EFS file locks |
| CI/CD | Jenkins `build.pipeline` / `deploy.pipeline` with `@Library('DevOpsShared@v1')`; `dev` branch to account 961394077744, `main` to 887991000944; stages: template identity check, listener-priority unit test, quality check, release unit, image build to ECR |
| Config | The `env` variable (`dev` or `prod`) selects `8059-Quantum-<env>-application-config` |

## 2. Target ECS layout

| Service | Role | Tasks | Size [ASSUMED, size from the Phase 0 benchmark] | Scaling signal |
|---|---|---|---|---|
| `tcs-api` | Admission, status, results, review decisions | 2 minimum for availability | 1 vCPU / 2 GB | CPU 60%, request count |
| `tcs-planner-merger` | `prepare` and `merge` messages | 1-4 | 8 vCPU / 32 GB (memory sized to the largest document until streaming extraction lands) | SQS backlog per task on `prepare` + `merge` (target 1-2 messages per task) |
| `tcs-unit-worker` | `unit` messages | 2-30 | 2 vCPU / 8 GB, concurrency 1 unit per task | Backlog per task on `unit` queue (target 2-4), cap = fleet LLM budget / per-task concurrency |
| `tcs-style-batch` | Style learning, evaluation | 0 normally; run-task or schedule | 4 vCPU / 16 GB | On demand |

Queues: `tcs-prepare`, `tcs-unit`, `tcs-merge`, each with a DLQ (`maxReceiveCount = 3`), SSE, visibility timeout = step estimate plus heartbeat extension ([08](08-reliability-and-failure-handling.md)). Task-role policies: [09](09-security-and-audit.md) section 2. The ALB route and port stay the same so the Lambda routers do not change.

**Why split planner-merger from unit workers.** Whole-document work needs a big memory envelope for a few tasks; unit work needs many small identical tasks. One service would force every task to the large size and scale on the wrong signal. If the benchmark shows the largest job fits comfortably in a unit-worker size, merge the two services.

**EFS.** Becomes optional scratch ([ADR-004](adr/ADR-004-state-in-dynamodb-and-s3.md)). Keep the mount during the migration; remove the dependency on file locks only after the queue path is the default.

## 3. Migration path (strangler)

1. Add `PROCESSING_BACKEND=inprocess|queue` (default `inprocess` = today's behaviour, including its `asyncio.create_task` path **[VERIFIED]**).
2. Roll out DynamoDB tables, queues and the new services with the flag off.
3. Turn on `queue` per `source_type`/profile in staging, then prod, with one-line rollback.
4. Retire the unused EFS queue/supervisor code and the slot locks only after two stable releases.

## 4. Configuration

Plain environment variables or non-secret config (names; values per environment): queue URLs, table names, bucket and prefixes, `PROCESSING_BACKEND`, model strings per role, thresholds, shard limits (`UNIT_MAX_CHANGES`, `UNIT_MAX_XML_BYTES`), LLM budgets (`LLM_MAX_CONCURRENCY`, per-job token ceiling), schema registry location, price table version. **Secrets** only in Secrets Manager ([07](07-memory-and-data-design.md) section 7). The existing `env=dev|prod` selector and "remove stale `LLM_MODEL` overrides in prod" rule stay **[VERIFIED in CLAUDE.md]**. All config is validated at startup by Pydantic settings; a missing value fails the task health check instead of failing mid-job.

## 5. CI/CD

Existing Jenkins pipelines stay; stages added (proposal): lint and type check (the service has Ruff-style conventions in notes, not enforced in CI **[UNVERIFIED]**); deterministic suite with the 80% coverage gate (existing); **fail on `DeprecationWarning`** (ADK migration, KB 04); schema-registry integrity check (hashes match); splice/merge invariant suite; frozen-set replay; model-in-the-loop evaluation job for prompt/model/threshold changes ([10](10-evaluation-and-quality.md)); dependency lock file with pinned transitive versions and a vulnerability scan; image scan; deploy to staging; smoke test (a canary document end to end); promote.

Dependencies: pin ADK, LiteLLM, lxml, LibreOffice package version in the image; re-resolve whenever ADK moves (known fragile ranges: `fastapi` and `litellm` are capped for ADK/MCP compatibility per `requirements.txt` comments **[VERIFIED]**).

## 6. Rollout and rollback

- **Versions**: `pipeline_version` (code + prompts + thresholds + policy) is pinned into each job. Queue messages carry `schema_version` and `pipeline_version`. Workers accept N and N-1; they refuse unknown versions by returning the message (visibility timeout) so a newer worker handles it.
- **Deploy**: ECS rolling update with the existing deployment circuit breaker and rollback **[VERIFIED]**; workers stop polling on SIGTERM and finish or hand back the current message (set `stopTimeout` above the longest step or rely on redelivery, which is safe because every step is idempotent).
- **Feature flags** per profile/pub: `shadow` (run and record, do not publish), `active`, `disabled`.
- **Rollback**: previous image; DynamoDB attributes are additive so older code ignores new fields; roll back style or instruction versions with the pointer flip ([05](05-style-engine.md)); thresholds are versioned config.
- **Canary**: shadow a new version on a copy of live traffic and compare per-change outcomes before enabling.

## 7. Operations runbooks

### 7.1 Onboard a new Analytical pub
1. Register the pub (`pub_id`, name, owner, DTD family from a sample's DOCTYPE) in the pub registry.
2. Collect clean human-authored XMLs for each content type (minimum 20 files); confirm provenance and absence of `atict` markup.
3. Run the Style Engine batch; read the evaluation report: role-reconstruction accuracy, family fit, stability.
4. If the pub fits a family at or above the threshold, it inherits; otherwise approve an override (or a full pub profile).
5. Style owner reviews the rule diff and examples; approve; activate (transaction).
6. Run a 10-document shadow with tracked-change samples; audit 100% of changes; proceed to `active` when the sample meets [10](10-evaluation-and-quality.md) section 1.4.
7. Add any pub-level instructions through the review endpoint; approver confirms parsed rules.

### 7.2 Onboard a new PG jurisdiction or content type
Follow [03](03-pg-pipeline.md) section 7; the runbook step list is identical, with the schema registry entry and `PgProfile` as the artifacts and a 30-document corpus for evaluation.

### 7.3 Other recurring procedures
| Procedure | Steps |
|---|---|
| **DLQ non-empty** | Identify job/unit, read `quarantine/` and audit, classify (poison input, bug, outage); fix or mark failed; redrive only after the cause is fixed |
| **Stuck job** | Check `gsi_active`, unit grid, queue ages; the sweeper re-enqueues lost messages; manual `resume` operation for a job after a fix |
| **Model outage or throttling** | Confirm breaker state; jobs continue deterministically; after recovery run `resume_model_steps` for affected jobs |
| **Rotate gateway key** | Update the secret; workers refresh on 401/403 or 900 s cache expiry; verify with a canary |
| **Cost spike** | Cost dashboard by role and stream; check recovery-agent loops, retry storms, an unregistered pub using the default profile |
| **Bump ADK/LiteLLM** | Branch; run deprecation-as-error CI, golden unit replays, model-in-the-loop evaluation; staged rollout |
| **Roll back a style** | Flip `ACTIVE` to the previous version; record reason; new jobs pin it; re-run flagged audit sample |
| **Data deletion request** | Delete job artifacts by `job_id` prefix; keep identifier-only audit events |
| **Quarterly access review** | Governance principals and role mappings |

## 8. How it fails and how it is tested

| Failure | Test |
|---|---|
| Scale-in kills a task mid-unit | Chaos test in staging: stop tasks during a load run; assert completion and identical results |
| Mixed-version fleet | Run N and N-1 workers together on a replay; assert no message loss and consistent results |
| Mis-sized planner | Load test with the largest synthetic document; record peak RSS; alarm margin 30% |
| Queue misconfiguration (no DLQ) | Infrastructure policy test in CI over the template |
| Config missing in an environment | Startup validation test per environment file |
