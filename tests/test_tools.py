from tools.mock_gps import BASE_LAT, LocationMode, LocationRequest, get_simulated_location
from tools.mock_messaging import (AckRequest, AlertRequest, InternetRequest, build_alert_body,
                                  send_simulated_alert, simulate_acknowledgement, simulate_internet_status)
from tools.permissions import check_recipient_permission, notify_contacts
from tools.simulation_tools import CancellationRequest, SimEnvironment, record_event, simulate_cancellation
from workflow.state import EventType, InfoType, MessageStatus


# ---- GPS
def test_gps_available_is_fresh():
    r = get_simulated_location(LocationRequest(mode=LocationMode.AVAILABLE))
    assert r.ok and r.latitude == BASE_LAT and r.age_seconds < 60

def test_gps_unavailable_returns_no_coordinates():
    r = get_simulated_location(LocationRequest(mode=LocationMode.UNAVAILABLE))
    assert r.latitude is None and r.longitude is None   # never fabricated

def test_gps_stale_is_old():
    assert get_simulated_location(LocationRequest(mode=LocationMode.STALE)).age_seconds > 60

def test_gps_changing_moves_between_readings():
    a = get_simulated_location(LocationRequest(mode=LocationMode.CHANGING, reading_index=0))
    b = get_simulated_location(LocationRequest(mode=LocationMode.CHANGING, reading_index=1))
    assert a.latitude != b.latitude

def test_gps_bad_input_does_not_crash():
    r = get_simulated_location(LocationRequest.model_construct(mode="NOT_A_MODE", reading_index=0))
    assert r.ok is False and r.error


# ---- internet
def test_internet_sequence_and_last_value_repeats():
    seq = [False, True]
    assert simulate_internet_status(InternetRequest(sequence=seq, attempt_index=0)).online is False
    assert simulate_internet_status(InternetRequest(sequence=seq, attempt_index=1)).online is True
    assert simulate_internet_status(InternetRequest(sequence=seq, attempt_index=9)).online is True

def test_internet_empty_schedule_is_error():
    r = simulate_internet_status(InternetRequest(sequence=[]))
    assert r.ok is False and r.online is False


# ---- alerts
def test_alert_delivered_when_channel_up():
    r = send_simulated_alert(AlertRequest(recipient_id="C1"))
    assert r.status == MessageStatus.DELIVERED and r.latency_s > 0

def test_alert_fails_without_internet_but_fallback_works():
    assert send_simulated_alert(AlertRequest(recipient_id="C1", channel_available=False)).status == MessageStatus.FAILED_NO_INTERNET
    r = send_simulated_alert(AlertRequest(recipient_id="SIM_EMS", channel="FALLBACK", channel_available=False))
    assert r.status == MessageStatus.FAILED_CHANNEL_UNAVAILABLE

def test_alert_injected_drop():
    r = send_simulated_alert(AlertRequest(recipient_id="C1", attempt_no=0, drop_attempts=[0]))
    assert r.status == MessageStatus.FAILED_CHANNEL_ERROR
    assert send_simulated_alert(AlertRequest(recipient_id="C1", attempt_no=1, drop_attempts=[0])).status == MessageStatus.DELIVERED

def test_alert_missing_recipient_is_error_result():
    assert send_simulated_alert(AlertRequest(recipient_id="")).ok is False

def test_alert_body_labels_location():
    assert "LAST_KNOWN_STALE" in build_alert_body("ALERT", "LAST_KNOWN_STALE", 1.0, 2.0, True)
    assert "1.0" not in build_alert_body("ALERT", "CURRENT", 1.0, 2.0, False)   # withheld


# ---- acknowledgement
def test_ack_within_window():
    r = simulate_acknowledgement(AckRequest(contact_id="C1", ack_delay_s=8, first_delivery_time_s=2, window_end_s=33))
    assert r.acknowledged and r.ack_time_s == 10

def test_ack_after_window_not_counted_and_none_never():
    assert not simulate_acknowledgement(AckRequest(contact_id="C1", ack_delay_s=45, first_delivery_time_s=2, window_end_s=33)).acknowledged
    assert not simulate_acknowledgement(AckRequest(contact_id="C1", ack_delay_s=None, first_delivery_time_s=2, window_end_s=33)).acknowledged


# ---- permissions
def test_permissions_allow_deny_default():
    assert check_recipient_permission("C1", InfoType.LOCATION).allowed
    assert not check_recipient_permission("C3", InfoType.LOCATION).allowed      # allowlisted but not permitted
    assert check_recipient_permission("C3", InfoType.SOS_STATUS).allowed
    assert not check_recipient_permission("UNKNOWN_77", InfoType.LOCATION).allowed   # not on allowlist
    assert not check_recipient_permission("C1", InfoType.CONTACT_LIST).allowed

def test_permission_fails_closed_on_garbage():
    assert check_recipient_permission("C1", "banana").allowed is False

def test_notify_contacts_exclude_limited_and_ems():
    assert notify_contacts() == ["C1", "C2"]


# ---- cancellation + logging
def test_cancellation_needs_confirmation():
    assert simulate_cancellation(CancellationRequest(requested_at_s=1, confirmed=True)).accepted
    assert not simulate_cancellation(CancellationRequest(requested_at_s=1, confirmed=False)).accepted

def test_record_event_readable_timestamp_and_sequence():
    log = []
    e1 = record_event(log, sim_time_s=0, actor="t", event_type=EventType.TOOL_CALLED, message="a")
    e2 = record_event(log, sim_time_s=1.5, actor="t", event_type=EventType.TOOL_CALLED, message="b")
    assert [e.seq for e in log] == [1, 2] and e2.timestamp.endswith("10:00:01.500")
    assert e1.timestamp.startswith("2026-01-01")

def test_environment_modes_are_per_check():
    env = SimEnvironment(location_sequence=[LocationMode.STALE, LocationMode.AVAILABLE])
    assert env.begin_check()[1] == LocationMode.STALE
    assert env.begin_check()[1] == LocationMode.AVAILABLE
    assert env.begin_check()[1] == LocationMode.AVAILABLE   # last value repeats
