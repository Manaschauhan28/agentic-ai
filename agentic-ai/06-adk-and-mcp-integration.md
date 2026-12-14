# 06 - Integrating MCP with Google ADK

**Prerequisites:** ch.04-05. **Verified against:** `google-adk 2.16.1` + `mcp 2.3.0`, 2026-12-11.

## McpToolset (signature verified)

`McpToolset(*, connection_params, tool_filter=None, tool_name_prefix=None,
tool_list_cache_ttl_seconds=None, auth_scheme=None, auth_credential=None,
require_confirmation=False, header_provider=None, progress_callback=None,
use_mcp_resources=False, sampling_callback=None, elicitation_callback=None, ...)`.
`MCPToolset` is an alias. `connection_params` is one of `StdioConnectionParams`
(`server_params`, `timeout`), `StreamableHTTPConnectionParams` (`url`, `headers`, `timeout`,
`sse_read_timeout`, `terminate_on_close`, ...), `SseConnectionParams`, or `StdioServerParameters`.

### Discovery and filtering [RUN]

```python
import asyncio, sys
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
from mcp import StdioServerParameters

async def main():
    ts = McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(command=sys.executable, args=["mcp_server.py"]),
            timeout=10.0,
        ),
        tool_filter=["validate_xml_id"],        # allow-list
        tool_name_prefix="validation",
    )
    try:
        print([t.name for t in await ts.get_tools()])
    finally:
        await ts.close()                         # always release the connection

asyncio.run(main())
```

Output: `['validate_xml_id']`. Observation: `get_tools()` returned the **unprefixed** name; the
prefix is applied by `get_tools_with_prefix()` in `BaseToolset`, which is the path agents use. Do not
assert prefixed names against `get_tools()` in tests.

## Lifecycle and sharing

Each `McpToolset` instance owns its own connection to its server. Therefore:

| Design | Connections | Use when |
|--------|-------------|----------|
| One toolset per specialist agent | One per toolset | Different servers or different permissions (**recommended**) |
| One shared toolset instance given to several agents | One, shared | Same server, same permissions, stateless tools |
| New toolset per request | Many | Per-user credentials via `header_provider`; pay connection cost |

Always `await toolset.close()` on shutdown. Whether the `Runner` closes toolsets for you was
**not verified**; close explicitly in your app's lifespan handler.

## Target architecture

```mermaid
flowchart TD
    SUP[Supervisor agent<br/>no MCP tools] --> RA[Research agent]
    SUP --> DA[Developer agent]
    SUP --> DBA[Database agent]
    SUP --> VA[Validation agent]
    RA --- RM[Research MCP server]
    DA --- GM[Repository MCP server]
    DBA --- DM[Database MCP server]
    VA --- VT[Local validation tools]
```

**Execution flow.** The supervisor only sees specialist *descriptions* (via `sub_agents` or
`AgentTool`). Delegating to a specialist hands control to an agent whose tools come from its
own toolset; the supervisor itself holds no MCP tools, so it cannot bypass a specialist's
permission boundary.

## Implementation [UNRUN: needs model credentials and real servers]

```python
import os
from google.adk import Agent
from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

MODEL = os.environ["ADK_MODEL"]

def http_toolset(url_env: str, token_env: str, allow: list[str]) -> McpToolset:
    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=os.environ[url_env],
            headers={"Authorization": f"Bearer {os.environ[token_env]}"},
            timeout=15.0,
        ),
        tool_filter=allow,
    )

def validate_plan(plan: dict) -> dict:
    """Deterministic check of an update plan against the mapping schema."""
    return {"valid": bool(plan.get("operations"))}

research_ts = http_toolset("RESEARCH_MCP_URL", "RESEARCH_MCP_TOKEN", ["search_docs"])
repo_ts = http_toolset("REPO_MCP_URL", "REPO_MCP_TOKEN", ["read_file", "list_files"])  # read-only
db_ts = http_toolset("DB_MCP_URL", "DB_MCP_TOKEN", ["query_mapping"])                  # no writes

research = Agent(name="research", model=MODEL, description="Finds reference material.",
                 instruction="Search and summarise; cite sources.", tools=[research_ts])
developer = Agent(name="developer", model=MODEL, description="Reads repository files.",
                  instruction="Read-only code inspection.", tools=[repo_ts])
database = Agent(name="database", model=MODEL, description="Looks up XML mappings.",
                 instruction="Run read-only mapping queries.", tools=[db_ts])
validation = Agent(name="validation", model=MODEL, description="Validates update plans.",
                   instruction="Call validate_plan; report pass/fail.", tools=[validate_plan])

supervisor = Agent(
    name="supervisor", model=MODEL,
    description="Coordinates specialists.",
    instruction="Delegate each subtask to exactly one specialist; never invent results.",
    sub_agents=[research, developer, database, validation],
)
```

Verified aspects: the constructors and parameter names. Not verified: live delegation behaviour.

## Error handling and security boundaries

- Set `timeout` on every connection; handle failures in `on_tool_error_callback` returning a structured error.
- Use `tool_filter` as an allow-list; add `require_confirmation` for write tools.
- Use `header_provider` to pass per-request credentials instead of static tokens.
- The supervisor having no MCP tools is the key boundary; do not add specialist toolsets to it "for convenience".

## How it fails; how to test

Server down at startup (test lazy connect and error path), tool list changes (cache TTL),
leaked connections (assert `close()` is called in a lifespan test).
