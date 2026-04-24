from langgraph.graph import StateGraph, START, END
from langgraph.graph.state import CompiledStateGraph
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from typing import Optional
from app.agents.base_agent.base_agent import BaseAgent
from app.agents.coordinator.prompts import (
    user_input_analysis,
    formulate_queries,
)
from app.agents.coordinator.state import CoordinatorState, FormulatedQueries


class CoordinatorAgent(BaseAgent):
    """
    CoordinatorAgent routes user input through the following flow:
    1. Determine input type (new user input or validation feedback)
    2. Analyze input
    3. Ask clarifying questions if needed
    4. Formulate queries
    5. Route to specific agents
    """

    def __init__(self, config: dict, checkpointer: Optional[MemorySaver] = None):
        super().__init__(config)
        self.checkpointer = checkpointer

    @property
    def name(self):
        return "CoordinatorAgent"

    @property
    def description(self):
        return (
            "Routes user input: checks input type, analyzes, asks clarifying questions, "
            "formulates queries, and routes to agents."
        )

    @property
    def input_schema(self):
        return StateGraph

    @property
    def output_schema(self):
        return StateGraph

    def build_agent(self) -> CompiledStateGraph:
        builder = StateGraph(CoordinatorState)

        # Nodes
        builder.add_node(
            "input_type",
            self._input_type,
            destinations=("analyze_input", "formulate_queries"),
        )
        builder.add_node(
            "analyze_input",
            self._analyze_input,
            destinations=("formulate_queries",),
        )
        builder.add_node(
            "formulate_queries", self._formulate_queries, destinations=("route_agents",)
        )
        builder.add_node("route_agents", self._route_agents, destinations=(END,))

        # Edges
        builder.add_edge(START, "input_type")
        builder.add_edge("input_type", "analyze_input")
        builder.add_edge("input_type", "formulate_queries")
        builder.add_edge("analyze_input", "formulate_queries")
        builder.add_edge("formulate_queries", "route_agents")
        builder.add_edge("route_agents", END)

        return builder.compile(checkpointer=self.checkpointer)

    def _input_type(self, state: CoordinatorState, config) -> Command:
        """
        Decide if input is new user input or validation feedback.
        """
        input_type = state.get("input_type")
        if input_type == "feedback":
            return Command(goto="formulate_queries")
        return Command(goto="analyze_input")

    def _analyze_input(self, state: CoordinatorState, config) -> Command:
        """
        Analyze user input and decide if clarification is needed.
        """
        analyse_input_prompt = user_input_analysis.format(
            target_application=state.get("target_url", ""),
        )

        llm = self._default_llm

        response = llm.invoke(
            input=[
                {"role": "system", "content": analyse_input_prompt},
                {"role": "user", "content": state.get("user_query", "")},
            ]
        )
        if response.content.strip().upper() == "NO_CLARIFICATION_NEEDED":
            return Command(goto="formulate_queries")
        else:
            print(response)
            pass
            # Call the websocket to send query to user for clarification

    def _formulate_queries(self, state: CoordinatorState, config) -> Command:
        """
        Formulate one or more queries based on input/feedback.
        """
        llm = self._default_llm
        response = llm.invoke(
            input=[
                {"role": "system", "content": formulate_queries},
                {"role": "user", "content": state.get("user_query", "")},
            ]
        )
        # Here you would split/prepare queries for agents
        state["formulated_queries"] = str(response.content)
        return Command(update=state, goto="route_agents")

    def _route_agents(self, state: CoordinatorState, config) -> Command:
        """
        Route queries to specific agents/tools.
        """
        # Here you would actually call/route to agents
        # for now we will call dom agent
        return Command(goto=END)
