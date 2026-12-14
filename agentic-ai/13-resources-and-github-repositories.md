# 13 - Resources and GitHub Repositories

**Verification method (2026-12-11):** each repository below was cloned from GitHub and its
latest commit date read (two entries marked "API" were read via the GitHub API instead).
The date shows recency only, so judge activity yourself (for example `mcp-agent` is much slower than the rest);
it does **not** establish production-readiness.
Directory pointers come from the actual repository trees. Publication dates are given only
where they were read from a source in this session; otherwise the entry says *date not verified*.

## Repositories

| Repo | Type | Last commit | Supports | What to study |
|------|------|-------------|----------|---------------|
| https://github.com/google/adk-python | Official | 2026-12-10 | ch.04, 06, 10 | `src/google/adk/workflow`, `agents/llm_agent.py`, `tools/mcp_tool`, `evaluation` |
| https://github.com/google/adk-samples | Official | 2026-12-10 | ch.04, 12 | `python/` agents; also `core/`, `contrib/` (note: some samples may target older ADK; check versions) |
| https://github.com/google/adk-docs | Official | 2026-12-11 | ch.04 | `docs/`, `examples/` (python, go, java, kotlin, typescript); site: https://adk.dev/ |
| https://github.com/modelcontextprotocol/modelcontextprotocol | Official | 2026-12-10 | ch.05 | Specification and schema |
| https://github.com/modelcontextprotocol/python-sdk | Official | 2026-11-05 | ch.05, 06 | `examples/servers/*` (simple-tool, simple-resource, simple-prompt, simple-auth, simple-streamablehttp), `docs/migration.md` |
| https://github.com/modelcontextprotocol/servers | Official reference servers | 2026-12-11 (API) | ch.05 | Reference implementations; treat as examples, not hardened production servers |
| https://github.com/a2aproject/A2A | Official protocol | 2026-12-11 | ch.07 | Specification in `docs/`, `adrs/` |
| https://github.com/langchain-ai/langgraph | Community/vendor framework | 2026-12-11 | ch.03, 11 | `libs/`, `docs/`: graph orchestration, checkpointing |
| https://github.com/crewAIInc/crewAI | Community/vendor framework | 2026-12-11 | ch.03 | Role-based multi-agent abstractions |
| https://github.com/microsoft/autogen | Vendor framework | 2026-11-12 | ch.03, 11 | Multi-agent conversation patterns; check the repo README for current maintenance status before adopting |
| https://github.com/lastmile-ai/mcp-agent | Community | 2026-01-25 (API) | ch.06 | Agent patterns over MCP; slower recent activity |
| https://github.com/run-llama/llama_index | Community/vendor framework | 2026-12-02 | ch.08, 11 | Agentic RAG, retrieval |

Not every repository is equally production-ready; frameworks differ in stability, API churn
and maintenance. Evaluate against your own requirements.

## Articles and guides read in this session

| Title | Type | Date | URL | Supports |
|-------|------|------|-----|----------|
| Building effective agents (Anthropic) | Official engineering guide | Dec 19, 2024 | https://www.anthropic.com/engineering/building-effective-agents | ch.01-03, 11 (workflows vs agents; prefer simple composable patterns) |
| Writing effective tools for agents (Anthropic) | Official engineering guide | Sep 11, 2025 | https://www.anthropic.com/engineering/writing-tools-for-agents | ch.01, 05 |
| Effective context engineering for AI agents (Anthropic) | Official engineering guide | Sep 29, 2025 | https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents | ch.08 |
| Code execution with MCP (Anthropic) | Official engineering guide | Nov 4, 2025 | https://www.anthropic.com/research/code-execution-with-mcp | ch.05, 08 |
| How we built our multi-agent research system (Anthropic) | Official engineering write-up | date not verified | https://www.anthropic.com/engineering/multi-agent-research-system | ch.03 |

## Requested but not verified

The brief asked for Google ADK/A2A tutorials, LangGraph multi-agent guides, observability
and evaluation articles, and recent research papers. **I did not verify specific titles,
dates or URLs for these in this session** (page fetching was rate-limited and I will not
invent citations). Start from https://adk.dev/, the A2A repository docs, the LangGraph docs
directory, and the OpenTelemetry documentation, then add entries here with the dates you read.

## Suggested study order

1. Anthropic: Building effective agents -> context engineering (concepts).
2. adk-docs and `adk-python` Workflow source (ch.04).
3. MCP python-sdk `examples/servers/simple-*`, then `simple-auth`.
4. adk-samples (one agent end to end), then your own Level 3-6 exercises.
5. A2A docs; then LangGraph as a contrasting orchestration model.
6. Evaluation and observability material once you have a running system.

## Roadmap by theme

| Theme | Start with |
|-------|-----------|
| Agent fundamentals | Anthropic guides above |
| Single-agent | adk-docs examples |
| Multi-agent orchestration | adk-python `workflow`, LangGraph |
| Google ADK | adk-docs, adk-samples |
| MCP servers | python-sdk examples, modelcontextprotocol/servers |
| MCP clients | python-sdk `docs/` client section, ADK `McpToolset` |
| ADK + MCP | ch.06 plus adk-python `tools/mcp_tool` |
| A2A | a2aproject/A2A, ADK `a2a` package (experimental) |
| Observability/evaluation | ADK `evaluation` and `telemetry`, OpenTelemetry docs |
