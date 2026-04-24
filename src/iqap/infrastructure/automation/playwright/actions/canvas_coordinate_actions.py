"""
Canvas Coordinate-Based Actions

Actions for interacting with HTML5 Canvas elements using x,y coordinates.

Canvas elements render pixels, not DOM elements, so standard selectors don't work.
These actions provide coordinate-based approaches for clicking and dragging.
"""
import time
import logging
from typing import Any
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)


class CanvasClickAction(IBrowserAction):
    """
    Click at specific x,y coordinates on a canvas element or the page.
    
    Use this when you know the exact pixel coordinates of an element
    rendered on a canvas.
    
    Parameters:
        x: X coordinate (horizontal position from left)
        y: Y coordinate (vertical position from top)
        canvas_selector: Optional CSS selector for the canvas element
                        If not provided, clicks at page coordinates
    
    Example:
        action.execute(page, x=150, y=100, canvas_selector="canvas#diagram")
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'x' not in kwargs or 'y' not in kwargs:
            raise ValueError("CanvasClickAction requires 'x' and 'y' coordinates")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        x = int(kwargs['x'])
        y = int(kwargs['y'])
        canvas_selector = kwargs.get('canvas_selector', None)
        click_type = kwargs.get('click_type', 'single')  # single, double, right
        start_time = time.time()
        
        try:
            if canvas_selector:
                logger.info(f"Canvas click at ({x}, {y}) on '{canvas_selector}'")
                
                # Get canvas element's bounding box
                canvas = page.locator(canvas_selector)
                box = canvas.bounding_box()
                
                if not box:
                    return ActionResult.failure_result(
                        message=f"Canvas element '{canvas_selector}' not found or not visible",
                        execution_time_ms=int((time.time() - start_time) * 1000)
                    )
                
                # Calculate absolute page coordinates
                abs_x = box['x'] + x
                abs_y = box['y'] + y
                
                logger.debug(f"   Canvas bounds: {box}")
                logger.debug(f"   Absolute coords: ({abs_x}, {abs_y})")
            else:
                logger.info(f"Page click at ({x}, {y})")
                abs_x = x
                abs_y = y
            
            # Perform the click based on type
            if click_type == 'double':
                page.mouse.dblclick(abs_x, abs_y)
                click_desc = "Double-clicked"
            elif click_type == 'right':
                page.mouse.click(abs_x, abs_y, button='right')
                click_desc = "Right-clicked"
            else:
                page.mouse.click(abs_x, abs_y)
                click_desc = "Clicked"
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"{click_desc} at ({x}, {y}) ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"{click_desc} at coordinates ({x}, {y})",
                data={
                    "x": x, "y": y,
                    "absolute_x": abs_x, "absolute_y": abs_y,
                    "canvas_selector": canvas_selector
                },
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to click at ({x}, {y}): {str(e)}",
                execution_time_ms=execution_time_ms
            )


class CanvasDragAction(IBrowserAction):
    """
    Drag from one point to another on a canvas.
    
    Parameters:
        start_x, start_y: Starting coordinates
        end_x, end_y: Ending coordinates
        canvas_selector: Optional CSS selector for the canvas element
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        required = ['start_x', 'start_y', 'end_x', 'end_y']
        for param in required:
            if param not in kwargs:
                raise ValueError(f"CanvasDragAction requires '{param}' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        start_x = int(kwargs['start_x'])
        start_y = int(kwargs['start_y'])
        end_x = int(kwargs['end_x'])
        end_y = int(kwargs['end_y'])
        canvas_selector = kwargs.get('canvas_selector', None)
        start_time = time.time()
        
        try:
            offset_x = 0
            offset_y = 0
            
            if canvas_selector:
                logger.info(f"Canvas drag from ({start_x}, {start_y}) to ({end_x}, {end_y})")
                canvas = page.locator(canvas_selector)
                box = canvas.bounding_box()
                
                if box:
                    offset_x = box['x']
                    offset_y = box['y']
            else:
                logger.info(f"Page drag from ({start_x}, {start_y}) to ({end_x}, {end_y})")
            
            # Calculate absolute coordinates
            abs_start_x = offset_x + start_x
            abs_start_y = offset_y + start_y
            abs_end_x = offset_x + end_x
            abs_end_y = offset_y + end_y
            
            # Perform drag operation
            page.mouse.move(abs_start_x, abs_start_y)
            page.mouse.down()
            page.mouse.move(abs_end_x, abs_end_y, steps=10)  # Smooth drag
            page.mouse.up()
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Dragged successfully ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Dragged from ({start_x}, {start_y}) to ({end_x}, {end_y})",
                data={
                    "start": {"x": start_x, "y": start_y},
                    "end": {"x": end_x, "y": end_y}
                },
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to drag: {str(e)}",
                execution_time_ms=execution_time_ms
            )
