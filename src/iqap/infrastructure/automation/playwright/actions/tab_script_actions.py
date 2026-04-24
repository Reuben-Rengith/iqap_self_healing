"""
Tab Management and Script Execution Actions

Browser tab management and JavaScript execution.
"""
import time
import logging
from typing import Any, Dict
from playwright.sync_api import Page, BrowserContext

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)


# =============================================================================
# TAB MANAGEMENT ACTIONS
# =============================================================================

class NewTabAction(IBrowserAction):
    """Open a new browser tab."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        # url is optional
        pass
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        url = kwargs.get('url', 'about:blank')
        start_time = time.time()
        
        try:
            logger.info(f" Opening new tab: {url}")
            context: BrowserContext = page.context
            new_page = context.new_page()
            
            if url and url != 'about:blank':
                new_page.goto(url)
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"New tab opened ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Opened new tab",
                data={"url": url, "pages_count": len(context.pages)},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to open new tab: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class CloseTabAction(IBrowserAction):
    """Close the current tab."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        pass
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        start_time = time.time()
        
        try:
            logger.info("Closing current tab")
            context: BrowserContext = page.context
            pages_count_before = len(context.pages)
            
            page.close()
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Tab closed ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message="Closed tab",
                data={"pages_count": pages_count_before - 1},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to close tab: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class SwitchTabAction(IBrowserAction):
    """Switch to different tab by index."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'tab_index' not in kwargs:
            raise ValueError("SwitchTabAction requires 'tab_index' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        tab_index = int(kwargs['tab_index'])
        start_time = time.time()
        
        try:
            logger.info(f"Switching to tab {tab_index}")
            context: BrowserContext = page.context
            pages = context.pages
            
            if tab_index < 0 or tab_index >= len(pages):
                raise ValueError(f"Invalid tab index {tab_index}. Total tabs: {len(pages)}")
            
            target_page = pages[tab_index]
            target_page.bring_to_front()
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Switched to tab {tab_index} ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Switched to tab {tab_index}",
                data={"tab_index": tab_index, "url": target_page.url},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to switch tab: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class ClickNewTabAction(IBrowserAction):
    """Click on an element that opens a new tab/popup and switch to it.
    
    This action properly captures the new tab using Playwright's expect_page()
    and automatically switches focus to the new tab.
    
    Use this when clicking on:
    - Links with target="_blank"
    - Buttons that open popups/new windows
    - Any element that triggers a new tab to open
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("ClickNewTabAction requires 'selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        timeout = kwargs.get('timeout', 30000)
        start_time = time.time()
        
        try:
            logger.info(f"Clicking '{selector}' and waiting for new tab...")
            context: BrowserContext = page.context
            pages_before = len(context.pages)
            
            # Use expect_page() to capture the new tab that opens
            with context.expect_page(timeout=timeout) as new_page_info:
                page.click(selector, timeout=timeout)
            
            # Get the new page
            new_page = new_page_info.value
            
            # Wait for the new page to load - use multiple load states for reliability
            # 1. First wait for DOM to be ready
            new_page.wait_for_load_state("domcontentloaded", timeout=timeout)
            
            # 2. Then wait for network to be idle (all resources loaded)
            try:
                new_page.wait_for_load_state("networkidle", timeout=10000)
                logger.info("   Network idle - page fully loaded")
            except Exception as network_wait_error:
                # networkidle can timeout on pages with persistent connections
                logger.debug(f"   Network idle wait: {network_wait_error}")
            
            # 3. Extra wait for JavaScript frameworks to render (React, Angular, Vue)
            new_page.wait_for_timeout(2000)  # 2 seconds for JS to render
            logger.info("   Additional wait completed for JS rendering")
            
            # Bring the new page to front
            new_page.bring_to_front()
            
            pages_after = len(context.pages)
            new_tab_index = pages_after - 1
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Clicked and switched to new tab (index {new_tab_index}, url: {new_page.url}) ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Clicked {selector} and switched to new tab",
                data={
                    "selector": selector,
                    "new_tab_index": new_tab_index,
                    "new_tab_url": new_page.url,
                    "total_tabs": pages_after
                },
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            error_msg = str(e)
            
            # Provide helpful hints
            if "Timeout" in error_msg:
                error_msg += "\nHint: The element may not open a new tab. Try using regular 'click' action instead."
            
            logger.error(f"Failed to click and open new tab: {error_msg}")
            return ActionResult.failure_result(
                message=f"Failed to click {selector} and open new tab: {error_msg}",
                execution_time_ms=execution_time_ms
            )


class WaitForNewTabAction(IBrowserAction):
    """Wait for a new tab to be opened (e.g., after a previous click) and switch to it.
    
    Use this when a click action has already been performed and you need to 
    wait for and switch to the newly opened tab.
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        pass
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        timeout = kwargs.get('timeout', 10000)
        start_time = time.time()
        
        try:
            logger.info(f"Waiting for new tab to open...")
            context: BrowserContext = page.context
            pages_before = len(context.pages)
            
            # Wait for a new page to appear
            end_time = time.time() + (timeout / 1000)
            new_page = None
            
            while time.time() < end_time:
                current_pages = context.pages
                if len(current_pages) > pages_before:
                    # Found a new page
                    new_page = current_pages[-1]  # Get the newest page
                    break
                time.sleep(0.1)  # Small delay between checks
            
            if new_page is None:
                raise TimeoutError(f"No new tab opened within {timeout}ms")
            
            # Wait for the new page to load
            new_page.wait_for_load_state("domcontentloaded", timeout=timeout)
            
            # Bring the new page to front
            new_page.bring_to_front()
            
            new_tab_index = len(context.pages) - 1
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Found and switched to new tab (index {new_tab_index}, url: {new_page.url}) ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Switched to new tab",
                data={
                    "new_tab_index": new_tab_index,
                    "new_tab_url": new_page.url,
                    "total_tabs": len(context.pages)
                },
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.error(f"Failed to wait for new tab: {str(e)}")
            return ActionResult.failure_result(
                message=f"Failed to wait for new tab: {str(e)}",
                execution_time_ms=execution_time_ms
            )


# =============================================================================
# SCRIPT EXECUTION ACTIONS
# =============================================================================

class ExecuteScriptAction(IBrowserAction):
    """Execute custom JavaScript code."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'script' not in kwargs:
            raise ValueError("ExecuteScriptAction requires 'script' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        script = kwargs['script']
        start_time = time.time()
        
        try:
            logger.info(f"Executing script: {script[:50]}...")
            result = page.evaluate(script)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Script executed ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message="Script executed",
                data={"script": script[:100], "result": str(result)[:200]},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to execute script: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class SetViewportAction(IBrowserAction):
    """Set browser viewport size."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        # width and height are optional (will use defaults)
        pass
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        width = kwargs.get('width', 1280)
        height = kwargs.get('height', 720)
        start_time = time.time()
        
        try:
            logger.info(f"Setting viewport: {width}x{height}")
            page.set_viewport_size({"width": width, "height": height})
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Viewport set ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Set viewport to {width}x{height}",
                data={"width": width, "height": height},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to set viewport: {str(e)}",
                execution_time_ms=execution_time_ms
            )

