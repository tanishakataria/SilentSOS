import pytest

from scenarios.scenario_definitions import SCENARIOS, get_scenario
from scenarios.scenario_runner import APPROACHES, APPROACH_C, run_scenario
from tests.helpers import run_c
from workflow.state import LocationStatus

REQUIRED_FIRST_EIGHT = ["S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08"]


def test_at_least_eight_scenarios_with_required_parts():
    assert len(SCENARIOS) >= 8
    assert len({s.scenario_id for s in SCENARIOS}) == len(SCENARIOS)
    for s in SCENARIOS:
        assert s.initial_state_summary() and s.injected_events and s.expected.terminal_status


@pytest.mark.parametrize("sc", SCENARIOS, ids=lambda s: s.scenario_id)
def test_multi_agent_meets_every_expectation(sc):
    st = run_scenario(sc, APPROACH_C)
    assert st.terminal_status == sc.expected.terminal_status
    assert st.escalation_triggered == sc.expected.escalation_triggered
    if sc.expected.final_location_status:
        assert st.location.status == sc.expected.final_location_status
    if sc.expected.expected_retries is not None:
        assert st.retry_count == sc.expected.expected_retries
    assert st.event_logs and st.event_logs[-1].event_type.value == "WORKFLOW_COMPLETE"


@pytest.mark.parametrize("approach", APPROACHES)
@pytest.mark.parametrize("sid", ["S01", "S03", "S07", "S13"])
def test_runs_are_reproducible(approach, sid):
    a, b = run_scenario(get_scenario(sid), approach), run_scenario(get_scenario(sid), approach)
    assert a.model_dump() == b.model_dump()


def test_gps_unavailable_alerts_carry_no_coordinates():
    st = run_c("S05")
    assert st.location.status == LocationStatus.UNAVAILABLE
    assert all(a.latitude is None and a.longitude is None for a in st.alerts)

def test_stale_gps_is_labelled_stale_and_never_current():
    st = run_c("S09")
    labels = {a.location_label for a in st.alerts if a.kind == "ALERT"}
    assert labels == {"LAST_KNOWN_STALE"} and not st.location.is_current

def test_stale_gps_recovers_on_retry():
    st = run_c("S10")
    assert st.location.status == LocationStatus.AVAILABLE
    assert [a.location_label for a in st.alerts if a.attempt_no == 0] == ["LAST_KNOWN_STALE"] * 2

def test_changing_location_labelled_changing():
    assert {a.location_label for a in run_c("S04").alerts} == {"CHANGING"}

def test_internet_recovery_needs_exactly_two_retries():
    st = run_c("S02")
    assert st.retry_count == 2 and st.failure_count == 2 and st.ack.received

def test_retry_limit_is_enforced_and_configurable():
    assert run_c("S03").retry_count == 3 and run_c("S03").attempts_made == 4
    assert run_c("S17").retry_count == 1 and run_c("S17").attempts_made == 2

def test_all_channels_down_still_ends_validly_and_logs_failure():
    st = run_c("S13")
    assert st.terminal_status.value == "ESCALATION_FAILED"
    assert any(e.event_type.value == "FAILURE" for e in st.event_logs)

def test_unconfirmed_cancel_does_not_stop_sos():
    st = run_c("S15")
    assert st.cancellation_state.value == "REJECTED_UNCONFIRMED" and st.ack.received

def test_event_log_covers_required_event_types():
    seen = set()
    for sid in ("S01", "S03", "S07", "S13", "S06"):
        seen |= {e.event_type.value for e in run_c(sid).event_logs}
    for needed in ["SOS_ACTIVATED", "AGENT_INVOKED", "TOOL_CALLED", "PERMISSION_CHECK", "ALERT_ATTEMPT",
                   "ACK_STATUS", "RETRY", "FAILURE", "CANCELLATION", "ESCALATION", "WORKFLOW_COMPLETE"]:
        assert needed in seen, needed
