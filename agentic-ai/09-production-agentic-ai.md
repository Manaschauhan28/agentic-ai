# 09 - Production Agentic AI Engineering

**Prerequisites:** ch.04-08. **Last verified:** 2026-12-11

## Project structure

```
src/docsvc/
  api/            # FastAPI routers, request/response models (thin)
  orchestration/  # Workflow graph, agents, callbacks (decisions)
  tools/          # Deterministic functions: parsing, validation, patching (pure, testable)
  adapters/       # MCP toolsets, DB, queues (I/O)
  config.py       # Pydantic Settings (env-driven)
  observability.py
tests/            # unit / integration / eval
```
Keep **business logic in `tools/`** (no LLM, no framework imports) and orchestration in
`orchestration/`. That separation is what makes the deterministic half unit-testable.

## FastAPI + ADK Runner [RUN]

This service ran under `TestClient` with the LLM-free workflow from ch.04
(`examples/verified/service/`): 2 tests passed (happy path and 422 validation).

```python
from __future__ import annotations

import logging
import os
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from google.adk import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel, Field

from pipeline import workflow

log = logging.getLogger("docsvc")
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                    format='{"t":"%(asctime)s","lvl":"%(levelname)s","msg":"%(message)s"}')

class RunRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=20_000)

class RunResponse(BaseModel):
    run_id: str
    result: str | None
    elapsed_ms: int

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Swap InMemorySessionService for a persistent service in production.
    app.state.runner = Runner(app_name="docsvc", node=workflow,
                              session_service=InMemorySessionService(),
                              auto_create_session=True)
    yield
    # close MCP toolsets / DB pools here

app = FastAPI(lifespan=lifespan)

@app.post("/run", response_model=RunResponse)
async def run(req: RunRequest) -> RunResponse:
    run_id, start = str(uuid.uuid4()), time.perf_counter()
    last = None
    try:
        async for ev in app.state.runner.run_async(
            user_id=req.user_id, session_id=run_id,
            new_message=types.Content(role="user", parts=[types.Part(text=req.text)])):
            if ev.output is not None:
                last = ev.output
    except Exception:
        log.exception("run_failed run_id=%s", run_id)
        raise HTTPException(status_code=502, detail="orchestration failure")
    ms = int((time.perf_counter() - start) * 1000)
    log.info("run_ok run_id=%s elapsed_ms=%d", run_id, ms)
    return RunResponse(run_id=run_id, result=str(last), elapsed_ms=ms)
```

Production changes: replace `InMemorySessionService` with a persistent service; create one
`Runner` per process in `lifespan`; close MCP toolsets on shutdown; return `202` + job id
for long runs (below); never log document contents or secrets.

## Configuration and secrets

Use `pydantic-settings` (not verified in this session; install separately) with environment
variables. In AWS, fetch secrets at startup with `boto3` `secretsmanager.get_secret_value`
(**[UNRUN]**), cache them in memory, and rotate via redeploy or TTL refresh. Never put secrets
in prompts, tool arguments, state or logs.

## Observability

| Signal | What to record |
|--------|----------------|
| Logs | JSON; `run_id`, `session_id`, agent, tool, outcome, duration |
| Traces | Span per model call and tool call; delegation edges |
| Metrics | Latency p50/p95, error rate by class, tokens per run, cost per run, tool-call count |
| Audit | Every proposed plan, every approval, every applied patch |

OpenTelemetry API is installed as an ADK dependency (`opentelemetry-api 1.45.2`). ADK ships a
`telemetry` package and an `adk telemetry` CLI group; ADK plugins include auto-tracing helpers.
The exact span/attribute schema was **not verified**; inspect your traces before building dashboards.
`Event.usage_metadata` exists on every event and is the natural source for token accounting.

## Reliability

- **Timeouts** on every model, tool and MCP call.
- **Retries** with exponential backoff and jitter, only for idempotent or deduplicated operations.
  Workflow nodes accept `RetryConfig(max_attempts, initial_delay, max_delay, backoff_factor, jitter, exceptions)`.
- **Circuit breaker** around flaky external services (implement in `adapters/`).
- **Idempotency:** derive an idempotency key from `(document_id, change_id, plan_hash)` and make the patcher a no-op if already applied.
- **Rate limiting & quotas** per tenant; **cost budgets** per run enforced in code.

## Long-running work and human approval

Do not hold an HTTP request open. Pattern: `POST /runs` -> persist job -> enqueue -> worker runs
the workflow -> pauses at a human-review node -> resumes when a decision arrives. ADK
`Workflow` nodes can wait for input and are reconstructed from session events on resume
(verified in source docs), so a **persistent** session store is a prerequisite.

## Multi-tenancy and security

Scope session ids and storage by tenant; per-tenant credentials for MCP via `header_provider`;
verify that retrieved memory is filtered by tenant. Apply ch.05 MCP controls; run containers
as non-root with read-only filesystems and egress rules.

## Classifying failures

| Class | Symptoms | Evidence | Response |
|-------|----------|----------|----------|
| Agent failure | Wrong tool, bad plan, hallucinated argument | Model event content; tool args fail validation | Improve prompt/tools/context; add validation; eval |
| Tool failure | Exception or error result from your function | Tool span error; `on_tool_error` | Fix code; retry if idempotent |
| Orchestration failure | Wrong route, loop, missing state key, deadlock | Workflow node statuses; state deltas | Fix graph; add bounds |
| External service failure | Timeouts, 5xx, auth errors from model/MCP/DB | Span error with network status | Retry/backoff, breaker, fallback, alert |

Tag every error with one of these classes at the point it is caught; dashboards then show
where reliability actually breaks.

## Docker, CI/CD, rollback

Multi-stage image, pinned dependency lock file, non-root user, health endpoint. CI: lint, type
check, unit tests, deterministic integration tests, eval suite with a pass threshold, build,
scan, deploy to staging, smoke test. Deploy with versioned images and keep the previous
version for instant rollback; version prompts and eval sets with the code. Cloud Run via
`adk deploy` exists in the CLI but was **not executed** here.
