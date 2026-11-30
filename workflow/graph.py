"""LangGraph workflow: Coordinator hub + four specialist agents (Approach C)."""
from __future__ import annotations

from typing import Optional

from langgraph.graph import END, START, StateGraph

from agents.communication_agent import CommunicationAgent
from agents.coordinator import CoordinatorAgent
from agents.location_agent import LocationAgent
from agents.privacy_agent import PrivacyAgent
from agents.safety_agent import SafetyAgent
from tools.simulation_tools import SimEnvironment, record_event
from workflow.state import EventType, SOSState

NODES = ["coordinator", "location", "privacy", "communication", "safety"]


def _snapshot(s: SOSState) -> dict:
    """LangGraph wants a dict of updates; we return every field of the updated state."""
    return {name: getattr(s, name) for name in SOSState.model_fields}


def _make_node(agent, node_name: str):
    def node(state: SOSState) -> dict:
        s = state.model_copy(deep=True)
        try:
            s = agent.run(s)
        except Exception as exc:  # error handling: never crash the graph
            s.error = f"{node_name}: {type(exc).__name__}: {exc}"
            record_event(s.event_logs, sim_time_s=s.sim_time_s, actor=node_name,
                         event_type=EventType.FAILURE, message=f"agent crashed: {s.error}")
        if node_name != "coordinator":
            s.last_agent = node_name
        s.node_trace.append(node_name)
        return _snapshot(s)
    return node


def route_from_coordinator(state: SOSState) -> str:
    """Conditional edge: the Coordinator wrote `next_agent`; None means the run is finished."""
    return state.next_agent if state.next_agent else END


def build_graph(env: SimEnvironment):
    g = StateGraph(SOSState)
    g.add_node("coordinator", _make_node(CoordinatorAgent(env), "coordinator"))
    g.add_node("location", _make_node(LocationAgent(env), "location"))
    g.add_node("privacy", _make_node(PrivacyAgent(env), "privacy"))
    g.add_node("communication", _make_node(CommunicationAgent(env), "communication"))
    g.add_node("safety", _make_node(SafetyAgent(env), "safety"))
    g.add_edge(START, "coordinator")
    g.add_conditional_edges("coordinator", route_from_coordinator,
                            {"location": "location", "privacy": "privacy",
                             "communication": "communication", "safety": "safety", END: END})
    for specialist in ("location", "privacy", "communication", "safety"):
        g.add_edge(specialist, "coordinator")  # every specialist reports back to the Coordinator
    return g.compile()


def run_workflow(initial: SOSState, env: SimEnvironment, recursion_limit: int = 200) -> SOSState:
    graph = build_graph(env)
    out = graph.invoke(initial, config={"recursion_limit": recursion_limit})
    return out if isinstance(out, SOSState) else SOSState(**out)


def workflow_mermaid(env: Optional[SimEnvironment] = None) -> str:
    return build_graph(env or SimEnvironment()).get_graph().draw_mermaid()
