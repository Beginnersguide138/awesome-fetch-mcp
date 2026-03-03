import asyncio
import logging
from typing import Dict, Any, Optional
from playwright.async_api import async_playwright, Browser, Page, Error as PlaywrightError
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from .config import HTTP_PROXY, HTTPS_PROXY, NO_PROXY, MAX_PAYLOAD_SIZE

logger = logging.getLogger(__name__)

class BrowserManager:
    def __init__(self):
        self._browser: Optional[Browser] = None
        self._playwright = None
        self._semaphore = asyncio.Semaphore(5)  # Limit concurrent contexts
        self._lock = asyncio.Lock() # Prevent race condition during initialization

    async def get_browser(self) -> Browser:
        async with self._lock:
            if not self._browser:
                self._playwright = await async_playwright().start()

                proxy_settings = None
                if HTTP_PROXY or HTTPS_PROXY:
                     proxy_settings = {
                        "server": HTTPS_PROXY or HTTP_PROXY,
                     }
                     if NO_PROXY:
                        proxy_settings["bypass"] = NO_PROXY

                self._browser = await self._playwright.chromium.launch(
                    headless=True,
                    proxy=proxy_settings,
                    args=[
                        '--disable-dev-shm-usage',
                        '--no-sandbox',
                        '--disable-setuid-sandbox'
                    ]
                )
            return self._browser

    async def close(self):
        if self._browser:
            await self._browser.close()
            self._browser = None
        if self._playwright:
            await self._playwright.stop()
            self._playwright = None

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((PlaywrightError, Exception)),
        reraise=True
    )
    async def fetch_url(self, url: str, wait_for: int = 0, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        async with self._semaphore:
            browser = await self.get_browser()
            # Create a completely isolated context
            context = await browser.new_context(extra_http_headers=headers)
            page = await context.new_page()

            result = {
                "url": url,
                "html": "",
                "screenshot": None,
                "error": None,
                "status": 0,
                "content_type": ""
            }

            try:
                # Intercept response to check Content-Length
                async def check_response(response):
                    if response.url == url:
                        result["status"] = response.status

                        content_length = response.headers.get("content-length")
                        if content_length and int(content_length) > MAX_PAYLOAD_SIZE:
                            raise Exception(f"Payload size ({content_length}) exceeds limits.")

                        content_type = response.headers.get("content-type")
                        if content_type:
                            result["content_type"] = content_type

                page.on("response", check_response)

                # Navigate to the page
                response = await page.goto(url, wait_until="networkidle" if wait_for else "domcontentloaded", timeout=30000)

                if not response:
                    raise Exception("No response received")

                if response.status == 429 or 500 <= response.status < 600:
                    raise Exception(f"HTTP Error {response.status}")

                if wait_for > 0:
                    await page.wait_for_timeout(wait_for)

                # Get content and optionally screenshot
                # We do this for HTML pages, others might fail to extract innerHTML
                if "text/html" in result.get("content_type", "text/html"):
                   result["html"] = await page.content()
                   result["screenshot"] = await page.screenshot(type="png", full_page=True)
                else:
                    # For PDFs/Binaries, we might need to fetch the bytes directly using route or standard HTTP client.
                    # We will handle this in graph using aiohttp for simplicity for non-html downloads
                     pass

            except Exception as e:
                logger.error(f"Error fetching {url}: {e}")
                result["error"] = str(e)
            finally:
                await context.close()

            return result

# Global instance
browser_manager = BrowserManager()
