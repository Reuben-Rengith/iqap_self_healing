from langgraph.graph.message import add_messages
from langchain_core.messages import AnyMessage
from typing import Annotated, Dict, List, Literal, Optional
from pydantic import BaseModel, Field
from typing_extensions import TypedDict
import operator


class FormulatedQueries(BaseModel):
    queries: List[str] = Field([], description="List of formulated queries.")


class CoordinatorState(TypedDict):
    user_query: str
    input_type: Literal["user", "feedback"]
    target_url: str
    formulated_queries: str = None
