# 12 - Practical Projects and Engineering Exercises

**Prerequisites:** chapters referenced per level. **Last verified:** 2026-12-11

Every level reuses the document-to-XML theme. Levels 1-2 and 5-9 need a configured model; the deterministic parts of every level (tools, guards, graph routing, API) can be built and tested without one, as chapters 04, 09, 10 and 11 demonstrate. Code skeletons for levels 7 and 9 are the **[RUN]** examples in `examples/verified/`.

## Level 1: Basic tool-calling agent

- **Problem statement:** Answer questions about a section id using one tool.
- **Learning objectives:** Define tool schemas; observe the call/observe loop.
- **Architecture:** Agent -> `lookup_section` tool.
- **Folder structure:** `l1/agent.py`, `tests/`
- **Dependencies:** `google-adk`
- **Expected output:** Agent calls the tool, then answers with returned data.
- **Testing requirements:** Unit-test the tool; stub the model response with `before_model_callback`.
- **Extension ideas:** Add input validation and an error result.
- **Implementation steps:** (1) write deterministic tools and their tests first; (2) wire the agent/graph; (3) add callbacks/guards; (4) add eval cases; (5) run and record traces.

## Level 2: Agent with multiple custom tools

- **Problem statement:** Extend with `count_changes`, `list_sections`, `validate_xml_id`.
- **Learning objectives:** Tool descriptions drive selection; measure selection accuracy.
- **Architecture:** One agent, 3-5 tools.
- **Folder structure:** `l2/tools.py`, `agent.py`, `eval_set.json`
- **Dependencies:** `google-adk`, `pydantic`
- **Expected output:** Correct tool per prompt in the eval set.
- **Testing requirements:** Tool-selection eval over 20 prompts.
- **Extension ideas:** Add a `before_tool_callback` guardrail.
- **Implementation steps:** (1) write deterministic tools and their tests first; (2) wire the agent/graph; (3) add callbacks/guards; (4) add eval cases; (5) run and record traces.

## Level 3: Agent connected to an MCP server

- **Problem statement:** Serve `validate_xml_id` via `MCPServer` and consume it with `McpToolset`.
- **Learning objectives:** MCP server authoring; toolset lifecycle.
- **Architecture:** Agent -> `McpToolset` -> stdio server.
- **Folder structure:** `l3/server.py`, `agent.py`
- **Dependencies:** `google-adk`, `mcp`
- **Expected output:** Agent uses the MCP tool; `close()` called on exit.
- **Testing requirements:** In-memory `Client(MCPServer)` tests; timeout test.
- **Extension ideas:** Switch to Streamable HTTP with a bearer token.
- **Implementation steps:** (1) write deterministic tools and their tests first; (2) wire the agent/graph; (3) add callbacks/guards; (4) add eval cases; (5) run and record traces.

## Level 4: Multiple MCP servers on one agent

- **Problem statement:** Add a second server (mapping lookup) and prefix names.
- **Learning objectives:** Name collisions; allow-lists; per-server timeouts.
- **Architecture:** Agent -> two `McpToolset`s.
- **Folder structure:** `l4/`
- **Dependencies:** same
- **Expected output:** Both tools usable; filter blocks others.
- **Testing requirements:** Assert tool lists after filtering; collision test.
- **Extension ideas:** Add `require_confirmation` for a write tool.
- **Implementation steps:** (1) write deterministic tools and their tests first; (2) wire the agent/graph; (3) add callbacks/guards; (4) add eval cases; (5) run and record traces.

## Level 5: Supervisor with two specialists

- **Problem statement:** Research and Validation specialists under a supervisor.
- **Learning objectives:** Delegation via `sub_agents` vs `AgentTool`; scoped context.
- **Architecture:** Supervisor -> 2 agents.
- **Folder structure:** `l5/`
- **Dependencies:** same
- **Expected output:** Supervisor routes correctly on a routing set.
- **Testing requirements:** Delegation tests with stub specialists.
- **Extension ideas:** Add structured `output_schema` results.
- **Implementation steps:** (1) write deterministic tools and their tests first; (2) wire the agent/graph; (3) add callbacks/guards; (4) add eval cases; (5) run and record traces.

## Level 6: Supervisor with three specialists, separate toolsets

- **Problem statement:** Research, Database, Validation each with its own toolset (see ch.06).
- **Learning objectives:** Least privilege; per-agent MCP connections.
- **Architecture:** Chapter 06 architecture.
- **Folder structure:** `l6/`
- **Dependencies:** same
- **Expected output:** Each specialist can only call its own tools (assert).
- **Testing requirements:** Permission-boundary tests; routing eval.
- **Extension ideas:** Add a Developer agent with read-only repo tools.
- **Implementation steps:** (1) write deterministic tools and their tests first; (2) wire the agent/graph; (3) add callbacks/guards; (4) add eval cases; (5) run and record traces.

## Level 7: Hybrid deterministic + agentic workflow

- **Problem statement:** Build the document pipeline: code stages plus one LLM classification node.
- **Learning objectives:** `Workflow` graph, routes, `RetryConfig`, propose/dispose guard (ch.11).
- **Architecture:** Ch.02 flowchart as a `Workflow`.
- **Folder structure:** `l7/pipeline.py`, `guard.py`
- **Dependencies:** same
- **Expected output:** Ambiguous changes route to review; valid ones apply once.
- **Testing requirements:** Route-coverage tests; replay idempotency test.
- **Extension ideas:** Persist the idempotency ledger.
- **Implementation steps:** (1) write deterministic tools and their tests first; (2) wire the agent/graph; (3) add callbacks/guards; (4) add eval cases; (5) run and record traces.

## Level 8: Multi-agent app with human-in-the-loop

- **Problem statement:** Pause at review; resume on approval via persistent sessions.
- **Learning objectives:** HITL nodes, resume, audit trail.
- **Architecture:** Level 7 + review node + approvals API.
- **Folder structure:** `l8/`
- **Dependencies:** `google-adk`, `fastapi`
- **Expected output:** Run pauses, resumes after decision, audit log complete.
- **Testing requirements:** Resume test across process restart.
- **Extension ideas:** Add reviewer roles.
- **Implementation steps:** (1) write deterministic tools and their tests first; (2) wire the agent/graph; (3) add callbacks/guards; (4) add eval cases; (5) run and record traces.

## Level 9: Production multi-agent FastAPI app

- **Problem statement:** Persistent state, logging, tracing, evaluation and deployment.
- **Learning objectives:** Everything in ch.09-10.
- **Architecture:** API -> queue -> worker (workflow) -> stores; OTel traces.
- **Folder structure:** `src/docsvc/...` per ch.09
- **Dependencies:** + `opentelemetry-*`, DB driver
- **Expected output:** Deployed container; CI runs unit + eval; dashboards show failure classes.
- **Testing requirements:** Full pyramid from ch.10 in CI.
- **Extension ideas:** Multi-tenancy, canary deploys, cost budgets.
- **Implementation steps:** (1) write deterministic tools and their tests first; (2) wire the agent/graph; (3) add callbacks/guards; (4) add eval cases; (5) run and record traces.
