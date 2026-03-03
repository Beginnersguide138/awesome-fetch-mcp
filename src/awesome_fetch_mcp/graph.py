import asyncio
from typing import TypedDict, List, Dict, Any, Optional
import logging
import aiohttp
from langgraph.graph import StateGraph, START, END

from .config import MAX_CHARS, VISION_ENABLED
from .security import validate_url, check_payload_size
from .parsers import parse_html, extract_pdf, extract_docx, extract_xlsx, extract_pptx, process_image
from .browser import browser_manager

logger = logging.getLogger(__name__)

class UrlResult(TypedDict):
    url: str
    content: str
    error: Optional[str]
    mime_type: Optional[str]
    images: List[Dict[str, Any]] # List of dicts like {"data": bytes, "mime_type": str}

class ResearchState(TypedDict):
    urls: List[str]
    mode: str
    force: bool
    wait_for: int
    headers: Dict[str, str]
    results: List[UrlResult]
    errors: List[str]
    total_chars: int

async def analyze_node(state: ResearchState) -> ResearchState:
    """Validates URLs and checks basic connectivity/MIME types."""
    urls = state["urls"]
    valid_urls = []
    results = state.get("results", [])

    async with aiohttp.ClientSession() as session:
        for url in urls:
            try:
                validate_url(url)
                # Head request to get MIME type and size
                size = await check_payload_size(session, url)
                async with session.head(url, allow_redirects=True, timeout=5) as response:
                    mime_type = response.headers.get("content-type", "").split(";")[0]

                # We won't block here, just store the validated URL
                valid_urls.append({"url": url, "mime_type": mime_type})

            except Exception as e:
                results.append(UrlResult(url=url, content="", error=str(e), mime_type=None, images=[]))

    state["urls"] = [u["url"] for u in valid_urls]
    state["results"] = results
    return state

async def execute_node(state: ResearchState) -> ResearchState:
    """Fetches and parses the content concurrently."""
    urls = state["urls"]
    results = state["results"]

    async def process_url(url: str):
        try:
            # We assume it's HTML/text if not specified or unknown
            async with aiohttp.ClientSession() as session:
                async with session.head(url, allow_redirects=True, timeout=5) as head_res:
                    mime = head_res.headers.get("content-type", "").split(";")[0]

            if mime in ["application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/vnd.openxmlformats-officedocument.presentationml.presentation"]:
                 # Download binary
                 async with aiohttp.ClientSession() as session:
                     async with session.get(url, allow_redirects=True, timeout=30) as res:
                         content_bytes = await res.read()

                         parsed_content = ""
                         images = []
                         if "pdf" in mime:
                             pdf_res = extract_pdf(content_bytes, extract_images=VISION_ENABLED)
                             parsed_content = pdf_res["text"]
                             if VISION_ENABLED:
                                 for img in pdf_res["images"]:
                                     images.append({"data": img["data"], "mime_type": "image/png"})
                         elif "wordprocessingml" in mime:
                             parsed_content = extract_docx(content_bytes)
                         elif "spreadsheetml" in mime:
                             parsed_content = extract_xlsx(content_bytes)
                         elif "presentationml" in mime:
                             parsed_content = extract_pptx(content_bytes)

                         return UrlResult(url=url, content=parsed_content, error=None, mime_type=mime, images=images)

            elif mime.startswith("image/"):
                # Handle image directly
                 async with aiohttp.ClientSession() as session:
                     async with session.get(url, allow_redirects=True, timeout=30) as res:
                         content_bytes = await res.read()
                         images = []
                         if VISION_ENABLED:
                             processed_bytes = process_image(content_bytes)
                             images.append({"data": processed_bytes, "mime_type": "image/png"})
                         return UrlResult(url=url, content="[Image Content Processed]", error=None, mime_type=mime, images=images)
            else:
                # Use browser for HTML or unknown
                browser_result = await browser_manager.fetch_url(url, state["wait_for"], state["headers"])
                if browser_result["error"]:
                    return UrlResult(url=url, content="", error=browser_result["error"], mime_type="text/html", images=[])
                else:
                    parsed_html = parse_html(browser_result["html"], state["mode"])
                    images = []
                    if VISION_ENABLED and browser_result.get("screenshot"):
                        images.append({"data": browser_result["screenshot"], "mime_type": "image/png"})
                    return UrlResult(url=url, content=parsed_html, error=None, mime_type="text/html", images=images)

        except Exception as e:
            return UrlResult(url=url, content="", error=str(e), mime_type=None, images=[])

    # Concurrently process all validated URLs
    tasks = [process_url(u) for u in urls]
    completed_results = await asyncio.gather(*tasks)

    results.extend(completed_results)
    state["results"] = results

    # Calculate total chars
    total = sum(len(r["content"]) for r in results if not r["error"])
    state["total_chars"] = total

    return state

def review_node(state: ResearchState) -> ResearchState:
    """Checks character limits and can trigger re-execution if necessary."""
    if state["mode"] == "full" and not state["force"]:
        if state.get("total_chars", 0) > MAX_CHARS:
            # According to specs: 20,000文字超えはエラー
            # We add error message and empty out content
            for r in state["results"]:
                if not r["error"]:
                    r["error"] = f"Total character count ({state['total_chars']}) exceeded limit ({MAX_CHARS}). Use force=True to override."
                    r["content"] = ""
    return state

def should_retry(state: ResearchState) -> str:
    """Decides whether to re-execute based on the review."""
    # Here we could implement more complex logic.
    # For instance, if an error says we exceeded limit, we might want to try outline mode?
    # But specification specifically says: 20,000文字超えはエラー.
    # We will just route to END for now, but this is the hook for cyclic flows.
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

async def run_workflow(urls: List[str], mode: str = "full", force: bool = False, wait_for: int = 0, headers: Optional[Dict[str, str]] = None) -> List[UrlResult]:
    initial_state = ResearchState(
        urls=urls,
        mode=mode,
        force=force,
        wait_for=wait_for,
        headers=headers or {},
        results=[],
        errors=[],
        total_chars=0
    )

    final_state = await workflow.ainvoke(initial_state)
    return final_state["results"]
