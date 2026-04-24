from typing import Dict, Any, List, Optional
from typing_extensions import TypedDict


class SecurityState(TypedDict):
    """State for Security Agent"""
    target_url: Optional[str]
    user_query: Optional[str]
    security_context: Optional[str]
    vulnerability_assessment: Optional[str]
    security_tests: Optional[str]
    validation_results: Optional[List[Dict[str, Any]]]
    security_report: Optional[Dict[str, Any]]
    page_elements: Optional[str]
    formulated_queries: Optional[str]
