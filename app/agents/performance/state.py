from typing import Dict, Any, List, Optional
from typing_extensions import TypedDict


class PerformanceState(TypedDict):
    """State for Performance Agent"""
    target_url: Optional[str]
    user_query: Optional[str]
    performance_context: Optional[str]
    baseline_metrics: Optional[Dict[str, Any]]
    load_tests: Optional[str]
    bottlenecks: Optional[List[Dict[str, Any]]]
    recommendations: Optional[str]
    performance_report: Optional[Dict[str, Any]]
    page_elements: Optional[str]
    formulated_queries: Optional[str]
