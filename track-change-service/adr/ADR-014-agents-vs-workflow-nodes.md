# ADR-014: One tool-loop agent; everything else code or single-turn LLM nodes

**Status:** Proposed · **Related:** [06](../06-agent-and-workflow-design.md), [KB 02](../../agentic-ai/02-ai-workflow-vs-agentic-workflow.md), [KB 03](../../agentic-ai/03-single-agent-vs-multi-agent.md)

## Problem
Should the system use a supervisor with specialist agents (mapping, classification, style, validation), a single agent with many tools, or a workflow with a few bounded model nodes?

## Decision
- **Code** for every deterministic step (about nine stages).
- **Single-turn `LlmAgent` nodes with `output_schema` and no tools** for the bounded semantic decisions: candidate choice, added-content classification, instruction parsing, style summarisation, correction selection.
- **One tool-loop agent**, the existing `ConversionAgent` (9 tools, 40 calls, 3 attempts per change), for mapping recovery, where the next step depends on what each failure reveals.
- **No supervisor and no multi-agent delegation.**

## Evidence and reasoning
- KB 03: multi-agent helps with tool overload, differing security boundaries, independent parallel tasks. Here: one tool-using agent with 9 tools at one trust level; all single-turn nodes have no tools; parallelism is at the unit level, in the graph and the queue.
- KB 02: "least autonomy that solves the problem"; a graph edge routes for free what a supervisor would pay model calls to route, and graphs are auditable.
- Verified constraint: ADK reports `output_schema_and_tools=False` for Claude through LiteLLM, so schema-constrained agents cannot also carry tools; separating them is not a style choice, it is required.
- Total cost: a supervisor adds model calls per change; at 10,000-page scale this is real money.

## Alternatives rejected
- **Supervisor + specialists (mapper, classifier, validator).** Adds hops, summarisation loss and coordination risk without a security or overload reason.
- **One big agent with all tools** (the goal-driven v1 route does this today). Path is emergent; already demoted: the deterministic route is primary **[VERIFIED]**.
- **Generator/critic pairs on every change.** Doubles cost; a deterministic verifier already decides.

## Trade-offs
Less flexibility for open-ended situations; those fall to `needs_review`. Single-turn nodes need clear schemas and good prompts rather than tool use.

## When it fails
If recovery agent tool selection accuracy degrades as capabilities are added (measure it; split a specialist only then); if instructions grow beyond a node's prompt budget (slice them); if new workflows genuinely need unbounded exploration (justify a new agent with its own budget and gates).

## How it is tested
Static test: single-turn agents expose zero tools; the recovery agent's tools never mutate XML; table-driven node tests with stubbed models; bounded-loop tests; measured recovery success rate per tool in the evaluation set.
