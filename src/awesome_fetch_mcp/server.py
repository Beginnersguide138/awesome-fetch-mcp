import logging
import asyncio
from typing import List, Optional, Dict
from fastmcp import FastMCP
from mcp.types import ImageContent

from .graph import run_workflow
from .browser import browser_manager

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

import contextlib

@contextlib.asynccontextmanager
async def lifespan(server: FastMCP):
    """Cleanup resources on server shutdown."""
    yield
    logger.info("Shutting down Awesome Fetch MCP server...")
    from .browser import browser_manager
    await browser_manager.close()

# Initialize FastMCP Server
mcp = FastMCP(
    "awesome-fetch-mcp",
    lifespan=lifespan
)

@mcp.tool()
async def awesome_fetch(
    urls: List[str],
    mode: str = "full",
    force: bool = False,
    wait_for: int = 0,
    headers: Optional[Dict[str, str]] = None
):
    """
    Fetches, structures, and returns content from a list of URLs.

    Args:
        urls: List of URLs to fetch.
        mode: The depth of extraction ('full', 'outline', 'metadata').
        force: Ignore character limits (max 20,000 chars for 'full' mode).
        wait_for: Milliseconds to wait for dynamic content (networkidle).
        headers: Optional dictionary of HTTP headers (e.g. for authentication).
    """
    logger.info(f"Fetching {len(urls)} URLs with mode='{mode}', force={force}, wait_for={wait_for}")

    try:
        results = await run_workflow(urls, mode=mode, force=force, wait_for=wait_for, headers=headers)

        # Format the output into a single Markdown string
        # FastMCP allows tools to return strings, Images, or list of strings/Images
        output = []

        for i, result in enumerate(results):
            url = result["url"]
            content = result["content"]
            error = result["error"]

            text_block = f"# Source: {url}\n"
            if error:
                 text_block += f"**Error:** {error}\n\n"
            else:
                 text_block += f"{content}\n\n"

            if i < len(results) - 1:
                text_block += "---\n\n"

            output.append(text_block.strip())

            import base64
            if "images" in result:
                for img in result["images"]:
                    b64_data = base64.b64encode(img["data"]).decode('utf-8')
                    output.append(ImageContent(type="image", data=b64_data, mimeType="image/png"))

        # If output contains only strings, return a single joined string for convenience
        if all(isinstance(x, str) for x in output):
            return "\n\n".join(output)

        return output
    except Exception as e:
        logger.error(f"Error during awesome_fetch execution: {e}")
        return f"Workflow Execution Error: {e}"

if __name__ == "__main__":
    mcp.run()
