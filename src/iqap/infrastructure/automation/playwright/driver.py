"""
Playwright Browser Driver

Manages browser lifecycle: start, stop, screenshot capture.
Separated from action execution for better organization.
"""
import base64
import logging
import asyncio
import sys
from typing import Optional, Dict, Any, List
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, UTC
from playwright.sync_api import sync_playwright, Browser, BrowserContext, Page, ConsoleMessage

from .factory import PlaywrightActionFactory
from .dom_scraper import DOMScraper
from ..interfaces import ActionResult

# Allow nested event loops for Windows compatibility
# Skip if using uvloop (incompatible with nest_asyncio)
try:
    import nest_asyncio
    nest_asyncio.apply()
except (ImportError, ValueError):
    # ImportError: nest_asyncio not installed
    # ValueError: Can't patch uvloop (raised when uvloop is active)
    pass

logger = logging.getLogger(__name__)

# Fix for Windows asyncio subprocess issues
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())


class PlaywrightDriver:
    """
    Browser driver managing Playwright browser lifecycle.
    
    Responsibilities:
    - Start/stop browser
    - Create pages
    - Take screenshots
    - Manage browser context
    
    Does NOT handle action execution (that's for actions!)
    """
    
    def __init__(self, headless: bool = True):
        """
        Initialize driver.
        
        Args:
            headless: Run browser in headless mode
        """
        self.headless = headless
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.playwright = None
        self.action_factory = PlaywrightActionFactory()
        self.dom_scraper = DOMScraper()
        self.executor = ThreadPoolExecutor(max_workers=1)
        
        # Console log collection
        self.console_logs: List[Dict[str, Any]] = []
        self.network_requests: List[Dict[str, Any]] = []
        self.page_source: Optional[str] = None
        self.browser_state: Optional[Dict[str, Any]] = None
        
        logger.info(f"Playwright driver initialized (headless={headless})")
    
    def _start_browser_sync(self, browser_type: str = "chromium") -> None:
        """
        Start browser (sync version).
        
        Args:
            browser_type: "chromium", "firefox", or "webkit"
        """
        try:
            logger.info(f"Starting {browser_type} browser...")
            
            self.playwright = sync_playwright().start()
            
            # Get browser launcher
            if browser_type == "chromium":
                launcher = self.playwright.chromium
            elif browser_type == "firefox":
                launcher = self.playwright.firefox
            elif browser_type == "webkit":
                launcher = self.playwright.webkit
            else:
                raise ValueError(f"Unknown browser type: {browser_type}")
            
            # Launch browser with optimized options for faster startup
            launch_args = ['--disable-blink-features=AutomationControlled']
            if self.headless:
                # Additional optimizations for headless mode
                launch_args.extend([
                    '--disable-gpu',
                    '--no-sandbox',
                    '--disable-dev-shm-usage',
                    '--disable-setuid-sandbox',
                ])
            
            self.browser = launcher.launch(
                headless=self.headless,
                args=launch_args
            )
            self.context = self.browser.new_context(
                viewport={"width": 1280, "height": 720},
                ignore_https_errors=True,  # Accept enterprise/self-signed SSL certificates
                permissions=["clipboard-read", "clipboard-write"]  # Grant clipboard access for copy/paste
            )
            self.page = self.context.new_page()
            
            # Grant clipboard permissions for all origins (needed for GoJS copy/paste)
            try:
                self.context.grant_permissions(["clipboard-read", "clipboard-write"])
                logger.debug("Clipboard permissions granted")
            except Exception as e:
                logger.debug(f"Could not grant clipboard permissions: {e}")
            
            # Set up console log listener
            self._setup_console_listener()
            
            # Set up network request listener
            self._setup_network_listener()
            
            logger.info(f"Browser started successfully")
            
        except Exception as e:
            logger.error(f"Failed to start browser: {e}")
            raise
    
    async def start_browser(self, browser_type: str = "chromium") -> None:
        """
        Start browser (async wrapper).
        
        Args:
            browser_type: "chromium", "firefox", or "webkit"
        """
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(self.executor, self._start_browser_sync, browser_type)
    
    def _stop_browser_sync(self) -> None:
        """Stop browser and cleanup resources (sync version)."""
        try:
            logger.info("Stopping browser...")
            
            if self.page:
                self.page.close()
            if self.context:
                self.context.close()
            if self.browser:
                self.browser.close()
            if self.playwright:
                self.playwright.stop()
            
            logger.info("Browser stopped")
            
        except Exception as e:
            logger.error(f"Error stopping browser: {e}")
    
    async def stop_browser(self) -> None:
        """Stop browser and cleanup resources (async wrapper)."""
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(self.executor, self._stop_browser_sync)
        # Shutdown executor after browser is stopped
        if self.executor:
            self.executor.shutdown(wait=False)
            self.executor = None
    
    def _take_screenshot_sync(self) -> str:
        """
        Take screenshot of current page (sync version).
        
        Returns:
            Base64-encoded screenshot
        """
        if not self.page:
            raise RuntimeError("Browser not started")
        
        try:
            # CRITICAL FIX: Wait for page to stabilize before taking screenshot
            # This prevents differences caused by:
            # - Animations still running
            # - Images still loading
            # - Font rendering not settled
            # - Dynamic content updating
            
            # Wait for network to be idle (no ongoing requests)
            try:
                self.page.wait_for_load_state('networkidle', timeout=5000)
            except:
                # Fallback: just wait a bit if networkidle timeout
                import time
                time.sleep(0.5)
            
            # Additional wait for any animations/transitions to complete naturally
            import time
            time.sleep(0.5)
            
            # Take screenshot with consistent settings
            # FIX: Do NOT use animations='disabled' here. That option force-completes
            # all CSS transitions (firing transitionend events), which causes MUI Dialog's
            # focus trap to activate abruptly. This triggers a focus/blur cycle on
            # auto-focused form inputs, causing "Required field" validation errors on
            # empty required fields. The time.sleep() above already waits for animations
            # to settle naturally, matching manual interaction behavior.
            screenshot_bytes = self.page.screenshot(
                full_page=False,
                type='png'  # Ensure consistent format
            )
            screenshot_base64 = base64.b64encode(screenshot_bytes).decode('utf-8')
            return screenshot_base64
            
        except Exception as e:
            logger.error(f"Failed to take screenshot: {e}")
            raise
    
    async def take_screenshot(self) -> str:
        """
        Take screenshot of current page (async wrapper).
        
        Returns:
            Base64-encoded screenshot
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(self.executor, self._take_screenshot_sync)
    
    def get_page(self) -> Page:
        """Get current page instance."""
        if not self.page:
            raise RuntimeError("Browser not started")
        return self.page
    
    def _execute_action_sync(self, action_name: str, **kwargs) -> ActionResult:
        """
        Execute an action by name (sync version).
        
        Args:
            action_name: Name of action (e.g., "goto", "click")
            **kwargs: Action-specific parameters
            
        Returns:
            ActionResult
        """
        if not self.page:
            raise RuntimeError("Browser not started")
        
        # Create action
        action = self.action_factory.create_action(action_name)
        
        if not action:
            return ActionResult.failure_result(
                message=f"Unknown action: {action_name}"
            )
        
        # Execute action synchronously (actions use sync playwright API)
        try:
            result = action.execute(self.page, **kwargs)
            
            # CRITICAL: Update self.page after tab-switching actions
            # Without this, subsequent actions would execute on the old tab!
            if result.success and self.context:
                tab_switching_actions = {'click_new_tab', 'switch_tab', 'wait_for_new_tab', 'new_tab'}
                
                if action_name in tab_switching_actions:
                    pages = self.context.pages
                    
                    if action_name in ('click_new_tab', 'wait_for_new_tab'):
                        # These actions return new_tab_index in result.data
                        new_tab_index = result.data.get('new_tab_index') if result.data else None
                        if new_tab_index is not None and 0 <= new_tab_index < len(pages):
                            self.page = pages[new_tab_index]
                            logger.info(f"Driver page updated to tab {new_tab_index}: {self.page.url}")
                    
                    elif action_name == 'switch_tab':
                        # switch_tab returns tab_index in result.data
                        tab_index = result.data.get('tab_index') if result.data else None
                        if tab_index is not None and 0 <= tab_index < len(pages):
                            self.page = pages[tab_index]
                            logger.info(f"Driver page updated to tab {tab_index}: {self.page.url}")
                    
                    elif action_name == 'new_tab':
                        # new_tab creates a new page, switch to it
                        if len(pages) > 0:
                            self.page = pages[-1]  # Newest page
                            logger.info(f"Driver page updated to new tab: {self.page.url}")
            
            return result
                
        except Exception as e:
            logger.error(f"Action {action_name} failed: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return ActionResult.failure_result(
                message=f"Action {action_name} failed: {str(e)}"
            )
    
    async def execute_action(self, action_name: str, **kwargs) -> ActionResult:
        """
        Execute an action by name (async wrapper).
        
        Args:
            action_name: Name of action (e.g., "goto", "click")
            **kwargs: Action-specific parameters
            
        Returns:
            ActionResult
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(self.executor, lambda: self._execute_action_sync(action_name, **kwargs))
    
    def _setup_console_listener(self) -> None:
        """Set up listener for browser console messages."""
        if not self.page:
            return
        
        def on_console(msg: ConsoleMessage):
            """Handle console message."""
            try:
                # Get log level
                log_type = msg.type
                
                # Map Playwright types to standard log levels
                level_map = {
                    "error": "error",
                    "warning": "warning",
                    "warn": "warning",
                    "info": "info",
                    "log": "info",
                    "debug": "debug"
                }
                level = level_map.get(log_type, "info")
                
                # Get message text and sanitize control characters
                text = msg.text
                # Replace problematic control characters but keep newlines/tabs readable
                text = text.replace('\r\n', '\\n').replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')
                # Remove other control characters
                text = ''.join(char if ord(char) >= 32 or char in '\n\r\t' else f'\\x{ord(char):02x}' for char in text)
                
                # Get location info if available
                location = msg.location
                
                log_entry = {
                    "level": level,
                    "message": text,
                    "timestamp": datetime.now(UTC).isoformat(),
                    "type": log_type,
                    "source": "browser_console"
                }
                
                # Add location info if available
                if location:
                    # Sanitize URL as well
                    url = location.get("url", "")
                    if url:
                        # Remove control characters from URL
                        url = ''.join(char if ord(char) >= 32 else '' for char in url)
                    log_entry["url"] = url
                    log_entry["line"] = location.get("lineNumber", 0)
                    log_entry["column"] = location.get("columnNumber", 0)
                
                self.console_logs.append(log_entry)
                
                # Also log to Python logger for real-time monitoring
                if level == "error":
                    logger.error(f"Browser Console: {text}")
                elif level == "warning":
                    logger.warning(f"🟡 Browser Console: {text}")
                else:
                    logger.debug(f"Browser Console: {text}")
                    
            except Exception as e:
                logger.error(f"Failed to capture console log: {e}")
        
        self.page.on("console", on_console)
        logger.info("Console log listener activated")
    
    def _setup_network_listener(self) -> None:
        """Set up listener for network requests and responses."""
        if not self.page:
            return
        
        def on_request(request):
            """Handle network request."""
            try:
                request_data = {
                    "timestamp": datetime.now(UTC).isoformat(),
                    "method": request.method,
                    "url": request.url,
                    "resource_type": request.resource_type,
                    "headers": dict(request.headers),
                    "post_data": request.post_data if request.post_data else None
                }
                
                # Store with request object as key for matching with response
                if not hasattr(request, '_captured_data'):
                    request._captured_data = request_data
                    
            except Exception as e:
                logger.error(f"Failed to capture request: {e}")
        
        def on_response(response):
            """Handle network response."""
            try:
                request = response.request
                request_data = getattr(request, '_captured_data', None)
                
                if request_data:
                    # Create combined request/response entry
                    network_entry = {
                        "request": request_data,
                        "response": {
                            "status": response.status,
                            "status_text": response.status_text,
                            "ok": response.ok,
                            "headers": dict(response.headers),
                            "url": response.url,
                            "timestamp": datetime.utcnow().isoformat()
                        }
                    }
                    
                    self.network_requests.append(network_entry)
                    
                    # Log failed requests
                    if response.status >= 400:
                        logger.warning(f"Network {response.status}: {request_data['method']} {request_data['url']}")
                        
            except Exception as e:
                logger.error(f"Failed to capture response: {e}")
        
        self.page.on("request", on_request)
        self.page.on("response", on_response)
        logger.info("Network listener activated")
    
    def get_console_logs(self) -> List[Dict[str, Any]]:
        """
        Get all collected console logs.
        
        Returns:
            List of console log entries
        """
        return self.console_logs.copy()
    
    def get_network_requests(self) -> List[Dict[str, Any]]:
        """
        Get all collected network requests.
        
        Returns:
            List of network request/response pairs
        """
        return self.network_requests.copy()
    
    def clear_console_logs(self) -> None:
        """Clear collected console logs."""
        self.console_logs.clear()
        logger.info("Console logs cleared")
    
    def clear_network_requests(self) -> None:
        """Clear collected network requests."""
        self.network_requests.clear()
        logger.info("Network requests cleared")
    
    def _capture_page_source_sync(self) -> Optional[str]:
        """
        Capture current page HTML source (sync version).
        
        Returns:
            HTML source code as string
        """
        if not self.page:
            logger.warning("Cannot capture page source: browser not started")
            return None
        
        try:
            page_source = self.page.content()
            self.page_source = page_source
            logger.info(f"Captured page source ({len(page_source)} characters)")
            return page_source
        except Exception as e:
            logger.error(f"Failed to capture page source: {e}")
            return None
    
    async def capture_page_source(self) -> Optional[str]:
        """
        Capture current page HTML source (async wrapper).
        
        Returns:
            HTML source code as string
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(self.executor, self._capture_page_source_sync)
    
    def _capture_browser_state_sync(self) -> Optional[Dict[str, Any]]:
        """
        Capture current browser state (sync version) - cookies, localStorage, sessionStorage, etc.
        
        Returns:
            Dictionary with browser state information
        """
        if not self.page:
            logger.warning("Cannot capture browser state: browser not started")
            return None
        
        try:
            # Get cookies
            cookies = self.context.cookies() if self.context else []
            
            # Get localStorage (may fail on about:blank / opaque origins after failed navigation)
            try:
                local_storage = self.page.evaluate("() => Object.assign({}, window.localStorage)")
            except Exception as ls_err:
                logger.debug("localStorage not readable (restricted document): %s", ls_err)
                local_storage = {}
            
            # Get sessionStorage
            try:
                session_storage = self.page.evaluate("() => Object.assign({}, window.sessionStorage)")
            except Exception as ss_err:
                logger.debug("sessionStorage not readable (restricted document): %s", ss_err)
                session_storage = {}
            
            # Get current URL
            current_url = self.page.url
            
            # Get viewport size
            viewport = self.page.viewport_size
            
            # Get user agent
            user_agent = self.page.evaluate("() => navigator.userAgent")
            
            browser_state = {
                "url": current_url,
                "viewport": viewport,
                "cookies": [
                    {
                        "name": cookie.get("name"),
                        "value": cookie.get("value"),
                        "domain": cookie.get("domain"),
                        "path": cookie.get("path"),
                        "expires": cookie.get("expires"),
                        "httpOnly": cookie.get("httpOnly"),
                        "secure": cookie.get("secure"),
                        "sameSite": cookie.get("sameSite")
                    }
                    for cookie in cookies
                ],
                "localStorage": local_storage,
                "sessionStorage": session_storage,
                "userAgent": user_agent,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            self.browser_state = browser_state
            logger.info(f"Captured browser state with {len(cookies)} cookies, {len(local_storage)} localStorage items")
            return browser_state
            
        except Exception as e:
            logger.error(f"Failed to capture browser state: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return None
    
    async def capture_browser_state(self) -> Optional[Dict[str, Any]]:
        """
        Capture current browser state (async wrapper) - cookies, localStorage, sessionStorage, etc.
        
        Returns:
            Dictionary with browser state information
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(self.executor, self._capture_browser_state_sync)
    
    def get_page_source(self) -> Optional[str]:
        """Get last captured page source."""
        return self.page_source
    
    def get_browser_state(self) -> Optional[Dict[str, Any]]:
        """Get last captured browser state."""
        return self.browser_state
    
    def _scrape_page_sync(self) -> Dict[str, Any]:
        """
        Scrape page elements (sync version).
        
        Returns:
            Dictionary with page elements
        """
        if not self.page:
            raise RuntimeError("Browser not started")
        
        return self.dom_scraper.scrape_page(self.page)
    
    async def scrape_page_elements(self) -> Dict[str, Any]:
        """
        Scrape all interactive elements from the current page.
        
        Returns:
            Dictionary with categorized page elements
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(self.executor, self._scrape_page_sync)
    
    async def __aenter__(self):
        """Async context manager entry."""
        await self.start_browser()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.stop_browser()

