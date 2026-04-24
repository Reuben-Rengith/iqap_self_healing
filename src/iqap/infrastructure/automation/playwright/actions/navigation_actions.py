"""
Navigation Actions

Browser navigation actions: goto, reload, back, forward.
Each action is a separate class following the Command pattern.
"""
import time
import logging
from typing import Any, Optional
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)


class GotoAction(IBrowserAction):
    """
    Navigate to a URL.
    
    Example:
        action = GotoAction()
        result = await action.execute(page, url="https://example.com")
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'url' not in kwargs:
            raise ValueError("GotoAction requires 'url' parameter")
        
        url = kwargs['url']
        if not url or not isinstance(url, str):
            raise ValueError("url must be a non-empty string")
        
        if not url.startswith(('http://', 'https://')):
            raise ValueError("url must start with http:// or https://")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        """Navigate to URL."""
        self.validate_parameters(**kwargs)
        
        url = kwargs['url']
        timeout = kwargs.get('timeout', 30000)
        
        start_time = time.time()
        
        try:
            logger.info(f"Navigating to: {url}")
            page.goto(url, timeout=timeout, wait_until="domcontentloaded")
            
            # Wait a bit for page to stabilize (but don't fail if networkidle times out)
            try:
                page.wait_for_load_state("networkidle", timeout=10000)
            except Exception as e:
                # Page loaded but networkidle didn't complete - that's OK
                logger.debug(f"   networkidle didn't complete, continuing: {str(e)[:50]}")
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Successfully navigated to {url} ({execution_time_ms}ms)")
            
            return ActionResult.success_result(
                message=f"Navigated to {url}",
                data={"url": page.url, "title": page.title()},
                execution_time_ms=execution_time_ms
            )
            
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            error_msg = f"Failed to navigate to {url}: {str(e)}"
            logger.error(f"{error_msg}")
            
            return ActionResult.failure_result(
                message=error_msg,
                data={"url": url, "error": str(e)},
                execution_time_ms=execution_time_ms
            )


class ReloadAction(IBrowserAction):
    """
    Reload the current page.
    
    Example:
        action = ReloadAction()
        result = await action.execute(page)
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        # No parameters required for reload
        pass
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        """Reload current page."""
        start_time = time.time()
        
        try:
            current_url = page.url
            logger.info(f"Reloading page: {current_url}")
            
            page.reload(timeout=kwargs.get('timeout', 30000))
            page.wait_for_load_state("domcontentloaded")
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Page reloaded successfully ({execution_time_ms}ms)")
            
            return ActionResult.success_result(
                message="Page reloaded",
                data={"url": current_url},
                execution_time_ms=execution_time_ms
            )
            
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            error_msg = f"Failed to reload page: {str(e)}"
            logger.error(f"{error_msg}")
            
            return ActionResult.failure_result(
                message=error_msg,
                data={"error": str(e)},
                execution_time_ms=execution_time_ms
            )


class BackAction(IBrowserAction):
    """
    Navigate back in browser history.
    
    Example:
        action = BackAction()
        result = await action.execute(page)
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        # No parameters required
        pass
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        """Navigate back."""
        start_time = time.time()
        
        try:
            logger.info("Navigating back")
            
            page.go_back(timeout=kwargs.get('timeout', 30000))
            page.wait_for_load_state("domcontentloaded")
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            new_url = page.url
            
            logger.info(f"Navigated back to: {new_url} ({execution_time_ms}ms)")
            
            return ActionResult.success_result(
                message="Navigated back",
                data={"url": new_url},
                execution_time_ms=execution_time_ms
            )
            
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            error_msg = f"Failed to navigate back: {str(e)}"
            logger.error(f"{error_msg}")
            
            return ActionResult.failure_result(
                message=error_msg,
                data={"error": str(e)},
                execution_time_ms=execution_time_ms
            )


class ForwardAction(IBrowserAction):
    """
    Navigate forward in browser history.
    
    Example:
        action = ForwardAction()
        result = await action.execute(page)
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        # No parameters required
        pass
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        """Navigate forward."""
        start_time = time.time()
        
        try:
            logger.info("Navigating forward")
            
            page.go_forward(timeout=kwargs.get('timeout', 30000))
            page.wait_for_load_state("domcontentloaded")
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            new_url = page.url
            
            logger.info(f"Navigated forward to: {new_url} ({execution_time_ms}ms)")
            
            return ActionResult.success_result(
                message="Navigated forward",
                data={"url": new_url},
                execution_time_ms=execution_time_ms
            )
            
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            error_msg = f"Failed to navigate forward: {str(e)}"
            logger.error(f"{error_msg}")
            
            return ActionResult.failure_result(
                message=error_msg,
                data={"error": str(e)},
                execution_time_ms=execution_time_ms
            )

