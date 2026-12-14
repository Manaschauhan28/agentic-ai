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
