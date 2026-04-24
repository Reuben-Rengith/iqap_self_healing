"""
Click Actions - Re-export module for backward compatibility

This module re-exports all click action classes from their modular files.
The implementation has been split into focused modules for better maintainability:

- click_action_core.py: Main ClickAction class with intelligent features
- click_variant_actions.py: ClickIfPresent, DoubleClick, RightClick, Hover
- multiselect_click_actions.py: Multiselect checkbox and dropdown actions
- drag_drop_action.py: Drag and drop action

All imports from this file continue to work as before.
"""

# Main click action (largest class with many helper methods)
from .click_action_core import (
    ClickAction,
)

# Click variants (optional click, double-click, right-click, hover)
from .click_variant_actions import (
    ClickIfPresentAction,
    DoubleClickAction,
    RightClickAction,
    HoverAction,
)

# Multiselect component actions
from .multiselect_click_actions import (
    ClickMultiselectCheckboxAction,
    ClickMultiselectDropdownAction,
)

# Drag and drop
from .drag_drop_action import (
    DragAndDropAction,
)


__all__ = [
    # Main click action
    "ClickAction",
    # Click variants
    "ClickIfPresentAction",
    "DoubleClickAction",
    "RightClickAction",
    "HoverAction",
    # Multiselect actions
    "ClickMultiselectCheckboxAction",
    "ClickMultiselectDropdownAction",
    # Drag and drop
    "DragAndDropAction",
]
