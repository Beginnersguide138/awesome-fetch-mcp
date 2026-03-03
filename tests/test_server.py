import pytest
import asyncio
from awesome_fetch_mcp.server import mcp, awesome_fetch

@pytest.mark.asyncio
async def test_server_initialization():
    assert mcp.name == "awesome-fetch-mcp"

@pytest.mark.asyncio
async def test_awesome_fetch_tool_metadata():
    tools = await mcp.list_tools()
    assert len(tools) == 1
    tool = tools[0]
    assert tool.name == "awesome_fetch"
    # FastMCP uses parameters for input schema
    assert "urls" in tool.parameters["properties"]

@pytest.mark.asyncio
async def test_invalid_url():
    # Should catch invalid URL schemes and not crash
    result = await awesome_fetch(urls=["ftp://example.com"])
    assert "Invalid URL scheme" in result
