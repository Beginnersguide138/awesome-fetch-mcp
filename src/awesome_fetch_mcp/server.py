import logging
import contextlib
from typing import List, Optional, Dict
from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from .graph import run_workflow
from .browser import browser_manager
from .config import MCP_TRANSPORT, MCP_HOST, MCP_PORT, AUTH_SECRET
from .auth import JWTAuthProvider, create_token

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

@contextlib.asynccontextmanager
async def lifespan(server: FastMCP):
    """Manage server lifecycle and cleanup resources on shutdown."""
    logger.info("awesome-fetch-mcp starting up")
    logger.info("Playwright Chromium required: run 'playwright install chromium' if not installed")
    yield
    logger.info("Shutting down Awesome Fetch MCP server...")
    await browser_manager.close()

mcp = FastMCP(
    "awesome-fetch-mcp",
    lifespan=lifespan,
    auth=JWTAuthProvider() if AUTH_SECRET else None,
)

if AUTH_SECRET:
    @mcp.custom_route("/token", methods=["POST"])
    async def token_endpoint(request: Request) -> JSONResponse:
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "Invalid JSON body"}, status_code=400)

        secret = body.get("secret")
        if secret != AUTH_SECRET:
            return JSONResponse({"error": "Invalid secret"}, status_code=401)

        tenant_id = body.get("tenant_id")
        if not tenant_id:
            return JSONResponse({"error": "tenant_id is required"}, status_code=400)

        token_data = create_token(tenant_id)
        logger.info(f"Token issued for tenant: {tenant_id}")
        return JSONResponse(token_data)

@mcp.tool()
async def awesome_fetch(
    urls: List[str],
    mode: str = "full",
    force: bool = False,
    wait_for: int = 0,
    headers: Optional[Dict[str, str]] = None,
    image_prompt: Optional[str] = None,
):
    """
    Fetches, structures, and returns content from a list of URLs.

    Args:
        urls: List of URLs to fetch.
        mode: The depth of extraction ('full', 'outline', 'metadata').
        force: Ignore character limits (max 20,000 chars for 'full' mode).
        wait_for: Milliseconds to wait for dynamic content (networkidle).
        headers: Optional dictionary of HTTP headers (e.g. for authentication).
        image_prompt: Optional prompt for image analysis (e.g. "Extract insurance premiums for 35-year-old male").
    """
    logger.info(f"Fetching {len(urls)} URLs with mode='{mode}', force={force}, wait_for={wait_for}")

    try:
        results = await run_workflow(urls, mode=mode, force=force, wait_for=wait_for, headers=headers, image_prompt=image_prompt)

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

        return "\n\n".join(output)
    except Exception as e:
        logger.error(f"Error during awesome_fetch execution: {e}")
        return f"Workflow Execution Error: {e}"

if __name__ == "__main__":
    mcp.run(transport=MCP_TRANSPORT, host=MCP_HOST, port=MCP_PORT)
