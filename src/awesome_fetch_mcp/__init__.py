from .server import mcp
from .config import MCP_TRANSPORT, MCP_HOST, MCP_PORT

def main():
    kwargs = {"transport": MCP_TRANSPORT}
    if MCP_TRANSPORT != "stdio":
        kwargs["host"] = MCP_HOST
        kwargs["port"] = MCP_PORT
    mcp.run(**kwargs)
