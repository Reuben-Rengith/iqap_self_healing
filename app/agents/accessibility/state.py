from typing import Dict, Any, List, Optional
from typing_extensions import TypedDict


class AccessibilityState(TypedDict):
    """State for Accessibility Agent"""
    target_url: Optional[str]
    user_query: Optional[str]
    accessibility_context: Optional[str]
    wcag_assessment: Optional[str]
    keyboard_navigation_results: Optional[Dict[str, Any]]
    screen_reader_results: Optional[Dict[str, Any]]
    visual_accessibility_results: Optional[Dict[str, Any]]
    accessibility_tests: Optional[str]
    accessibility_report: Optional[Dict[str, Any]]
    page_elements: Optional[str]
    formulated_queries: Optional[str]
