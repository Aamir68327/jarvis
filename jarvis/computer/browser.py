"""
JARVIS — Browser Automation.

Uses Playwright to automate web interactions asynchronously.
Supports headless and headed modes, navigation, clicking, and extraction.
"""

from __future__ import annotations

import structlog
from typing import Any

logger = structlog.get_logger(__name__)


class BrowserController:
    """Automates web browser interactions using Playwright."""

    def __init__(self) -> None:
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None

    async def start(self, headless: bool = False) -> bool:
        """Start the browser."""
        try:
            from playwright.async_api import async_playwright
            
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(headless=headless)
            self._context = await self._browser.new_context(
                viewport={'width': 1920, 'height': 1080}
            )
            self._page = await self._context.new_page()
            
            logger.info("browser_started", headless=headless)
            return True
            
        except Exception as e:
            logger.error("browser_start_failed", error=str(e))
            return False

    async def goto(self, url: str) -> bool:
        """Navigate to a URL."""
        page = self._page
        if not page:
            if not await self.start():
                return False
            page = self._page
            
        if not page:
            return False
            
        try:
            await page.goto(url, wait_until="domcontentloaded")
            logger.debug("browser_navigated", url=url)
            return True
        except Exception as e:
            logger.error("browser_nav_failed", url=url, error=str(e))
            return False

    async def get_page_content(self) -> str:
        """Get the text content of the current page."""
        page = self._page
        if not page:
            return ""
            
        try:
            # Simple text extraction, could be improved with readability.js
            text = await page.evaluate("document.body.innerText")
            return text
        except Exception as e:
            logger.error("browser_extract_failed", error=str(e))
            return ""

    async def close(self) -> None:
        """Close the browser and release resources."""
        try:
            if self._context:
                await self._context.close()
            if self._browser:
                await self._browser.close()
            if self._playwright:
                await self._playwright.stop()
                
            self._page = None
            self._context = None
            self._browser = None
            self._playwright = None
            
            logger.info("browser_closed")
        except Exception as e:
            logger.error("browser_close_failed", error=str(e))
