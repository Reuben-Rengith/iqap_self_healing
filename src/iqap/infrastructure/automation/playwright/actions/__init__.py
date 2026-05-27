"""Playwright Actions - All browser automation actions"""

# Navigation
from .navigation_actions import GotoAction, ReloadAction, BackAction, ForwardAction

# Click/Mouse
from .click_actions import ClickAction, ClickIfPresentAction, DoubleClickAction, RightClickAction, HoverAction, DragAndDropAction, ClickMultiselectDropdownAction, ClickMultiselectCheckboxAction

# Input
from .input_actions import TypeAction, ClearAction, PressKeyAction, PressKeyComboAction, PasteAction

# Wait
from .wait_actions import WaitAction, WaitTimeAction, WaitForTextAction, WaitForUrlAction, WaitForPageLoadAction

# Assertions
from .assertion_actions import AssertAction, AssertTextAction, AssertUrlAction, AssertAttributeAction

# Forms
from .form_actions import SubmitFormAction, SelectAction, UploadFileAction, DownloadFileAction

# Scroll & Extract
from .scroll_extract_actions import ScrollAction, ScrollByAction, ScrollElementByAction, GetTextAction, GetAttributeAction

# Tabs & Scripts
from .tab_script_actions import (
    NewTabAction, CloseTabAction, SwitchTabAction,
    ClickNewTabAction, WaitForNewTabAction,
    ExecuteScriptAction, SetViewportAction
)

# Canvas & GoJS (for canvas-based applications)
from .canvas_actions import (
    CanvasClickAction, CanvasDragAction,
    GoJSDetectAction, GoJSClickNodeAction, GoJSSelectNodeAction, GoJSGetNodesAction,
    GoJSClearSelectionAction,
    CanvasLibraryDetectAction, GoJSDragAndDropAction, GoJSScrollPaletteAction,
    GoJSScrollCanvasAction
)


__all__ = [
    # Navigation (4)
    "GotoAction",
    "ReloadAction",
    "BackAction",
    "ForwardAction",
    # Click/Mouse (8)
    "ClickAction",
    "ClickIfPresentAction",
    "DoubleClickAction",
    "RightClickAction",
    "HoverAction",
    "DragAndDropAction",
    "ClickMultiselectDropdownAction",
    "ClickMultiselectCheckboxAction",
    # Input (4)
    "TypeAction",
    "ClearAction",
    "PressKeyAction",
    "PressKeyComboAction",
    "PasteAction",
    # Wait (4)
    "WaitAction",
    "WaitTimeAction",
    "WaitForTextAction",
    "WaitForUrlAction",
    "WaitForPageLoadAction",
    # Assertions (4)
    "AssertAction",
    "AssertTextAction",
    "AssertUrlAction",
    "AssertAttributeAction",
    # Forms (4)
    "SubmitFormAction",
    "SelectAction",
    "UploadFileAction",
    "DownloadFileAction",
    # Scroll & Extract (5)
    "ScrollAction",
    "ScrollByAction",
    "ScrollElementByAction",
    "GetTextAction",
    "GetAttributeAction",
    # Tabs & Scripts (7)
    "NewTabAction",
    "CloseTabAction",
    "SwitchTabAction",
    "ClickNewTabAction",
    "WaitForNewTabAction",
    "ExecuteScriptAction",
    "SetViewportAction",
    # Canvas & GoJS (9)
    "CanvasClickAction",
    "CanvasDragAction",
    "GoJSDetectAction",
    "GoJSClickNodeAction",
    "GoJSSelectNodeAction",
    "GoJSGetNodesAction",
    "GoJSClearSelectionAction",
    "CanvasLibraryDetectAction",
    "GoJSDragAndDropAction",
    "GoJSScrollPaletteAction",
    "GoJSScrollCanvasAction",
]

# Total: 51 actions ✅
