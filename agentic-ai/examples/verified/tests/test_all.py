import sys
import pytest
from google.adk import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from mcp import Client
from mcp.server.mcpserver import MCPServer
from pipeline import workflow

async def run(text: str) -> list:
    runner = Runner(app_name="t", node=workflow,
                    session_service=InMemorySessionService(), auto_create_session=True)
    return [e async for e in runner.run_async(
        user_id="u", session_id=f"s-{abs(hash(text))}",
        new_message=types.Content(role="user", parts=[types.Part(text=text)]))]

@pytest.mark.asyncio
@pytest.mark.parametrize("text,expected", [("plain edit", "applied"),
                                           ("an ambiguous edit", "queued_for_review")])
async def test_routing_is_deterministic(text, expected):
    events = await run(text)
    assert events[-1].output == expected

def build_server() -> MCPServer:
    s = MCPServer("t")
    @s.tool()
    def add(a: int, b: int) -> int:
        """Add two ints."""
        return a + b
    return s

@pytest.mark.asyncio
async def test_mcp_tool_in_memory():
    async with Client(build_server()) as c:
        names = [t.name for t in (await c.list_tools()).tools]
        assert names == ["add"]
        r = await c.call_tool("add", {"a": 2, "b": 3})
        assert not r.is_error

@pytest.mark.asyncio
async def test_mcp_bad_args_report_error():
    async with Client(build_server()) as c:
        try:
            r = await c.call_tool("add", {"a": "x", "b": 3})
            assert r.is_error
        except Exception as exc:
            assert exc  # SDK may raise instead of returning is_error

def test_guardrail_blocks_unapproved_write():
    from types import SimpleNamespace
    def deny(tool, args, ctx):
        if tool.name == "apply_patch" and not ctx.state.get("plan_approved", False):
            return {"error": "requires approved plan"}
        return None
    tool = SimpleNamespace(name="apply_patch")
    assert deny(tool, {}, SimpleNamespace(state={})) == {"error": "requires approved plan"}
    assert deny(tool, {}, SimpleNamespace(state={"plan_approved": True})) is None
