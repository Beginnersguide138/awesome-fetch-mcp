import asyncio
from typing import TypedDict, List, Dict, Any, Optional
import logging
import aiohttp
from langgraph.graph import StateGraph, START, END

from .config import MAX_CHARS, MAX_PAYLOAD_SIZE, VISION_ENABLED, create_ssl_context
from .security import validate_url
from .parsers import parse_html, extract_pdf, extract_docx, extract_xlsx, extract_pptx, process_image
from .browser import browser_manager
from .llm import analyze_image

logger = logging.getLogger(__name__)

class UrlResult(TypedDict):
    url: str
    content: str
    error: Optional[str]
    mime_type: Optional[str]
    images: List[Dict[str, Any]]

class ResearchState(TypedDict):
    urls: List[str]
    mode: str
    force: bool
    wait_for: int
    headers: Dict[str, str]
    image_prompt: str
    results: List[UrlResult]
    errors: List[str]
    total_chars: int

BINARY_MIMES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}

async def analyze_node(state: ResearchState) -> ResearchState:
    """Validates URLs (scheme, SSRF protection). No HTTP requests needed."""
    urls = state["urls"]
    valid_urls = []
    results = state.get("results", [])

    for url in urls:
        try:
            validate_url(url)
            valid_urls.append(url)
        except Exception as e:
            results.append(UrlResult(url=url, content="", error=str(e), mime_type=None, images=[]))

    state["urls"] = valid_urls
    state["results"] = results
    return state

def _create_connector() -> aiohttp.TCPConnector:
    return aiohttp.TCPConnector(ssl=create_ssl_context())

_DEFAULT_HEADERS = {
    "User-Agent": "awesome-fetch-mcp/0.1 (https://github.com; bot)",
}

async def _download_binary(url: str, headers: Optional[Dict[str, str]] = None) -> bytes:
    """Download binary content via aiohttp with SSL handling."""
    req_headers = {**_DEFAULT_HEADERS, **(headers or {})}
    timeout = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(connector=_create_connector(), timeout=timeout, headers=req_headers) as session:
        async with session.get(url, allow_redirects=True) as res:
            size = int(res.headers.get("content-length", 0))
            if size > MAX_PAYLOAD_SIZE:
                raise ValueError(f"Payload size ({size} bytes) exceeds limit ({MAX_PAYLOAD_SIZE} bytes).")
            return await res.read()

async def _download_and_parse(url: str, headers: Optional[Dict[str, str]], image_prompt: str) -> UrlResult:
    """Fallback for URLs that Playwright can't render (PDF, DOCX downloads, etc.)."""
    req_headers = {**_DEFAULT_HEADERS, **(headers or {})}
    timeout = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(connector=_create_connector(), timeout=timeout, headers=req_headers) as session:
        async with session.get(url, allow_redirects=True) as res:
            content_type = res.content_type.split(";")[0].strip()
            size = int(res.headers.get("content-length", 0))
            if size > MAX_PAYLOAD_SIZE:
                return UrlResult(url=url, content="", error=f"Payload size ({size} bytes) exceeds limit.", mime_type=content_type, images=[])
            content_bytes = await res.read()

    if "pdf" in content_type:
        pdf_res = extract_pdf(content_bytes, extract_images=False)
        return UrlResult(url=url, content=pdf_res["text"], error=None, mime_type=content_type, images=[])
    elif "wordprocessingml" in content_type:
        return UrlResult(url=url, content=extract_docx(content_bytes), error=None, mime_type=content_type, images=[])
    elif "spreadsheetml" in content_type:
        return UrlResult(url=url, content=extract_xlsx(content_bytes), error=None, mime_type=content_type, images=[])
    elif "presentationml" in content_type:
        return UrlResult(url=url, content=extract_pptx(content_bytes), error=None, mime_type=content_type, images=[])
    elif content_type.startswith("image/"):
        if VISION_ENABLED:
            resized = process_image(content_bytes)
            description = await analyze_image(resized, "image/png", image_prompt)
            return UrlResult(url=url, content=description, error=None, mime_type=content_type, images=[])
        return UrlResult(url=url, content="[Image: Vision not enabled]", error=None, mime_type=content_type, images=[])
    else:
        return UrlResult(url=url, content=content_bytes.decode("utf-8", errors="replace"), error=None, mime_type=content_type, images=[])

async def execute_node(state: ResearchState) -> ResearchState:
    """Fetches and parses the content concurrently using Playwright for content-type detection."""
    urls = state["urls"]
    results = state["results"]

    async def process_url(url: str) -> UrlResult:
        try:
            # Use Playwright to navigate and detect content type.
            # Playwright handles SSL natively.
            browser_result = await browser_manager.fetch_url(url, state["wait_for"], state["headers"])

            if browser_result["error"]:
                # Playwright can't handle downloads (PDF, DOCX, etc.)
                # Fall back to direct download via aiohttp
                if "Download is starting" in browser_result["error"]:
                    return await _download_and_parse(url, state["headers"], state["image_prompt"])
                return UrlResult(url=url, content="", error=browser_result["error"], mime_type=None, images=[])

            content_type = browser_result.get("content_type", "text/html").split(";")[0].strip()

            if content_type in BINARY_MIMES:
                # Download binary via aiohttp (Playwright doesn't expose raw bytes easily)
                content_bytes = await _download_binary(url, state["headers"] or None)

                parsed_content = ""
                if "pdf" in content_type:
                    pdf_res = extract_pdf(content_bytes, extract_images=False)
                    parsed_content = pdf_res["text"]
                elif "wordprocessingml" in content_type:
                    parsed_content = extract_docx(content_bytes)
                elif "spreadsheetml" in content_type:
                    parsed_content = extract_xlsx(content_bytes)
                elif "presentationml" in content_type:
                    parsed_content = extract_pptx(content_bytes)

                return UrlResult(url=url, content=parsed_content, error=None, mime_type=content_type, images=[])

            elif content_type.startswith("image/"):
                content_bytes = await _download_binary(url, state["headers"] or None)
                if VISION_ENABLED:
                    content_bytes = process_image(content_bytes)
                    description = await analyze_image(content_bytes, "image/png", state["image_prompt"])
                    return UrlResult(url=url, content=description, error=None, mime_type=content_type, images=[])
                else:
                    return UrlResult(url=url, content="[Image: Vision not enabled]", error=None, mime_type=content_type, images=[])

            else:
                # HTML or unknown: parse the Playwright result
                parsed_html = parse_html(browser_result["html"], state["mode"])
                if VISION_ENABLED and browser_result.get("screenshot"):
                    screenshot_bytes = process_image(browser_result["screenshot"])
                    screenshot_description = await analyze_image(screenshot_bytes, "image/png", state["image_prompt"])
                    parsed_html += f"\n\n---\n\n## Screenshot Analysis\n\n{screenshot_description}"
                return UrlResult(url=url, content=parsed_html, error=None, mime_type="text/html", images=[])

        except Exception as e:
            return UrlResult(url=url, content="", error=str(e), mime_type=None, images=[])

    tasks = [process_url(u) for u in urls]
    completed_results = await asyncio.gather(*tasks)

    results.extend(completed_results)
    state["results"] = results
    state["total_chars"] = sum(len(r["content"]) for r in results if not r["error"])
    return state

def review_node(state: ResearchState) -> ResearchState:
    """Checks character limits and can trigger re-execution if necessary."""
    if state["mode"] == "full" and not state["force"]:
        if state.get("total_chars", 0) > MAX_CHARS:
            for r in state["results"]:
                if not r["error"]:
                    r["error"] = f"Total character count ({state['total_chars']}) exceeded limit ({MAX_CHARS}). Use force=True to override."
                    r["content"] = ""
    return state

def should_retry(state: ResearchState) -> str:
    return END

# Define the graph
graph_builder = StateGraph(ResearchState)
graph_builder.add_node("Analyze", analyze_node)
graph_builder.add_node("Execute", execute_node)
graph_builder.add_node("Review", review_node)

graph_builder.add_edge(START, "Analyze")
graph_builder.add_edge("Analyze", "Execute")
graph_builder.add_edge("Execute", "Review")
graph_builder.add_conditional_edges("Review", should_retry)

workflow = graph_builder.compile()

async def run_workflow(urls: List[str], mode: str = "full", force: bool = False, wait_for: int = 0, headers: Optional[Dict[str, str]] = None, image_prompt: Optional[str] = None) -> List[UrlResult]:
    initial_state = ResearchState(
        urls=urls,
        mode=mode,
        force=force,
        wait_for=wait_for,
        headers=headers or {},
        image_prompt=image_prompt or "",
        results=[],
        errors=[],
        total_chars=0
    )

    final_state = await workflow.ainvoke(initial_state)
    return final_state["results"]
