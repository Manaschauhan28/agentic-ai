# 04 - Google Agent Development Kit (ADK)

**Prerequisites:** ch.01-03. **Verified against:** `google-adk 2.16.1` source, 2026-12-11.
Official docs: https://adk.dev/ · Source: https://github.com/google/adk-python

> **Version note.** This chapter documents the 2.x API. Older tutorials target 1.x; where
> behaviour differs it is called out. Always re-check signatures after upgrading.

## Core concepts

| Concept | Role |
|---------|------|
| `Agent` (alias of `LlmAgent`) | LLM-driven agent: `name`, `description`, `instruction`, `tools`, `sub_agents`, callbacks, `output_schema`, `output_key` |
| `BaseAgent` | Base for custom agents |
| `Workflow` | **Graph-based orchestration** of nodes (functions, agents, tools) with routed edges |
| `Runner` | Executes an agent/node for a user message; owns services |
| `Session` / `SessionService` | Event history and state for one conversation; pluggable storage |
| State | Dict with prefixes `app:`, `user:`, `temp:` (verified in `sessions/state.py`) |
| `Event` | Record of output, content, state delta, author, branch... |
| Callbacks | Hooks around agent, model and tool calls |
| Tools / Toolsets | `FunctionTool`, `AgentTool`, `McpToolset`, `LongRunningFunctionTool`, `SkillToolset`... |
| Plugins | Cross-cutting behaviour applied via the Runner |
| Artifacts / Memory | Binary/versioned files; long-term recall services |

## Execution lifecycle

```mermaid
sequenceDiagram
    participant U as User
    participant R as Runner
    participant S as SessionService
    participant A as Agent
    participant L as LLM
    participant T as Tool
    U->>R: run_async(user_id, session_id, new_message)
    R->>S: load session (history + state)
    R->>A: invoke with InvocationContext
    A->>L: request (instructions, history, tools)
    L-->>A: function call
    A->>T: execute
    T-->>A: result
    A-->>R: Event (state delta, content)
    R->>S: append event, apply state delta
    A->>L: next request with tool result
    L-->>A: final text
    A-->>R: final Event
    R-->>U: stream of Events
```

**Responsibilities.** The Runner is the orchestrator of one invocation and the only component
that persists events through the SessionService. The agent builds LLM requests and runs
tools. Tools do work and may write state through their context. Events are the unit of
streaming *and* persistence.

## Deprecations and the migration to `Workflow`

Verified from `@deprecated` decorators in the installed source:

| API | Status in 2.16.1 | Message (paraphrased) |
|-----|------------------|-----------------------|
| `SequentialAgent` | **Deprecated** | Use `Workflow`; will be removed |
| `ParallelAgent` | **Deprecated** | Use `Workflow`; will be removed |
| `LoopAgent` | **Deprecated** | Use `Workflow`; will be removed |

All three notices add a caveat: **a `Workflow` cannot yet be used as an `LlmAgent` sub-agent.**
Migration implication: if an existing LLM supervisor holds a `SequentialAgent` in
`sub_agents`, you cannot simply swap in a `Workflow`. Options: keep the deprecated agent
temporarily (accepting removal risk), invert the design so the `Workflow` is the outer
orchestrator calling agent nodes, or expose the workflow to an agent through a tool wrapper.
The package also ships an `adk migrate` CLI group; inspect `adk migrate --help` for what it
automates in your version.

## Workflow: the current orchestration primitive [RUN]

Edges are tuples forming chains. `"START"` is the entry. A dict inside a chain is a routing
map from route value to destination. Return an `Event(output=..., route=...)` to select a
route. Functions are wrapped as nodes automatically. This example ran without any LLM:

```python
import asyncio
from google.adk import Workflow, Runner, Event
from google.adk.sessions import InMemorySessionService
from google.genai import types

def extract(node_input: types.Content) -> dict:
    return {"text": node_input.parts[0].text.upper()}

def classify(node_input: dict) -> Event:
    route = "long" if len(node_input["text"]) > 5 else "short"
    return Event(output=node_input["text"], route=route)

def handle_long(node_input: str) -> str:
    return f"LONG path got {node_input}"

def handle_short(node_input: str) -> str:
    return f"SHORT path got {node_input}"

wf = Workflow(
    name="demo",
    edges=[
        ("START", extract, classify),
        (classify, {"long": handle_long, "short": handle_short}),
    ],
)

async def main() -> None:
    runner = Runner(app_name="demo_app", node=wf,
                    session_service=InMemorySessionService(), auto_create_session=True)
    async for ev in runner.run_async(
        user_id="u1", session_id="s1",
        new_message=types.Content(role="user", parts=[types.Part(text="hello world")]),
    ):
        print(ev.author, ev.output)

asyncio.run(main())
```

Observed output for `"hello world"`: `{'text': 'HELLO WORLD'}`, `HELLO WORLD`, `LONG path got HELLO WORLD`.

Other verified `Workflow` facts (from source): `max_concurrency` bounds parallel nodes;
tuple targets in a routing map fan out; `JoinNode` waits for predecessors; `RetryConfig`
(`max_attempts`, `initial_delay`, `max_delay`, `backoff_factor`, `jitter`, `exceptions`)
attaches per node or inherited from the workflow; nodes in a `Workflow` may wait for human
input and resume from session events (`rerun_on_resume`).

*The mapping below is derived from reading the `Workflow`/`JoinNode` source and docstrings; only the routed chain above was executed. Run your own migration tests.*

| Old construct | Workflow equivalent |
|---------------|---------------------|
| `SequentialAgent` | Chain: `("START", a, b, c)` |
| `ParallelAgent` | Fan-out tuple + `JoinNode` |
| `LoopAgent` | A route that edges back to an earlier node, with a counter in state to bound it |
| Conditional | Routing map keyed by `Event.route` |

## LlmAgent (verified fields)

`name, description, instruction, global_instruction, static_instruction, model, tools,
sub_agents, output_schema, input_schema, output_key, include_contents, planner,
code_executor, generate_content_config, mode, parallel_worker, max_parallel_workers,
disallow_transfer_to_parent, disallow_transfer_to_peers` plus callback fields
`before/after_agent_callback`, `before/after_model_callback`, `on_model_error_callback`,
`before/after_tool_callback`, `on_tool_error_callback`.

`mode` (`chat`, `task`, `single_turn`) controls delegation behaviour; default is `chat` as a
sub-agent and `single_turn` as a workflow node.

```python
import os
from google.adk import Agent

def lookup_section(section_id: str) -> dict:
    """Return the XML section metadata for a section id like 'sec-12'."""
    return {"id": section_id, "title": "Example"}

root_agent = Agent(
    name="inspector",
    model=os.environ["ADK_MODEL"],   # set explicitly; do not hardcode a model name here
    description="Inspects document sections.",
    instruction="Use lookup_section to answer questions about sections.",
    tools=[lookup_section],
)
```
*[UNRUN: needs a configured model and credentials.]*

## Running and sessions

`Runner.__init__` keyword args (verified): `app`, `app_name`, `agent`, `node`, `plugins`,
`artifact_service`, `session_service` (required), `memory_service`, `credential_service`,
`plugin_close_timeout`, `auto_create_session`. Pass an `Agent` via `agent=` or a `Workflow`
via `node=`. `run_async(user_id, session_id, new_message)` yields `Event`s.

## State scopes

| Prefix | Scope | Persisted |
|--------|-------|-----------|
| none | This session | With the session |
| `user:` | All sessions of a user | Yes (service-dependent) |
| `app:` | All users of the app | Yes (service-dependent) |
| `temp:` | Current invocation only | No |

Write state from tools via their context so changes ride on the emitted `Event`
(state delta) and are persisted by the SessionService, rather than mutating dicts directly.

## Callbacks (signatures verified)

| Hook | Signature | Return to short-circuit |
|------|-----------|-------------------------|
| before_model | `(CallbackContext, LlmRequest)` | `LlmResponse` skips the model call |
| after_model | `(CallbackContext, LlmResponse)` | replacement `LlmResponse` |
| on_model_error | `(CallbackContext, LlmRequest, Exception)` | fallback `LlmResponse` |
| before_tool | `(BaseTool, dict args, ToolContext)` | `dict` skips the tool, used as result |
| after_tool | `(BaseTool, dict args, ToolContext, dict result)` | replacement `dict` |
| on_tool_error | `(BaseTool, dict args, ToolContext, Exception)` | `dict` fallback result |

Each accepts a single callable or a list. Guardrail example:

```python
from typing import Any
from google.adk.tools import BaseTool, ToolContext

BLOCKED = {"apply_patch"}

def deny_unapproved_writes(tool: BaseTool, args: dict[str, Any], ctx: ToolContext) -> dict | None:
    if tool.name in BLOCKED and not ctx.state.get("plan_approved", False):
        return {"error": "apply_patch requires an approved plan"}   # tool never runs
    return None
```

## Tools

- `FunctionTool(func, require_confirmation=bool | callable)`: plain functions are auto-wrapped.
- `LongRunningFunctionTool`: for operations that complete later.
- `AgentTool(agent, skip_summarization=False, include_plugins=True)`: call another agent as a tool.
- `McpToolset`: see ch.06. `SkillToolset` lives in `google.adk.tools.skill_toolset`; skills
  are loaded from directories/GCS via `google.adk.skills` (`load_skill_from_dir`, `SkillRegistry`).
- Tool failures: use `on_tool_error_callback`; return a structured error dict so the model can adapt.

## Memory, artifacts, evaluation, CLI

- Memory services present: in-memory, SQLite, Vertex AI Memory Bank, Vertex AI RAG.
- Evaluation package includes trajectory, response-match, rubric, hallucination and safety
  evaluators (ch.10).
- `adk` CLI commands (verified from `--help`): `create, run, web, api_server, eval, eval_set,
  test, deploy, migrate, optimize, conformance, generate_agent_card, telemetry`.

## Production notes

Use a persistent SessionService, pass secrets via environment/secret manager, set explicit
timeouts, add the guardrail callbacks above, and deploy via container (Cloud Run) with
`adk api_server` or your own FastAPI around `Runner`. Details in ch.09.

## How it fails; how to test

| Failure | Mitigation/test |
|---------|-----------------|
| Deprecated agent removed on upgrade | Pin versions; CI job that fails on `DeprecationWarning` |
| State key collisions across agents | Namespaced keys; test assertions on state deltas |
| Unbounded loops | Counter in state and route guard; test the bound |
