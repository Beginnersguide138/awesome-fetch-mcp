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
        self._semaphore = asyncio.Semaphore(5)
        self._lock = asyncio.Lock()

    async def _cleanup_locked(self):
        """Clean up browser and playwright resources. Must be called while holding self._lock."""
        if self._browser:
            try:
                await self._browser.close()
            except Exception:
                pass
            self._browser = None
        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception:
                pass
            self._playwright = None

    async def get_browser(self) -> Browser:
        async with self._lock:
            if self._browser and self._browser.is_connected():
                return self._browser

            # Browser is None or disconnected — clean up and recreate
            await self._cleanup_locked()

            self._playwright = await async_playwright().start()

            proxy_settings = None
            if HTTP_PROXY or HTTPS_PROXY:
                proxy_settings = {
                    "server": HTTPS_PROXY or HTTP_PROXY,
                }
                if NO_PROXY:
                    proxy_settings["bypass"] = NO_PROXY

            try:
                self._browser = await self._playwright.chromium.launch(
                    headless=True,
                    proxy=proxy_settings,
                    args=[
                        '--disable-dev-shm-usage',
                        '--no-sandbox',
                        '--disable-setuid-sandbox'
                    ]
                )
            except Exception as e:
                if "Executable doesn't exist" in str(e):
                    raise RuntimeError(
                        "Playwright Chromium is not installed. "
                        "Run: playwright install chromium"
                    ) from e
                raise
            return self._browser

    async def close(self):
        async with self._lock:
            await self._cleanup_locked()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((PlaywrightError, Exception)),
        reraise=True
    )
    async def fetch_url(self, url: str, wait_for: int = 0, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        async with self._semaphore:
            browser = await self.get_browser()
            context = None
            try:
                context = await browser.new_context(extra_http_headers=headers)
                page = await context.new_page()
            except PlaywrightError:
                if context:
                    try:
                        await context.close()
                    except Exception:
                        pass
                async with self._lock:
                    if self._browser is browser:
                        self._browser = None
                raise

            result = {
                "url": url,
                "html": "",
                "screenshot": None,
                "error": None,
                "status": 0,
                "content_type": ""
            }

            try:
                response = await page.goto(url, wait_until="networkidle" if wait_for else "domcontentloaded", timeout=30000)

                if not response:
                    raise Exception("No response received")

                result["status"] = response.status
                result["content_type"] = response.headers.get("content-type", "")

                content_length = response.headers.get("content-length")
                if content_length and int(content_length) > MAX_PAYLOAD_SIZE:
                    raise Exception(f"Payload size ({content_length}) exceeds limits.")

                if response.status == 429 or 500 <= response.status < 600:
                    raise Exception(f"HTTP Error {response.status}")

                if wait_for > 0:
                    await page.wait_for_timeout(wait_for)

                # Extract content for HTML pages
                content_type = result["content_type"].split(";")[0].strip()
                if not content_type or "text/html" in content_type or "text/plain" in content_type:
                    result["html"] = await page.content()
                    result["screenshot"] = await page.screenshot(type="png", full_page=True)

            except Exception as e:
                logger.error(f"Error fetching {url}: {e}")
                result["error"] = str(e)
            finally:
                try:
                    await context.close()
                except Exception:
                    pass

            return result

# Global instance
browser_manager = BrowserManager()
