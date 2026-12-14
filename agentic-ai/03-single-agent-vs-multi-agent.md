# 03 - Single Agent vs Multi-Agent Architecture

**Prerequisites:** ch.01-02. **Last verified:** 2026-12-11

**Learning objectives:** place a system on the architecture ladder; evaluate the claim that
specialist agents are "more manageable"; use the decision matrix.

## The ladder

1. Single LLM call -> 2. LLM + tools -> 3. One agent, many tools -> 4. One agent with
dynamically loaded skills/toolsets -> 5. Multi-agent -> 6. Supervisor-worker ->
7. Hierarchical -> 8. Decentralised collaboration -> 9. Hybrid workflow + agents.

Climb only when the current rung demonstrably fails. Each rung adds coordination cost.

## Patterns

| Pattern | Idea | Best when | Main risk |
|---------|------|-----------|-----------|
| Single agent | One loop, all tools | Few tools, one domain | Tool/context overload |
| Coordinator/Dispatcher | Routes request to one specialist | Distinct domains | Mis-routing |
| Supervisor/Worker | Supervisor delegates, aggregates | Multi-step, mixed skills | Supervisor bottleneck, token cost |
| Hierarchical | Supervisors of supervisors | Very large tool surfaces | Latency, debugging depth |
| Sequential pipeline | Fixed order of agents | Known stages | Rigid |
| Parallel | Independent branches then merge | Independent subtasks | Merge conflicts, cost |
| Router | Classifier picks a path | Cheap triage | Router errors cascade |
| Generator/Critic | Draft then review | Checkable quality | Shared blind spots |
| Planner/Executor | Plan first, then run steps | Long tasks | Stale plans |
| Human-in-the-loop | Pause for approval | Irreversible actions | Latency |
| Dynamic delegation | Model chooses delegate at runtime | Unknown mix of skills | Unpredictability |
| Hybrid orchestration | Code graph with agent nodes | Production systems | Design effort |

## Critical analysis of the proposition

> "For complex, high-volatility tasks, multiple specialised agents with different toolsets
> coordinated by a supervisor are generally more manageable than one agent containing every
> skill and tool."

**Verdict: conditionally true, but overstated.** It holds when the problem is *tool/instruction
overload or differing security boundaries*, not merely "complex" or "volatile".

### Defining volatility

| Kind | Meaning | Does multi-agent help? |
|------|---------|------------------------|
| Changing requirements | Spec changes often | Somewhat: change one specialist's prompt |
| Unpredictable execution paths | Next step depends on findings | Not by itself; dynamic delegation adds unpredictability |
| Changing external environments | APIs/data shift | Isolation limits blast radius of an adapter change |
| Changing tool availability | Tools appear/disappear | Per-agent toolsets contain it; a toolset abstraction can too |

### Dimension-by-dimension

| Dimension | Multi-agent advantage | Multi-agent cost |
|-----------|-----------------------|------------------|
| Tool overload | Each agent sees few tools, so better tool selection | None if tools are truly disjoint |
| Context pollution | Isolated contexts | Information lost at handoffs |
| Instruction complexity | Short focused prompts | More prompts to maintain |
| Specialisation | Tuned prompts/models per role | Over-fragmentation |
| Independent testing | Test each specialist alone | Must also test integration |
| Failure isolation | A failing specialist is contained | Supervisor must handle partial failure |
| Parallelism | Real concurrency | Cost multiplies |
| Coordination overhead | n/a | Extra model calls to route and summarise |
| Token consumption | Smaller per-agent contexts | Often *higher total* tokens |
| Latency | Parallel branches | Serial delegation adds hops |
| Debugging | Clear ownership | Traces span agents |
| Shared state | Explicit interfaces | Consistency problems |
| Security boundaries | Least privilege per agent | More surfaces to secure |
| Reliability | Narrow tasks are easier | More failure points |
| Scaling | Teams own agents independently | Operational complexity |

### Alternatives to try first

Better tool descriptions; fewer tools; dynamic toolset filtering; skills loaded on demand;
splitting a *workflow* into code stages. These capture many multi-agent benefits cheaply.

## Decision matrix

| Situation | Choose |
|-----------|--------|
| <= ~10 tools, one domain, one trust level | Single agent |
| Known sequence of stages | Workflow with agent nodes |
| Tools need different credentials/permissions | Multiple agents (security boundary) |
| Tool count so high selection accuracy degrades (measure it) | Specialists or dynamic toolsets |
| Independent subtasks that can run concurrently | Parallel workers |
| Output quality checkable by another pass | Generator/critic |
| Irreversible actions | Add HITL regardless of topology |

## Supervisor-worker architecture

```mermaid
flowchart TD
    API[API layer] --> SUP[Supervisor]
    SUP -->|task + minimal context| R[Research agent]
    SUP -->|task + minimal context| D[Developer agent]
    SUP -->|task + minimal context| DB[Database agent]
    R --> RT[(Research tools)]
    D --> DT[(Repo tools)]
    DB --> DBT[(DB tools)]
    R -->|structured result| SUP
    D -->|structured result| SUP
    DB -->|structured result| SUP
    SUP --> V[Validation agent]
    V --> OUT[Response]
```

**Execution flow.** The supervisor sees only worker *descriptions*, picks a worker, and passes
a scoped task. Workers use their own toolsets and return structured results; the supervisor
merges them and routes to validation. Workers never see each other's tools or full history.

## How it fails and how to test

| Failure | Test |
|---------|------|
| Wrong worker chosen | Table-driven delegation tests with stubbed workers (ch.10) |
| Worker result unparseable | Contract tests on output schemas |
| Infinite delegation | Max-hop limits asserted in tests |
