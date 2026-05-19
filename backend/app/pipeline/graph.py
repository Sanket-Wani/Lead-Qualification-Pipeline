from typing import TYPE_CHECKING, Any

from langgraph.graph import END, StateGraph

from app.pipeline.nodes.extract import extract_node
from app.pipeline.nodes.notify import notify_node
from app.pipeline.nodes.qualify import qualify_node
from app.pipeline.nodes.route import route_node
from app.pipeline.nodes.validate import validate_node
from app.pipeline.state import LeadState

if TYPE_CHECKING:
    from langgraph.graph.graph import CompiledGraph
else:
    CompiledGraph = Any


def build_pipeline() -> CompiledGraph:
    graph = StateGraph(LeadState)

    graph.add_node("validate", validate_node)
    graph.add_node("extract", extract_node)
    graph.add_node("qualify", qualify_node)
    graph.add_node("route", route_node)
    graph.add_node("notify", notify_node)

    graph.set_entry_point("validate")

    graph.add_conditional_edges("validate", lambda state: END if state["failed"] else "extract")
    graph.add_conditional_edges("extract", lambda state: END if state["failed"] else "qualify")
    graph.add_conditional_edges("qualify", lambda state: END if state["failed"] else "route")
    graph.add_edge("route", "notify")
    graph.add_edge("notify", END)

    return graph.compile()


pipeline = build_pipeline()
