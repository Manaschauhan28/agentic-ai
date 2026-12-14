# Agentic AI Engineering Knowledge Base

An engineering reference for designing, building, testing and operating agentic AI systems
with Google ADK, the Model Context Protocol (MCP) and A2A, using Python.

> **Verification baseline (2026-12-11).** Framework facts in this knowledge base were checked
> against *installed package source* in a clean virtualenv, not only against blog posts:
> `google-adk 2.16.1`, `mcp 2.3.0`, `a2a-sdk 1.4.1`, `google-genai 3.9.0`, `pydantic 2.14.4`.
> Examples marked **[RUN]** were executed in that environment. Examples marked **[UNRUN]**
> need credentials, a live model or external infrastructure and were checked against
> signatures only. See [Verification status](#verification-status).

## Table of contents

| # | Chapter | Focus |
|---|---------|-------|
| 00 | [Overview](00-overview.md) | How to use this KB, learning path, dependency map |
| 01 | [Agentic AI fundamentals](01-agentic-ai-fundamentals.md) | Agent loop, tools, context, memory, guardrails |
| 02 | [Workflow vs agentic workflow](02-ai-workflow-vs-agentic-workflow.md) | When code should decide and when an LLM should |
| 03 | [Single vs multi-agent](03-single-agent-vs-multi-agent.md) | Patterns, decision matrix, critique of "more agents" |
| 04 | [Google ADK](04-google-adk.md) | Agent, Runner, sessions, state, Workflow, callbacks |
| 05 | [Model Context Protocol](05-model-context-protocol.md) | Primitives, transports, SDK 2.x, security |
| 06 | [ADK + MCP integration](06-adk-and-mcp-integration.md) | McpToolset, per-specialist toolsets, lifecycle |
| 07 | [Agent-to-agent communication](07-agent-to-agent-communication.md) | AgentTool, sub-agents, A2A, MCP vs A2A |
| 08 | [Context engineering and memory](08-context-engineering-and-memory.md) | Context assembly, isolation, memory design |
| 09 | [Production engineering](09-production-agentic-ai.md) | FastAPI, observability, failures, deployment |
| 10 | [Evaluation and testing](10-agent-evaluation-and-testing.md) | pytest, trajectories, ADK eval |
| 11 | [Advanced patterns](11-advanced-agentic-patterns.md) | Planner/executor, critic, checkpointing, HITL |
| 12 | [Projects and exercises](12-projects-and-practical-exercises.md) | Nine progressive builds |
| 13 | [Resources and repositories](13-resources-and-github-repositories.md) | Curated, verified links |

## Learning progression

```
00 -> 01 -> 02 -> 03          (concepts and judgment)
            \-> 04 -> 05 -> 06 -> 07   (frameworks)
                  \-> 08 -> 09 -> 10 -> 11   (engineering depth)
                                   \-> 12 (practice) , 13 (resources, any time)
```

## Running example

Every chapter reuses one system: a service that receives **Word documents containing tracked
changes** and updates the corresponding **XML documents**. The governing rule is:

> **The LLM proposes; deterministic code disposes.**

## Glossary

| Term | Meaning in this KB |
|------|--------------------|
| Agent | A loop in which an LLM chooses actions (tool calls) until a stop condition is met |
| Workflow | Control flow decided by code (a graph or pipeline), possibly with LLM nodes |
| Tool | A function the model may request; executed by the host application, not the model |
| Toolset | A dynamic collection of tools (e.g. everything an MCP server exposes) |
| Session | One conversation's event history plus state, owned by a SessionService |
| State | Key/value data with scopes (session, `user:`, `app:`, `temp:`) |
| Event | An immutable record of something that happened in an invocation |
| MCP | Protocol for exposing tools, resources and prompts to AI hosts |
| A2A | Protocol for agents to discover and delegate tasks to other agents |
| Trajectory | The ordered sequence of tool calls an agent made for a task |
| HITL | Human-in-the-loop: execution pauses for human approval or input |

## Implementation checklist

- [ ] Every LLM output that touches critical data is schema-validated before use
- [ ] Each specialist agent has only the tools its job needs
- [ ] State keys are namespaced; `temp:` used for non-persisted scratch data
- [ ] Every tool has a timeout, and retries only where idempotent
- [ ] Destructive operations require confirmation or a human gate
- [ ] Traces include model calls, tool calls and delegation decisions
- [ ] An eval set exists and runs in CI before prompts or models change
- [ ] MCP servers are pinned, least-privilege and treated as untrusted input sources

## Verification status

| Item | Status |
|------|--------|
| ADK `Workflow` graph with routed edges | **[RUN]** ch.04 |
| ADK `McpToolset` listing/filtering over stdio | **[RUN]** ch.06 |
| MCP 2.x `MCPServer` + `Client` (tool, resource, prompt) | **[RUN]** ch.05 |
| Anything requiring a live Gemini/LLM call | **[UNRUN]** |
| Remote A2A servers, Cloud Run, Secrets Manager | **[UNRUN]** |
| Blog/paper publication dates in ch.13 | **Not verified** (see ch.13) |
