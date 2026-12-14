# 00 - Overview

**Last verified:** 2026-12-11

## What this knowledge base covers

It teaches engineering judgment for agentic systems first and framework syntax second:
when to use an agent at all, how to split work across agents, how Google ADK executes them,
how MCP and A2A connect them to tools and to each other, and how to ship them safely.

## Prerequisites

- Python 3.11+ (examples were run on 3.12), `async`/`await`, type hints, Pydantic.
- Basic HTTP/JSON and `pytest`.
- No prior agent-framework experience assumed.

## How to use it during development

| You are... | Read |
|------------|------|
| Deciding architecture | 02, 03 |
| Writing ADK code | 04, 06 (check the deprecation notes first) |
| Adding a tool server | 05, 06 |
| Debugging bad behaviour | 08 (context), 09 (failure taxonomy), 10 |
| Preparing a release | 09, 10 |

## Roadmap

1. **Foundations** (01-03): vocabulary, loop, workflow-vs-agent, single-vs-multi.
2. **Frameworks** (04-07): ADK, MCP, integration, A2A.
3. **Depth** (08-11): context, production, evaluation, patterns.
4. **Practice** (12): nine builds from a one-tool agent to a deployed multi-agent API.

## Concept dependency diagram

```mermaid
flowchart TD
    LLM[LLM] --> Tools[Tool calling]
    Tools --> Agent[Agent loop]
    Agent --> Ctx[Context engineering]
    Agent --> WF[Workflows vs agents]
    WF --> Multi[Single vs multi-agent]
    Ctx --> Mem[Memory]
    Tools --> MCP[MCP]
    Agent --> ADK[Google ADK]
    MCP --> Int[ADK + MCP]
    ADK --> Int
    Multi --> A2A[A2A]
    Int --> Prod[Production]
    Mem --> Prod
    Prod --> Eval[Evaluation]
    Multi --> Pat[Advanced patterns]
```

**Reading the diagram.** An arrow means "you need this first". Tool calling is the root of
both the agent loop and MCP. Production engineering needs the integrated ADK+MCP stack *and*
a memory/context strategy, which is why those chapters precede 09.

## A warning about versions

ADK moved to a 2.x line and MCP's Python SDK to 2.x. Many tutorials still show
`SequentialAgent`, `ParallelAgent`, `LoopAgent` and `from mcp.server.fastmcp import FastMCP`.
In the verified versions the first three are **deprecated** and the last import **raises**.
Chapters 04 and 05 give the replacements.
