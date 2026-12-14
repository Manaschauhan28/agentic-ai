import asyncio, sys
from mcp import Client, StdioServerParameters

async def main():
    params = StdioServerParameters(command=sys.executable, args=["mcp_server.py"])
    async with Client(params) as c:
        tools = await c.list_tools()
        print([t.name for t in tools.tools])
        r = await c.call_tool("validate_xml_id", {"xml_id": "sec-12"})
        print(r.structured_content, r.is_error)
        res = await c.list_resources()
        print([str(x.uri) for x in res.resources])
        rr = await c.read_resource("schema://sections")
        print(rr.contents[0].text)
        p = await c.get_prompt("review_change", {"change": "x->y"})
        print(p.messages[0].content.text)
asyncio.run(main())
