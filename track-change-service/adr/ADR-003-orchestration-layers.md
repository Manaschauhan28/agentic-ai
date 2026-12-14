# ADR-003: Orchestration layers: SQS + ECS workers + DynamoDB; no Step Functions

**Status:** Proposed · **Related:** [02](../02-high-level-architecture.md) section 7, [08](../08-reliability-and-failure-handling.md)

## Problem
We need three decisions about *who owns what*: the **job** (admit, fan out, fan in, retry, resume), the **unit** (the sequence for one shard), and the **step** (one bounded decision). Today the job layer is an in-process `asyncio.create_task` per request plus a *documented but unwired* EFS file queue with five supervised consumers and five EFS file-lock slots fleet-wide **[VERIFIED by grep: `enqueue` and `supervise_workers` have no production callers]**.

## Decision

| Layer | Owner | Why |
|---|---|---|
| Job | **SQS (3 queues + DLQs) + ECS workers + DynamoDB state** | Durable, cheap, already familiar (the Lambda routers are SQS-triggered); fan-out is tens to low hundreds of units |
| Unit | **ADK `Workflow`** ([ADR-002](ADR-002-adk-2x-workflow.md)) | Mandated; deterministic graph with bounded model nodes |
| Step | Function node or single-turn `LlmAgent` | Least autonomy ([KB 02](../../agentic-ai/02-ai-workflow-vs-agentic-workflow.md)) |

Fan-in: each unit writes its own row and sets `DONE`; the worker that sees all units terminal (verified by a Query, not only a counter) performs the conditional `PROCESSING -> MERGING` transition and enqueues `merge`. A sweeper repairs lost messages ([08](../08-reliability-and-failure-handling.md) section 5).

## Alternatives evaluated
| Option | For | Against | Verdict |
|---|---|---|---|
| **Step Functions Standard + Distributed Map** | Visual state, built-in retries, native fan-out/fan-in, large-scale map | A second orchestrator beside ADK; 256 KB payload limit (needs S3 indirection); cost per state transition; harder local testing; ECS task integration adds IAM and timeout surface; our fan-out is modest | Rejected now; **revisit** if units exceed ~1,000 per job or if the team prefers a managed visual workflow |
| **AWS Batch** | Good for batch compute and array jobs | Queue semantics, retries and visibility we need are bespoke; latency to start; yet another scheduler | Rejected |
| **Current EFS file queue + OS locks** | Already written and tested | Unwired; ties scaling to NFS locks; fleet cap of 5; no DLQ/visibility; hard to observe | Replace |
| **In-process asyncio (today's live path)** | Simplest | A crash loses the job; all work on the API task; no scale-out | Keep only as the `inprocess` backend during migration |
| **SQS FIFO** | Ordering and dedup | Throughput limits; ordering not needed | Standard queues with idempotent consumers |

## Trade-offs
We own fan-in correctness (conditional writes, sweeper) instead of buying it. Mitigation: small, well-tested code with fault injection; DynamoDB conditional updates make races safe.

## When it fails
Lost fan-in or duplicate merge (mitigated by conditional transitions); visibility timeout shorter than a step (heartbeat extension); queue backlog during a throttle (autoscale on backlog per task, fleet LLM budget); a unit that never finishes (unit timeout and DLQ).

## How it is tested
Duplicate-delivery, worker-kill and lost-message tests per queue; concurrent-transition test; a 100-unit synthetic job run end to end in staging; chaos stop of tasks mid-run.
