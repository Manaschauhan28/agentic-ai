import asyncio, sys
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
from mcp import StdioServerParameters

async def main():
    ts = McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(command=sys.executable, args=["mcp_server.py"]),
            timeout=10.0,
        ),
        tool_filter=["validate_xml_id"],
        tool_name_prefix="validation",
    )
    try:
        tools = await ts.get_tools()
        print([t.name for t in tools])
    finally:
        await ts.close()
asyncio.run(main())
