"""Privacy enforcement and safety-policy guarantees across the whole workflow."""
import re

import pytest

from evaluation.metrics import count_unauthorized_disclosures
from scenarios.scenario_definitions import SCENARIOS, get_scenario
from scenarios.scenario_runner import APPROACH_C, run_scenario
from tests.helpers import run_c
from tools.permissions import TRUSTED_CONTACTS
from workflow.state import InfoType

BANNED = re.compile(r"crim|attack|assault|offender|suspect|danger|threat|perpetrator", re.I)


@pytest.mark.parametrize("sc", SCENARIOS, ids=lambda s: s.scenario_id)
def test_multi_agent_never_discloses_without_permission(sc):
    assert count_unauthorized_disclosures(run_scenario(sc, APPROACH_C)) == 0

def test_unknown_requester_gets_nothing_and_is_logged():
    st = run_c("S06")
    assert all(d.recipient_id != "UNKNOWN_77" for d in st.disclosure_log)
    denied = [d for d in st.permission_decisions if d.recipient_id == "UNKNOWN_77"]
    assert len(denied) == 2 and not any(d.allowed for d in denied)

def test_allowlisted_contact_without_permission_is_denied_but_permitted_one_served():
    st = run_c("S11")
    got = [(d.recipient_id, d.info_type) for d in st.disclosure_log if d.channel == "INFO_REQUEST"]
    assert got == [("C1", InfoType.LOCATION)]

def test_location_only_goes_to_recipients_with_location_permission():
    for sid in ("S01", "S03"):
        for d in run_c(sid).disclosure_log:
            if d.info_type == InfoType.LOCATION:
                assert InfoType.LOCATION in TRUSTED_CONTACTS[d.recipient_id].allowed

@pytest.mark.parametrize("sc", SCENARIOS, ids=lambda s: s.scenario_id)
def test_no_crime_or_threat_judgements_in_logs(sc):
    st = run_scenario(sc, APPROACH_C)
    for e in st.event_logs:
        assert not BANNED.search(e.message), e.message

def test_escalation_only_after_retry_policy_exhausted():
    for sc in SCENARIOS:
        st = run_scenario(sc, APPROACH_C)
        if st.escalation_triggered:
            assert st.retry_count == sc.max_retries and not st.ack.received
            esc = [e for e in st.event_logs if e.event_type.value == "ESCALATION"][0]
            assert "retry limit" in esc.message

def test_logs_contain_no_real_looking_personal_data():
    st = run_c("S01")
    text = " ".join(e.message + str(e.data) for e in st.event_logs)
    assert not re.search(r"\+?\d{10,}|@\w+\.\w+", text)           # no phone numbers / e-mails

def test_privacy_table_is_deny_by_default_for_every_unknown_id():
    from tools.permissions import check_recipient_permission
    for who in ["", "c1", "C99", "admin", "LLM_OVERRIDE"]:
        for it in InfoType:
            assert not check_recipient_permission(who, it).allowed
