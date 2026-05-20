"""
Action Factory

Creates action instances dynamically based on action name.
This is the Factory pattern in action!
"""
import logging
from typing import Dict, Type, Optional

from ..interfaces import IBrowserAction
from .actions import *  # Import all actions


logger = logging.getLogger(__name__)


class PlaywrightActionFactory:
    """
    Factory for creating Playwright actions.
    
    Maps action names (from test steps) to action classes.
    
    Example:
        factory = PlaywrightActionFactory()
        action = factory.create_action("goto")
        result = await action.execute(page, url="https://example.com")
    """
    
    def __init__(self):
        """Initialize action registry."""
        self._action_registry: Dict[str, Type[IBrowserAction]] = {
            # Navigation
            "goto": GotoAction,
            "reload": ReloadAction,
            "back": BackAction,
            "forward": ForwardAction,
            
            # Click/Mouse
            "click": ClickAction,
            "click_if_present": ClickIfPresentAction,  # Optional click that doesn't fail if element missing
            "click_multiselect_dropdown": ClickMultiselectDropdownAction,  # Click multiselect dropdown by label
            "click_multiselect_checkbox": ClickMultiselectCheckboxAction,  # Click multiselect checkbox with verification
            "double_click": DoubleClickAction,
            "right_click": RightClickAction,
            "hover": HoverAction,
            "drag_and_drop": DragAndDropAction,
            
            # Input
            "type": TypeAction,
            "clear": ClearAction,
            "press_key": PressKeyAction,
            "press_key_combination": PressKeyComboAction,
            "paste": PasteAction,
            
            # Wait
            "wait": WaitAction,
            "wait_time": WaitTimeAction,
            "wait_for_text": WaitForTextAction,
            "wait_for_url": WaitForUrlAction,
            "wait_for_page_load": WaitForPageLoadAction,  # Wait for page to fully load
            
            # Assertions
            "assert": AssertAction,
            "verify": AssertAction,  # Alias for assert - LLM sometimes generates "verify" instead of "assert"
            "assert_text": AssertTextAction,
            "assert_url": AssertUrlAction,
            "assert_attribute": AssertAttributeAction,
            
            # Forms
            "submit_form": SubmitFormAction,
            "select": SelectAction,
            "upload_file": UploadFileAction,
            "download_file": DownloadFileAction,
            
            # Scroll
            "scroll": ScrollAction,
            "scroll_by": ScrollByAction,
            "scroll_element_by": ScrollElementByAction,
            
            # Extract
            "get_text": GetTextAction,
            "get_attribute": GetAttributeAction,
            
            # Tabs
            "new_tab": NewTabAction,
            "close_tab": CloseTabAction,
            "switch_tab": SwitchTabAction,
            "click_new_tab": ClickNewTabAction,
            "wait_for_new_tab": WaitForNewTabAction,
            
            # Scripts
            "execute_script": ExecuteScriptAction,
            "set_viewport": SetViewportAction,
            
            # Canvas & GoJS (for canvas-based applications like diagrams)
            "canvas_click": CanvasClickAction,
            "canvas_drag": CanvasDragAction,
            "gojs_detect": GoJSDetectAction,
            "gojs_click": GoJSClickNodeAction,
            "gojs_select": GoJSSelectNodeAction,
            "gojs_get_nodes": GoJSGetNodesAction,
            "gojs_clear_selection": GoJSClearSelectionAction,
            "canvas_detect": CanvasLibraryDetectAction,
            "gojs_drag": GoJSDragAndDropAction,
            "gojs_scroll_palette": GoJSScrollPaletteAction,
            "gojs_scroll_canvas": GoJSScrollCanvasAction,
        }
        
        logger.info(f"Action factory initialized with {len(self._action_registry)} actions")
    
    def create_action(self, action_name: str) -> Optional[IBrowserAction]:
        """
        Create action instance by name.
        
        Args:
            action_name: Name of the action (e.g., "goto", "click")
            
        Returns:
            Action instance or None if action not found
        """
        action_class = self._action_registry.get(action_name.lower())
        
        if action_class:
            return action_class()
        else:
            logger.warning(f"Unknown action: {action_name}")
            return None
    
    def get_supported_actions(self) -> list[str]:
        """Get list of all supported action names."""
        return list(self._action_registry.keys())
    
    def is_action_supported(self, action_name: str) -> bool:
        """Check if action is supported."""
        return action_name.lower() in self._action_registry

