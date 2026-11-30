import pytest

from agents.communication_agent import CommunicationAgent
from agents.coordinator import CoordinatorAgent
from agents.location_agent import LocationAgent
from agents.privacy_agent import PrivacyAgent
from agents.safety_agent import SafetyAgent
from tools.mock_gps import LocationMode, LocationReading
from tools.simulation_tools import SimEnvironment
from workflow.state import (AckInfo, CancelRequest, CancellationState, EscalationState, InfoRequest, InfoType,
                            LocationInfo, LocationStatus, MessageStatus, RecipientPlan, SOSState, SOSStatus,
                            Task, TerminalStatus)


def R(lat, lon, age=1.0, i=0):
    return LocationReading(latitude=lat, longitude=lon, age_seconds=age, reading_index=i)


# ---------------------------------------------------------------- Location Agent
def test_location_classify_available():
    info = LocationAgent.classify([R(10, 20), R(10, 20)])
    assert info.status == LocationStatus.AVAILABLE and info.is_current

def test_location_classify_changing():
    info = LocationAgent.classify([R(10, 20), R(10.001, 20.001)])
    assert info.status == LocationStatus.CHANGING and not info.is_current

def test_location_classify_stale_never_current():
    info = LocationAgent.classify([R(10, 20, age=300), R(10, 20, age=300)])
    assert info.status == LocationStatus.STALE and info.is_current is False and info.latitude == 10

def test_location_classify_unavailable_no_fabrication():
    info = LocationAgent.classify([R(None, None, age=None), R(None, None, age=None)])
    assert info.status == LocationStatus.UNAVAILABLE and info.latitude is None and info.longitude is None

def test_location_classify_ignores_failed_tool_readings():
    bad = LocationReading(ok=False, error="boom")
    assert LocationAgent.classify([bad, bad]).status == LocationStatus.UNAVAILABLE

@pytest.mark.parametrize("mode,expected", [(LocationMode.AVAILABLE, LocationStatus.AVAILABLE),
                                           (LocationMode.CHANGING, LocationStatus.CHANGING),
                                           (LocationMode.STALE, LocationStatus.STALE),
                                           (LocationMode.UNAVAILABLE, LocationStatus.UNAVAILABLE)])
def test_location_agent_run_all_four_states(mode, expected):
    env = SimEnvironment(location_sequence=[mode])
    s = LocationAgent(env).run(SOSState(task=Task.LOCATION))
    assert s.location.status == expected and s.sim_time_s == 1.0
    assert s.agent_results["LocationAgent"]["status"] == expected.value


# ---------------------------------------------------------------- Privacy Agent
def test_privacy_plan_and_unauthorized_requests_denied():
    reqs = [InfoRequest(requester_id="UNKNOWN_77", info_type=InfoType.LOCATION),
            InfoRequest(requester_id="C3", info_type=InfoType.LOCATION),
            InfoRequest(requester_id="C1", info_type=InfoType.LOCATION)]
    s = SOSState(task=Task.PRIVACY_PRESEND, info_requests=reqs,
                 location=LocationInfo(status=LocationStatus.AVAILABLE, latitude=10, longitude=20, is_current=True))
    s = PrivacyAgent(SimEnvironment()).run(s)
    assert set(s.contact_permissions) == {"C1", "C2"}
    assert all(p.can_receive_alert and p.can_receive_location for p in s.contact_permissions.values())
    released = [(d.recipient_id, d.info_type) for d in s.disclosure_log]
    assert released == [("C1", InfoType.LOCATION)]            # only the authorized request got data
    assert sum(1 for d in s.permission_decisions if not d.allowed and d.recipient_id in ("UNKNOWN_77", "C3")) == 2

def test_privacy_logs_every_permission_decision():
    s = PrivacyAgent(SimEnvironment()).run(SOSState(task=Task.PRIVACY_PRESEND))
    assert len(s.permission_decisions) == 6            # 2 contacts x 3 info types
    assert sum(e.event_type.value == "PERMISSION_CHECK" for e in s.event_logs) == 6

def test_privacy_escalation_plan():
    s = PrivacyAgent(SimEnvironment()).run(SOSState(task=Task.PRIVACY_ESCALATION))
    assert s.escalation_plan.recipient_id == "SIM_EMS" and s.escalation_plan.can_receive_alert

def test_privacy_allowed_location_request_without_coordinates_discloses_nothing():
    s = SOSState(task=Task.PRIVACY_PRESEND, info_requests=[InfoRequest(requester_id="C1", info_type=InfoType.LOCATION)])
    s = PrivacyAgent(SimEnvironment()).run(s)    # location unknown -> nothing to share
    assert s.disclosure_log == []


# ---------------------------------------------------------------- Communication Agent
def _plan(loc=True):
    return {c: RecipientPlan(recipient_id=c, can_receive_alert=True, can_receive_location=loc, can_receive_status=True)
            for c in ("C1", "C2")}

def _loc():
    return LocationInfo(status=LocationStatus.AVAILABLE, latitude=10, longitude=20, is_current=True, reading_index=0)

def test_comm_delivers_and_reports_ack_candidate():
    env = SimEnvironment(ack_delays_s={"C1": 8.0})
    s = SOSState(task=Task.SEND, contact_permissions=_plan(), location=_loc(), sim_time_s=5.0)
    s = CommunicationAgent(env).run(s)
    assert s.message_status["C1"] == MessageStatus.DELIVERED and s.attempts_made == 1
    assert s.ack_candidate_time_s == pytest.approx(s.delivery_times["C1"] + 8.0)
    assert s.window_end_s == pytest.approx(s.sim_time_s + 30)

def test_comm_internet_down_records_failure_no_window():
    s = SOSState(task=Task.SEND, contact_permissions=_plan(), location=_loc())
    s = CommunicationAgent(SimEnvironment(internet_sequence=[False])).run(s)
    assert s.message_status["C1"] == MessageStatus.FAILED_NO_INTERNET
    assert s.last_attempt_delivered is False and s.window_end_s is None and s.failure_count == 1

def test_comm_never_sends_location_without_privacy_permission():
    s = SOSState(task=Task.SEND, contact_permissions=_plan(loc=False), location=_loc())
    s = CommunicationAgent(SimEnvironment()).run(s)
    assert all(a.location_label == "NONE" and a.latitude is None for a in s.alerts)
    assert not any(d.info_type == InfoType.LOCATION for d in s.disclosure_log)

def test_comm_labels_stale_location_not_current():
    loc = LocationInfo(status=LocationStatus.STALE, latitude=10, longitude=20, is_current=False, reading_index=0)
    s = CommunicationAgent(SimEnvironment()).run(SOSState(task=Task.SEND, contact_permissions=_plan(), location=loc))
    assert {a.location_label for a in s.alerts} == {"LAST_KNOWN_STALE"}

def test_comm_blocked_recipient_not_messaged():
    plans = _plan(); plans["C2"].can_receive_alert = False
    s = CommunicationAgent(SimEnvironment()).run(SOSState(task=Task.SEND, contact_permissions=plans, location=_loc()))
    assert s.message_status["C2"] == MessageStatus.BLOCKED_BY_PRIVACY and [a.recipient_id for a in s.alerts] == ["C1"]

def test_comm_escalation_delivered_and_failed():
    plan = RecipientPlan(recipient_id="SIM_EMS", can_receive_alert=True, can_receive_location=True, can_receive_status=True)
    ok = CommunicationAgent(SimEnvironment(internet_sequence=[False])).run(
        SOSState(task=Task.SEND_ESCALATION, escalation_plan=plan, location=_loc()))
    assert ok.escalation_state == EscalationState.DELIVERED          # fallback channel does not need internet
    bad = CommunicationAgent(SimEnvironment(fallback_available=False)).run(
        SOSState(task=Task.SEND_ESCALATION, escalation_plan=plan, location=_loc()))
    assert bad.escalation_state == EscalationState.FAILED

def test_comm_escalation_blocked_when_privacy_denies():
    s = CommunicationAgent(SimEnvironment()).run(SOSState(task=Task.SEND_ESCALATION, escalation_plan=None))
    assert s.escalation_state == EscalationState.FAILED and s.alerts == []


# ---------------------------------------------------------------- Safety Agent
def _eval_state(**kw):
    base = dict(task=Task.SAFETY_EVAL, last_attempt_delivered=True, window_end_s=33.3, sim_time_s=3.3, max_retries=3)
    base.update(kw)
    return SOSState(**base)

def test_safety_ack_ends_successfully():
    s = SafetyAgent(SimEnvironment()).run(_eval_state(ack_candidate_time_s=10.3))
    assert s.safety_decision == "ACK" and s.ack.received and s.sim_time_s == 10.3


def test_early_ack_preserves_event_time_without_rewinding_simulation():
    s = SafetyAgent(SimEnvironment()).run(_eval_state(ack_candidate_time_s=3.0))
    assert s.ack.ack_time_s == 3.0
    assert s.sim_time_s == pytest.approx(3.4)
    times = [event.sim_time_s for event in s.event_logs]
    assert times == sorted(times)

def test_safety_retry_until_limit_then_escalate():
    agent = SafetyAgent(SimEnvironment())
    assert agent.run(_eval_state(retry_count=2)).safety_decision == "RETRY"
    s = agent.run(_eval_state(retry_count=3))
    assert s.safety_decision == "ESCALATE" and s.escalation_state == EscalationState.TRIGGERED

def test_safety_respects_configurable_retry_limit():
    assert SafetyAgent(SimEnvironment()).run(_eval_state(retry_count=1, max_retries=1)).safety_decision == "ESCALATE"

def test_safety_timeout_counts_and_waits_for_window():
    s = SafetyAgent(SimEnvironment()).run(_eval_state())
    assert s.ack_timeouts == 1 and s.sim_time_s == 33.3

def test_safety_nothing_delivered_uses_backoff():
    s = SafetyAgent(SimEnvironment()).run(_eval_state(last_attempt_delivered=False, window_end_s=None))
    assert s.safety_decision == "RETRY" and s.ack_timeouts == 0 and s.sim_time_s == pytest.approx(3.4 + 5.0)

def test_safety_presend_confirmed_cancel():
    s = SafetyAgent(SimEnvironment()).run(SOSState(task=Task.SAFETY_PRESEND, cancel_request=CancelRequest(at_s=1.0)))
    assert s.safety_decision == "CANCEL" and s.cancellation_state == CancellationState.CANCELLED

def test_safety_presend_unconfirmed_cancel_rejected():
    s = SafetyAgent(SimEnvironment()).run(
        SOSState(task=Task.SAFETY_PRESEND, cancel_request=CancelRequest(at_s=1.0, confirmed=False)))
    assert s.safety_decision == "PROCEED" and s.cancellation_state == CancellationState.REJECTED_UNCONFIRMED

def test_safety_cancel_after_countdown_is_too_late_for_presend():
    s = SafetyAgent(SimEnvironment()).run(SOSState(task=Task.SAFETY_PRESEND, cancel_request=CancelRequest(at_s=50.0)))
    assert s.safety_decision == "PROCEED"

def test_safety_cancel_in_window_beats_later_ack():
    s = SafetyAgent(SimEnvironment()).run(_eval_state(ack_candidate_time_s=20.0, cancel_request=CancelRequest(at_s=10.0)))
    assert s.safety_decision == "CANCEL"

def test_safety_ack_before_cancel_wins():
    s = SafetyAgent(SimEnvironment()).run(_eval_state(ack_candidate_time_s=5.0, cancel_request=CancelRequest(at_s=10.0)))
    assert s.safety_decision == "ACK"


# ---------------------------------------------------------------- Coordinator
def _coord(**kw):
    return CoordinatorAgent(SimEnvironment()).run(SOSState(**kw))

def test_coordinator_activates_and_starts_with_location():
    s = _coord()
    assert s.sos_status == SOSStatus.ACTIVE and s.next_agent == "location" and s.task == Task.LOCATION

@pytest.mark.parametrize("last,task,decision,exp_agent,exp_task", [
    ("location", Task.LOCATION, None, "privacy", Task.PRIVACY_PRESEND),
    ("location", Task.REFRESH_LOCATION, None, "communication", Task.SEND),
    ("privacy", Task.PRIVACY_PRESEND, None, "safety", Task.SAFETY_PRESEND),
    ("privacy", Task.PRIVACY_ESCALATION, None, "communication", Task.SEND_ESCALATION),
    ("safety", Task.SAFETY_PRESEND, "PROCEED", "communication", Task.SEND),
    ("safety", Task.SAFETY_EVAL, "RETRY", "location", Task.REFRESH_LOCATION),
    ("safety", Task.SAFETY_EVAL, "ESCALATE", "privacy", Task.PRIVACY_ESCALATION),
    ("communication", Task.SEND, None, "safety", Task.SAFETY_EVAL),
])
def test_coordinator_routing_table(last, task, decision, exp_agent, exp_task):
    s = _coord(last_agent=last, task=task, safety_decision=decision, sos_status=SOSStatus.ACTIVE)
    assert (s.next_agent, s.task) == (exp_agent, exp_task)

def test_coordinator_retry_increments_counter():
    s = _coord(last_agent="safety", task=Task.SAFETY_EVAL, safety_decision="RETRY", retry_count=0)
    assert s.retry_count == 1

def test_coordinator_terminal_states():
    s = _coord(last_agent="safety", task=Task.SAFETY_EVAL, safety_decision="ACK")
    assert s.terminal_status == TerminalStatus.COMPLETED_ACKNOWLEDGED and s.next_agent is None
    s = _coord(last_agent="safety", task=Task.SAFETY_PRESEND, safety_decision="CANCEL")
    assert s.terminal_status == TerminalStatus.CANCELLED
    s = _coord(last_agent="safety", task=Task.SAFETY_PRESEND, safety_decision="CANCEL", delivery_times={"C1": 2.0})
    assert s.next_agent == "communication" and s.task == Task.SEND_CANCEL_NOTICE   # notify first

def test_coordinator_error_and_step_budget_end_safely():
    assert _coord(last_agent="location", error="boom").terminal_status == TerminalStatus.ERROR
    assert _coord(last_agent="location", step_count=999).terminal_status == TerminalStatus.ERROR

def test_coordinator_escalation_outcomes():
    ok = _coord(last_agent="communication", task=Task.SEND_ESCALATION, escalation_state=EscalationState.DELIVERED)
    bad = _coord(last_agent="communication", task=Task.SEND_ESCALATION, escalation_state=EscalationState.FAILED)
    assert ok.terminal_status == TerminalStatus.ESCALATED and bad.terminal_status == TerminalStatus.ESCALATION_FAILED
