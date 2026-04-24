"""
Drag and Drop Action

Simple drag and drop action between two elements.
"""
import time
import logging
from typing import Any
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)


class DragAndDropAction(IBrowserAction):
    """Drag and drop action."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'source_selector' not in kwargs:
            raise ValueError("DragAndDropAction requires 'source_selector' parameter")
        if 'target_selector' not in kwargs:
            raise ValueError("DragAndDropAction requires 'target_selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        source = kwargs['source_selector']
        target = kwargs['target_selector']
        start_time = time.time()
        
        try:
            logger.info(f"Dragging {source} to {target}")
            page.drag_and_drop(source, target)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Drag and drop successful ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Dragged {source} to {target}",
                data={"source": source, "target": target},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to drag and drop: {str(e)}",
                execution_time_ms=execution_time_ms
            )
