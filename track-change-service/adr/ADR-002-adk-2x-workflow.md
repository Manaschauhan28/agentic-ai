# ADR-002: ADK 2.x `Workflow` for the per-unit graph

**Status:** Proposed · **Related:** [06](../06-agent-and-workflow-design.md), [KB 04](../../agentic-ai/04-google-adk.md)

## Problem
The brief requires the ADK 2.x `Workflow` primitive, not the deprecated `SequentialAgent`, `ParallelAgent`, `LoopAgent`. The service pins `google-adk==1.38.0`, which has **no `Workflow`** (**[VERIFIED]**: `from google.adk import Workflow` raises `ImportError`). It currently orchestrates with a custom `BaseAgent` stage loop and five `LlmAgent`s, an in-memory session service, and `InMemoryRunner`s.

## Decision
1. Upgrade to **google-adk 2.16.1** (or the then-current 2.x) after the Phase 0 spike. The wheel's metadata is compatible with the service's pins (`Requires-Python >=3.11`, `pydantic>=2.12`, `litellm>=1.84,<1.106.3`, `opentelemetry-api>=1.39,<=1.45.2`, `mcp>=1.24,<3`) **[VERIFIED by reading the wheel]**. A full dependency resolution could not be completed here (the package index was unreachable) so it is **[UNVERIFIED]**.
2. Express **one unit** as a `Workflow` (graph in [06](../06-agent-and-workflow-design.md) section 3): function nodes for deterministic steps, LLM nodes for single-turn proposals, the recovery `LlmAgent` as a node, a bounded back edge for recovery, `JoinNode` for fan-in, explicit `RetryConfig` and `timeout` per node, `max_concurrency` bounded.
3. Job-level stages (`prepare`, `merge`) stay ordinary worker functions that reuse the existing `permitted_actions` logic; they may be wrapped as short `Workflow`s later.
4. The `Workflow` is always the **outer** graph; it is never nested under an `LlmAgent` (documented limitation).
5. Do not use ADK session persistence; sessions are in-memory per unit attempt.

## Alternatives rejected
- **Stay on 1.38 and the custom loop.** Works today, but contradicts the brief, forgoes `RetryConfig`/`timeout`/fan-out and leaves us on the line the project is deprecating.
- **Use deprecated agents on 1.x.** Removal risk; the brief forbids it.
- **LangGraph or Step Functions inside units.** A second framework; the brief names ADK.
- **A persistent `DatabaseSessionService`.** Needs SQL infrastructure; unit resume does not need it ([07](../07-memory-and-data-design.md)).

## Trade-offs
Migration cost: five agents, the orchestrator, imports of `google.adk.skills`/`features` (the 1.x feature flag `SNAKE_CASE_SKILL_NAME`) and ADK-specific tests. 2.x is newer, with a `labs` area and evolving APIs. Benefits: declared retries and timeouts, fan-out, a supported primitive.

## When it fails
If the spike shows behavioural regressions (agent mode defaults, event handling, LiteLLM interplay), keep 1.38 for the recovery agent and implement units with the current loop behind the same unit interface; adopt `Workflow` when stable. `RetryConfig` defaults to retrying all exceptions (5 attempts): a misconfigured node could retry non-idempotent work, so every node sets its policy explicitly.

## How it is tested
CI fails on `DeprecationWarning`; stub-model route and gate tests; golden unit replays on every ADK bump; concurrency test with at least 10 independent units and isolated sessions; the Phase 0 spike runs the five existing agents against the real gateway.
