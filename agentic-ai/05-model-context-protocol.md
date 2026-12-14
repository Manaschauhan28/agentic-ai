# 05 - Model Context Protocol (MCP)

**Prerequisites:** ch.01. **Verified against:** `mcp 2.3.0` source and a run, 2026-12-11.
Spec/docs: https://modelcontextprotocol.io/ · SDK: https://github.com/modelcontextprotocol/python-sdk

> **Breaking change.** In `mcp` 2.x, `FastMCP` was renamed **`MCPServer`**
> (`from mcp.server.mcpserver import MCPServer`). `mcp.server.fastmcp` now raises
> `ModuleNotFoundError` with a pointer to the migration guide. Pin `mcp<2` only if you must keep v1 code.

## What and why

MCP is an open protocol that standardises how AI applications obtain **tools, resources and
prompts** from external servers. Before it, every host/tool pair needed a bespoke integration
(an N x M problem); with MCP a server is written once and any compliant host can use it.

```mermaid
flowchart LR
    subgraph Host[Host application]
        LLM[LLM / agent]
        C1[MCP client A]
        C2[MCP client B]
    end
    C1 <-->|JSON-RPC| S1[MCP server: files]
    C2 <-->|JSON-RPC| S2[MCP server: database]
    LLM --- C1
    LLM --- C2
```

**Execution flow.** The host (your agent app) creates one client per server connection. On
connect, client and server run an *initialize* handshake and negotiate capabilities. The
client lists tools; the host exposes them to the LLM; when the model requests a tool, the
host's client sends a `tools/call` JSON-RPC request and returns the result to the model.
The MCP server never talks to the LLM directly.

## Roles

| Role | Responsibility |
|------|----------------|
| Host | The AI application; decides what the model may do |
| Client | Protocol connection from host to *one* server |
| Server | Exposes capabilities; does the work |

## Primitives

| Primitive | Controlled by | Purpose | Example |
|-----------|---------------|---------|---------|
| Tool | Model (host approves) | Perform an action or computation | `validate_xml_id` |
| Resource | Application | Read-only context addressed by URI | `schema://sections` |
| Prompt | User | Reusable templated instruction | `review_change` |

Rule of thumb: if the model should *decide* to invoke it, it is a tool; if the app should
attach it as context, a resource; if the user picks a template, a prompt.

## Transports

| Transport | Use | Notes |
|-----------|-----|-------|
| stdio | Local subprocess | Simple; server inherits the host's trust boundary |
| Streamable HTTP | Remote servers | Current remote transport; supports auth |
| SSE | Historical remote transport | `MCPServer.run` still accepts `'sse'`; prefer streamable HTTP for new work |

`MCPServer.run(transport: 'stdio' | 'sse' | 'streamable-http')` (verified).

## Server, client, run [RUN]

Server (`examples/verified/mcp_server.py`):

```python
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("demo-validation")

@mcp.tool()
def validate_xml_id(xml_id: str) -> dict:
    """Check that an XML id matches the pattern sec-<digits>."""
    import re
    return {"valid": bool(re.fullmatch(r"sec-\d+", xml_id)), "id": xml_id}

@mcp.resource("schema://sections")
def sections_schema() -> str:
    """The section id schema."""
    return "id pattern: sec-<digits>"

@mcp.prompt()
def review_change(change: str) -> str:
    return f"Review this tracked change for mapping ambiguity: {change}"

if __name__ == "__main__":
    mcp.run("stdio")
```

Client (`examples/verified/mcp_client.py`):

```python
import asyncio, sys
from mcp import Client, StdioServerParameters

async def main():
    params = StdioServerParameters(command=sys.executable, args=["mcp_server.py"])
    async with Client(params) as c:
        tools = await c.list_tools()                       # discovery
        print([t.name for t in tools.tools])
        r = await c.call_tool("validate_xml_id", {"xml_id": "sec-12"})
        print(r.is_error)
        res = await c.list_resources()
        rr = await c.read_resource("schema://sections")
        p = await c.get_prompt("review_change", {"change": "x->y"})

asyncio.run(main())
```

Observed output: `['validate_xml_id']`, `False`, `['schema://sections']`, the resource text, and the prompt text.
Note: with an un-annotated `dict` return, `structured_content` was `None` in this run; return a
Pydantic model or typed dict if you need structured output guaranteed.

`Client` accepts a `Server`, `MCPServer`, transport, `StdioServerParameters` or a URL string, plus
`read_timeout_seconds`, `sampling_callback`, `elicitation_callback`, `list_roots_callback`,
`logging_callback`. Use `read_timeout_seconds` for timeouts and wrap calls in `try/except`;
check `result.is_error` because tool-level errors are returned, not raised.

`MCPServer` accepts `auth_server_provider`, `token_verifier`, `auth` (AuthSettings), `lifespan`
and `middleware`; it also enables resource path-traversal protection by default
(`reject_path_traversal`, `reject_absolute_paths`, `reject_null_bytes`). Configuring
OAuth against a real identity provider was **not executed** here; consult the SDK docs.

## Security

MCP standardises the *plumbing*, not trust. A compliant server can still be malicious,
compromised or over-privileged.

| Risk | Mitigation |
|------|-----------|
| Over-broad tools | Least privilege; one narrow tool per action |
| Prompt injection via tool output/resources | Treat all returned text as untrusted data; never let it widen permissions |
| Tool poisoning (malicious descriptions) | Pin and review servers; filter tools by allow-list |
| Data exfiltration | Network egress rules; no tool that both reads secrets and sends externally |
| Secrets | Env/secret manager; never in prompts or tool args |
| Untrusted servers | Sandbox/containers; prefer servers you control |
| Destructive actions | Human confirmation; audit log every call |
| Input/output validation | Validate args server-side and results client-side |

## How it fails; how to test

Connection drop, hung tool, schema drift. Test with an in-process or stub server, assert
timeouts fire, and verify the allow-list rejects unexpected tools (ch.10).
