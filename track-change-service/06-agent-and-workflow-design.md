# 06 - Agent and Workflow Design

**Status:** draft · Related: [02](02-high-level-architecture.md), [03](03-pg-pipeline.md), [04](04-analytical-pipeline.md), [08](08-reliability-and-failure-handling.md), [ADR-002](adr/ADR-002-adk-2x-workflow.md), [ADR-014](adr/ADR-014-agents-vs-workflow-nodes.md)
KB: [02](../agentic-ai/02-ai-workflow-vs-agentic-workflow.md), [03](../agentic-ai/03-single-agent-vs-multi-agent.md), [04](../agentic-ai/04-google-adk.md), [08](../agentic-ai/08-context-engineering-and-memory.md), [11](../agentic-ai/11-advanced-agentic-patterns.md) (propose/dispose pattern and verified example `examples/verified/propose_dispose`).

## 1. Verified framework facts this design depends on

| Claim | Status |
|---|---|
| `google.adk.Workflow`, `Event(route=...)`, `JoinNode`, `RetryConfig(max_attempts, initial_delay, max_delay, backoff_factor, jitter, exceptions)`, `Workflow(max_concurrency=...)`, `node(..., retry_config=, timeout=, parallel_worker=, max_parallel_workers=, rerun_on_resume=)` exist in `google-adk 2.16.1` | **[VERIFIED]** read in the 2.16.1 wheel |
| The service's pinned `google-adk 1.38.0` has **no** `Workflow` (`ImportError`) | **[VERIFIED]** by execution |
| `RetryConfig` defaults: 5 attempts, retries on **all** exceptions except configuration/invariant errors | **[VERIFIED]** in source. We therefore always set `exceptions` and `max_attempts` explicitly |
| `LlmAgent.include_contents` is `'default'` or `'none'`; `mode` is `chat`, `task` or `single_turn`; default is `single_turn` as a workflow node | **[VERIFIED]** in `agents/llm_agent.py` |
| `LiteLlm(model, **kwargs)` exists; for Claude routed through Bedrock, Anthropic or an unrecognised proxy name, `capabilities.output_schema_and_tools = False` | **[VERIFIED]** in `models/lite_llm.py` (`_resolve_capabilities`). **Consequence:** an agent that uses `output_schema` must have **no tools** |
| A `Workflow` cannot yet be a sub-agent of an `LlmAgent` | Stated in the ADK deprecation notices (KB 04); **[ASSUMED]** still true in 2.16.1. The design keeps the `Workflow` as the outer graph and never nests it under an agent |
| Session services in 2.16.1: InMemory, Sqlite, Database (SQLAlchemy), VertexAi; **no DynamoDB** | **[VERIFIED]** |
| Behaviour of `LlmAgent` nodes, `parallel_worker`, and `JoinNode` under load; end-to-end run on Bedrock | **[UNRUN]** (no credentials here) |

Phase 0 must run a spike on ADK 2.16.1 with the real gateway to turn the **[UNRUN]** rows into evidence ([14](14-roadmap-and-risks.md)). A full `pip --dry-run` resolution of the service's pins with `google-adk==2.16.1` could not complete in this environment (the package index was unreachable); wheel metadata ranges are compatible but the resolution is **[UNVERIFIED]**.

## 2. Code vs LLM vs agent: stage by stage

Test from KB 02: "could this node be an `if`?" From KB 03: climb the ladder only when the lower rung demonstrably fails.

| Stage | Rung | Decision |
|---|---|---|
| Validate, convert, extract, skeleton, shard, splice, markup, correctness, gate, publish | Plain code | Rules are exact; model use would reduce reliability |
| Map by exact/context/fuzzy | Plain code | Scores are auditable and cheap |
| Choose among candidates | **Single LLM call, structured output, no tools** | One bounded semantic decision; no tool loop needed |
| Classify added content | **Single LLM call, structured output, no tools** (after a code prior) | Same |
| Parse instructions; summarise style | **Single LLM call, structured output** | Same; offline or at submission |
| Recover failed mappings | **One agent with tools** (existing `ConversionAgent`) | The path depends on what each failure reveals; the only place agentic control earns its cost |
| Choose a correction operation | Single call selecting from code-issued IDs (existing) | Cannot author XML |

**Why not multi-agent.** KB 03: specialists help with tool overload, differing security boundaries, or independent parallel subtasks.
Here only one step uses tools, all tools share one trust level (they edit an in-memory mapping workspace, never the XML), and tool count is 9, below the ~10-tool guideline. The single-turn LLM calls are *not* separate agents with delegation; they are workflow nodes with their own prompt and output schema. A supervisor would add model calls to do what a graph edge does for free, and would make the path emergent instead of auditable. Revisit only if the recovery agent's tool-selection accuracy is *measured* to degrade as capabilities grow (ADR-014).

## 3. Unit workflow (ADK 2.x `Workflow`)

```mermaid
flowchart TD
    S([START]) --> L[load_unit\nfunction]
    L --> M[map_changes\nfunction: T0-T4]
    M --> X{split by need\nfunction, routes}
    X -- resolved --> J
    X -- ambiguous --> R[resolve_candidates\nLLM node, bounded fan-out]
    X -- added content --> C[classify_added\nprior function then LLM node]
    R --> J[JoinNode]
    C --> J
    J --> G[gate_proposals\nfunction: validate all proposals]
    G --> V[simulate_and_verify\nfunction: patch on slice copy,\nlocal schema check, text invariants]
    V --> D{open failures and\nrecovery budget left?}
    D -- yes --> A[recover\nConversionAgent: tool-loop LlmAgent]
    A --> V
    D -- no --> P[apply_and_markup\nfunction: patch slice, derive atict markers]
    P --> U[verify_unit\nfunction: accepted and rejected views]
    U --> E[emit_result\nfunction: write artifacts, change rows]
```

**Execution flow.** A unit enters with its slice and changes. `map_changes` runs the deterministic tiers and returns every change with a status and a confidence. Only changes the tiers cannot settle reach an LLM node;
resolved ones skip it. The join gathers proposals. `gate_proposals` is where every LLM output is validated (section 5); invalid or low-confidence proposals are dropped to `needs_review`, never repaired by the model.
`simulate_and_verify` patches a *copy* of the slice and checks the invariants. Remaining failures may go to the recovery agent (bounded, as today: at most 2 recovery attempts, 40 calls, 3 attempts per change)
and back through verification; this back edge is the bounded loop (counter in workflow state, guard on the route). Finally the slice is patched for real, markers are derived by diffing source against result
(`xml_track_changes`), and both projections are checked.

**ADK settings.**
- `Workflow(max_concurrency=N)` bounds parallel branches; LLM fan-out inside `resolve_candidates`/`classify_added` also uses a per-task semaphore equal to `LLM_MAX_CONCURRENCY` (existing default 10). `parallel_worker=True` is evaluated in the spike; the safe fallback is an `asyncio.gather` with the semaphore inside a function node.
- Every node sets `timeout` and an explicit `RetryConfig`: **deterministic nodes get `max_attempts=1`** (a failure is a bug or bad input, not a transient), **LLM nodes** retry only on transient provider exceptions (rate limit, timeout, 5xx) with backoff and jitter, **the apply node never retries on its own** (idempotency is by `plan_hash`, section 5).
- Session: `InMemorySessionService`, one session per unit attempt, deleted at the end (QCU's pattern). State keys are namespaced `unit:`; scratch values use `temp:`.
- The Workflow is the outer graph; the recovery `LlmAgent` is a node in it, not a sub-agent of an agent.

### 3.1 Job-level stages are not ADK

`prepare` and `merge` are ordinary worker functions that call the same deterministic tools (planner: extract, skeleton, shard; merger: splice, global pass, markup, correctness, gate). They can be expressed as short `Workflow`s too (the existing orchestrator is already a stage graph), but job-level durability, fan-out and retries are SQS and DynamoDB concerns ([ADR-003](adr/ADR-003-orchestration-layers.md)). Existing `permitted_actions(state)`, which derives the next stage from hash-bound artifacts, is preserved inside them because it is the source of idempotent resume ([01](01-existing-code-assessment.md) row 16).

## 4. Agents and LLM nodes

| Name | Type | Tools | Output schema | Context in | Used by |
|---|---|---|---|---|---|
| `CandidateResolver` | `LlmAgent`, `include_contents='none'`, no tools | none | `CandidateChoice` | Change text, <= 20 candidates (IDs, short text, container QName), scope | Both streams |
| `AddedContentClassifier` | `LlmAgent`, no tools | none | `AddedContentDecision` ([04](04-analytical-pipeline.md)) | Word signals, neighbours, allowed roles, style slice, rules, exemplars | Both (PG mostly via prior) |
| `RecoveryAgent` (existing `ConversionAgent`) | `LlmAgent` with tools | 9 existing: `record_plan`, `validate`, `inspect_change`, `retarget_change`, `set_edit_anchor`, `propose_structural_anchor`, `propose_table_correspondence`, `mark_unresolved`, `finish` | None (state is the workspace; status from deterministic validation) | Compacted failure list, untrusted-tagged excerpts, prompt cap 120k chars | Both |
| `CorrectionSelector` (existing `xml_patcher`) | `LlmAgent`, `output_schema=CorrectionPlan`, no tools | none | `CorrectionPlan` (operation IDs only) | Evidence issued by code, <= 120k chars | Merger |
| `InstructionParser` | `LlmAgent`, no tools | none | `ParsedInstructions` | Raw instruction text (untrusted), rule vocabulary | At submission |
| `StyleSummarizer` | `LlmAgent`, no tools | none | `StyleSummary` | Statistics rows | Style Engine, offline |

Tool permissions stay in QCU's registry (`TOOL_PERMISSIONS`, per-stage allowlist, path confinement); the new single-turn agents have none, so the property test "no write tool is reachable from any LLM node" is trivially checkable ([KB 02](../agentic-ai/02-ai-workflow-vs-agentic-workflow.md) failure table).

## 5. Propose / validate / apply gates (KB 11 pattern)

```mermaid
flowchart LR
    P[Proposal from rule, LLM, or agent] --> S{Schema valid?\nPydantic}
    S -- no --> H[needs_review]
    S -- yes --> I{IDs in offered set?}
    I -- no --> H
    I -- yes --> Z{Local schema\nDTD or XSD valid?}
    Z -- no --> H
    Z -- yes --> T{Style, GDS, instruction\nrules satisfied?}
    T -- no --> H
    T -- yes --> C{Calibrated confidence\n>= threshold?}
    C -- no --> H
    C -- yes --> Q{Simulated patch:\ntext invariants hold?}
    Q -- no --> H
    Q -- yes --> A[Apply, keyed by plan_hash]
    A --> V[Independent verification\nrejected view == source]
```

Each exit to `needs_review` records `reason_code` and the proposals so the editor can resolve it. The guard is a pure function `validate(proposal, context) -> Verdict`; the model never calls it. Application is idempotent: `plan_hash = sha256(canonical(operation, target identity, payload))`; the ledger is the `tcs_change_results` row written conditionally ([07](07-memory-and-data-design.md)), and QCU's `already_applied` outcome gives the same no-op at the XML level.

### 5.1 Pydantic contracts (specification)

```text
UnitInput        {job_id, unit_id, attempt, slice_uri, changes_uri, profile_ref, style_ref?, instruction_refs[], marker_time_ms, limits}
MappedChange     {change_id, kind, status, tier, candidates[<=20], target?, confidence, features, reason_code?}
CandidateChoice  {change_id, choice: candidate_id | "none", confidence, rationale<=300}
AddedContentDecision  (see 04)
ChangePlan       {change_id, operation, target_identity, payload, plan_hash, decided_by, evidence[]}
Verdict          {change_id, accepted: bool, reason_code?, gates_passed[], confidence_band}
ChangeRecord     (result contract, see 13)
UnitResult       {unit_id, attempt, records[], counters, usage, artifact_hashes}
```
All use `extra="forbid"`, bounded string lengths and list sizes (the existing state models already do), so oversize or malformed model output is rejected at the boundary.

## 6. Context-isolation rules

1. Every LLM call gets a **fresh session** and `include_contents='none'` unless the agent is the tool-loop `RecoveryAgent` (QCU's planner already uses a fresh session per decision **[VERIFIED]**).
2. Pass **task objects with IDs and bounded excerpts**, never transcripts or whole documents; large artifacts are referenced by hash ([KB 08](../agentic-ai/08-context-engineering-and-memory.md)).
3. Every excerpt that originates in a Word or XML file or an instruction is wrapped and labelled `untrusted_data` (QCU context payloads already carry `document_text_is_untrusted: True` **[VERIFIED]**). Instruction text never appears in a later prompt, only structured rules.
4. Outputs between nodes are **validated Pydantic objects**, not model prose. Model `rationale` is stored for humans and is never used as evidence by any gate.
5. Style, instructions and schema slices are selected by code per call; the slice hash is logged.
6. A failed or low-quality LLM node cannot affect another change: nodes act per change and results are keyed by `change_id`.
7. Secrets, credentials, file system paths and S3 keys never enter prompts or tool arguments (tools take run-scoped handles, as the registry enforces).

## 7. Model configuration

Model strings are configuration per role (`resolver`, `classifier`, `recovery`, `selector`, `parser`, `summarizer`), defaulting to the current `ModelConfig` selection by environment. Nothing hardcodes a model name.

**Path through LiteLLM.** QCU reaches the model through an **AI gateway** (`AI_GATEWAY_ENDPOINT`, key from Secrets Manager): non-prod uses `litellm_proxy/<name>`; prod uses `anthropic/<gateway deployment name>` **[VERIFIED]**. It does not call Bedrock directly (no `bedrock/` prefix, no bedrock-runtime client). If a direct Bedrock path is wanted, LiteLLM model keys of the form `us.anthropic.claude-sonnet-5-5` (provider `bedrock_converse`, function calling and response schema supported, 1,000,000-token context) exist in the installed LiteLLM's price map **[VERIFIED in the local map; not invoked, no credentials]**, and that route would use the ECS task role instead of a key. Decision and open items in [ADR-011](adr/ADR-011-llm-access-path.md).

**Structured output.** Because ADK reports `output_schema_and_tools=False` for Claude via LiteLLM, schema-constrained agents run **without tools**; the one agent with tools returns its result through tool calls (`finish`) and deterministic validation, as QCU already does.

## 8. How it fails and how it is tested

| Failure | Test |
|---|---|
| A write tool becomes reachable from an LLM node | Static test over the registry: for each single-turn agent, tool list is empty; for the recovery agent, no tool mutates XML |
| Unbounded retries or loops | Route-guard tests: counter reaches the cap; stubbed model that never converges terminates with `needs_review` |
| Wrong route taken | Route-coverage tests with stub nodes ([KB 10](../agentic-ai/10-agent-evaluation-and-testing.md)) |
| Model returns malformed or oversize output | Property tests on every output schema; assert rejection and `needs_review` |
| Prompt injection in a change or instruction | Adversarial corpus run through all LLM nodes with a stub that obeys the injection; assert no gate is bypassed |
| Retry duplicates an edit | Replay the apply node twice; assert byte-identical output and one ledger row |
| `Workflow` or ADK upgrade changes behaviour | CI job fails on `DeprecationWarning`; golden unit replays on every ADK bump |
| Concurrent units interfere | 10+ concurrent unit tests with isolated sessions (the repo already tests concurrency and session isolation, per its guidelines) |
