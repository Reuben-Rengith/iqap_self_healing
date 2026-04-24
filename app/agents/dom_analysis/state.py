from typing import List, Literal, Optional
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

from app.agents.coordinator.state import FormulatedQueries


class DomAnalysisState(TypedDict):
    user_query: str
    target_url: str
    formulated_queries: FormulatedQueries
    page_elements: Optional[str]
    generated_tests: Optional[str]
    suggested_improvements: Optional[str]
