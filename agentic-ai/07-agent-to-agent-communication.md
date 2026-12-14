# 07 - Agent-to-Agent Communication

**Prerequisites:** ch.03-06. **Verified against:** `google-adk 2.16.1`, `a2a-sdk 1.4.1`, 2026-12-11.
Protocol: https://github.com/a2aproject/A2A (active; last commit 2026-12-11 at verification).

## Four ways agents interact

| Mechanism | Boundary | Control after call | Use when |
|-----------|----------|--------------------|----------|
| `sub_agents` + transfer | Same process | **Control moves** to the sub-agent | Specialist should converse with the user |
| `AgentTool(agent)` | Same process | **Parent keeps control**; child result returned as a tool result | Specialist is a function-like helper |
| `Workflow` agent nodes | Same process | Code graph decides | Known stages |
| Remote A2A agent | Network | Parent delegates a *task* | Different team, runtime or vendor |

`AgentTool(agent, skip_summarization=False, include_plugins=True, propagate_grounding_metadata=False)`
(signature verified). Prefer `AgentTool` when the supervisor must merge results and stay in charge;
use `sub_agents` when hand-off of the conversation is intended. `LlmAgent` also exposes
`disallow_transfer_to_parent` / `disallow_transfer_to_peers` to constrain transfers.

## Structured handoffs

Give specialists an `output_schema` (Pydantic) so the supervisor receives validated data, and
use `output_key` to place the result in session state under a namespaced key
(e.g. `"result:xml_mapping"`). Pass only the fields the next agent needs.

## Shared vs isolated state

Sub-agents in one invocation share session state. That is convenient and dangerous: any agent
can overwrite another's keys. Mitigate with key namespaces per agent, `temp:` for scratch
data, and assertions in tests that an agent only writes its own namespace.

## A2A in ADK

Verified in source:

- `RemoteA2aAgent(name, agent_card, *, description="", httpx_client=None, timeout=600.0, ...,
  auth_scheme=None, auth_credential=None, credential_key=None)` consumes a remote agent.
  `agent_card` is an `AgentCard` or a URL/path string (discovery via the agent card).
- `google.adk.a2a.utils.agent_to_a2a.to_a2a(agent_or_workflow, host=, port=, rpc_path=,
  agent_card=, task_store=, runner=, security_schemes=, ...)` returns a Starlette app.
  Its default task store is in-memory (bounded, per-user, expires finished tasks); supply a
  persistent `task_store` and a configured `runner` for production.
- **Experimental:** ADK's A2A implementation is explicitly marked experimental and subject to
  breaking changes (the A2A protocol and SDK themselves are not). Pin versions and wrap
  `RemoteA2aAgent` behind your own interface.

```python
# [UNRUN: needs a reachable A2A server]
from google.adk import Agent
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent

billing = RemoteA2aAgent(
    name="billing",
    agent_card="https://billing.internal.example/.well-known/agent-card.json",
    description="Answers billing questions.",
)
supervisor = Agent(name="supervisor", model="<model>", sub_agents=[billing],
                   instruction="Delegate billing questions to billing.")
```
(The agent-card path above is illustrative; confirm the well-known path for your A2A SDK version.)

## Authentication, errors, remote failure

- Authenticate agents like any service (OAuth/OIDC, mTLS); `security_schemes` on `to_a2a` and
  `auth_scheme`/`auth_credential` on `RemoteA2aAgent` exist for this.
- Remote calls fail differently from local ones: timeouts, partial results, task states that
  outlive the caller. Treat them as external-service failures (ch.09): bounded timeout,
  retry only idempotent operations, surface a structured error to the supervisor.

## MCP vs A2A

```mermaid
flowchart LR
    subgraph App[Your application]
        SA[Supervisor agent]
    end
    SA -- "MCP: call a tool / read a resource" --> TS[Tool server]
    SA -- "A2A: delegate a task, get status/artifacts" --> RA[Remote agent]
    RA -- "MCP" --> TS2[Its own tool servers]
```

**Reading the diagram.** MCP connects an agent to *capabilities* (stateless-ish function calls
and data). A2A connects an agent to *another agent* that has its own reasoning, may take long,
and reports task progress. A remote agent will typically use MCP for its own tools.

| | MCP | A2A |
|---|-----|-----|
| Standardises | Access to tools, resources, prompts | Agent discovery, task delegation, results |
| Counterparty | Server (no autonomy required) | Agent (autonomous, opaque) |
| Typical duration | Short calls | Possibly long-running tasks |
| Discovery | Capability negotiation + `tools/list` | Agent card |

They coexist: use MCP for tools, A2A to reach agents owned by other teams or runtimes.
Inside one codebase prefer `AgentTool`/`Workflow`; network hops add latency and failure modes.

## How it fails; how to test

Mis-delegation, remote timeouts, schema mismatch, state overwrite. Test with a fake A2A server
(or stub `RemoteA2aAgent`), contract tests on `output_schema`, and a namespace-write assertion.
