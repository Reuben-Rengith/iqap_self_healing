"""
Canvas and GoJS Actions - Re-export module for backward compatibility

This module re-exports all canvas and GoJS action classes from their modular files.
The implementation has been split into focused modules for better maintainability:

- canvas_coordinate_actions.py: Basic coordinate-based canvas operations
- gojs_detection_actions.py: GoJS and canvas library detection
- gojs_node_actions.py: GoJS node interaction (click, select, get)
- gojs_drag_actions.py: GoJS drag and drop operations
- gojs_palette_actions.py: GoJS palette scrolling

All imports from this file continue to work as before.
"""

# Coordinate-based canvas actions
from .canvas_coordinate_actions import (
    CanvasClickAction,
    CanvasDragAction,
)

# GoJS and canvas library detection
from .gojs_detection_actions import (
    GoJSDetectAction,
    CanvasLibraryDetectAction,
)

# GoJS node actions (click, select, get)
from .gojs_node_actions import (
    GoJSClickNodeAction,
    GoJSSelectNodeAction,
    GoJSGetNodesAction,
    GoJSClearSelectionAction,
)

# GoJS drag and drop
from .gojs_drag_actions import (
    GoJSDragAndDropAction,
)

# GoJS palette & canvas scroll actions
from .gojs_palette_actions import (
    GoJSScrollPaletteAction,
    GoJSScrollCanvasAction,
)


__all__ = [
    # Coordinate-based canvas actions
    "CanvasClickAction",
    "CanvasDragAction",
    # Detection actions
    "GoJSDetectAction",
    "CanvasLibraryDetectAction",
    # Node actions
    "GoJSClickNodeAction",
    "GoJSSelectNodeAction",
    "GoJSGetNodesAction",
    "GoJSClearSelectionAction",
    # Drag and drop
    "GoJSDragAndDropAction",
    # Palette & canvas scroll actions
    "GoJSScrollPaletteAction",
    "GoJSScrollCanvasAction",
]
