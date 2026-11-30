"""LangGraph transitions, routing, error handling, terminal states."""
import pytest

import agents.location_agent as loc_mod
from scenarios.scenario_definitions import SCENARIOS, get_scenario
from tests.helpers import run_c
from tools.simulation_tools import SimEnvironment
from workflow.graph import NODES, build_graph, route_from_coordinator, run_workflow, workflow_mermaid
from workflow.state import SOSState, SOSStatus, TerminalStatus
from langgraph.graph import END


def test_graph_has_all_five_nodes_and_hub_edges():
    g = build_graph(SimEnvironment()).get_graph()
    assert set(NODES) <= set(g.nodes)
    edges = {(e.source, e.target) for e in g.edges}
    for sp in ("location", "privacy", "communication", "safety"):
        assert (sp, "coordinator") in edges and ("coordinator", sp) in edges     # hub and spoke
    assert ("__start__", "coordinator") in edges

def test_mermaid_export_mentions_nodes():
    m = workflow_mermaid()
    assert "coordinator" in m and "safety" in m

def test_router_ends_when_no_next_agent():
    assert route_from_coordinator(SOSState(next_agent=None)) == END
    assert route_from_coordinator(SOSState(next_agent="privacy")) == "privacy"

def test_happy_path_node_order():
    st = run_c("S01")
    assert st.node_trace == ["coordinator", "location", "coordinator", "privacy", "coordinator", "safety",
                             "coordinator", "communication", "coordinator", "safety", "coordinator"]
    assert st.terminal_status == TerminalStatus.COMPLETED_ACKNOWLEDGED and st.sos_status == SOSStatus.FINISHED

def test_retry_loop_goes_back_through_location():
    st = run_c("S08")     # one timeout then acknowledgement
    assert st.retry_count == 1
    assert st.node_trace.count("communication") == 2 and st.node_trace.count("location") == 2
    assert st.ack.received and st.ack.delayed

def test_escalation_path_includes_privacy_check_before_sending():
    st = run_c("S03")
    tr = [n for n in st.node_trace if n != "coordinator"]
    assert tr[-2:] == ["privacy", "communication"]       # escalation: privacy check, then send
    assert st.escalation_state.value == "DELIVERED"

def test_cancel_before_send_skips_communication_entirely():
    st = run_c("S07")
    assert "communication" not in st.node_trace and st.alerts == []

def test_cancel_after_alert_sends_notice_then_ends():
    st = run_c("S14")
    assert [a.kind for a in st.alerts if a.kind == "CANCEL_NOTICE"] and st.terminal_status == TerminalStatus.CANCELLED
    assert all(a.location_label == "NONE" for a in st.alerts if a.kind == "CANCEL_NOTICE")

@pytest.mark.parametrize("sc", SCENARIOS, ids=lambda s: s.scenario_id)
def test_every_scenario_ends_in_a_valid_terminal_state(sc):
    st = run_workflow(sc.make_state("C"), sc.make_env())
    assert st.terminal_status in set(TerminalStatus) - {TerminalStatus.ERROR}
    assert st.node_trace[-1] == "coordinator" and st.next_agent is None

def test_agent_crash_is_handled_as_error_terminal(monkeypatch):
    def boom(self, s):
        raise RuntimeError("simulated crash")
    monkeypatch.setattr(loc_mod.LocationAgent, "run", boom)
    sc = get_scenario("S01")
    st = run_workflow(sc.make_state("C"), sc.make_env())
    assert st.terminal_status == TerminalStatus.ERROR and "simulated crash" in st.error
    assert any(e.event_type.value == "FAILURE" for e in st.event_logs)

def test_state_is_one_structured_object_with_required_fields():
    fields = set(SOSState.model_fields)
    for f in ["sos_status", "scenario_id", "location", "internet_online", "contact_permissions", "message_status",
              "ack", "retry_count", "cancel_request", "cancellation_state", "escalation_state", "agent_results",
              "event_logs", "sim_time_s", "started_at"]:
        assert f in fields
