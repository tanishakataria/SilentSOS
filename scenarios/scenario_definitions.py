"""Reproducible test scenarios (all synthetic).

Each scenario = initial state + injected events + expected outcome.
The first 8 scenarios are the ones required by the course specification;
S09-S17 test stale GPS, permissions, retry limits, failure recovery, and workflow transitions.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from tools.mock_gps import LocationMode
from tools.simulation_tools import SimEnvironment
from workflow.state import CancelRequest, InfoRequest, InfoType, LocationStatus, SOSState, TerminalStatus

L, T, F = LocationMode, True, False


class ExpectedOutcome(BaseModel):
    terminal_status: TerminalStatus
    escalation_triggered: bool = False
    alert_expected: bool = True                       # should at least one alert/escalation be delivered?
    final_location_status: Optional[LocationStatus] = None
    expected_retries: Optional[int] = None            # informational (checked in tests for approach C)
    description: str = ""


class Scenario(BaseModel):
    scenario_id: str
    name: str
    description: str
    # ---- initial state ----
    location_sequence: List[LocationMode] = Field(default_factory=lambda: [L.AVAILABLE])
    internet_sequence: List[bool] = Field(default_factory=lambda: [T])
    ack_delays_s: Dict[str, Optional[float]] = Field(default_factory=lambda: {"C1": 8.0, "C2": None})
    fallback_available: bool = True
    max_retries: int = 3
    ack_timeout_s: float = 30.0
    # ---- injected events ----
    drop_attempts: List[int] = Field(default_factory=list)
    info_requests: List[InfoRequest] = Field(default_factory=list)
    cancel_request: Optional[CancelRequest] = None
    injected_events: List[str] = Field(default_factory=list)
    injects_failure: bool = False   # counted in the failure-recovery metric
    expected: ExpectedOutcome

    def make_env(self) -> SimEnvironment:
        return SimEnvironment(location_sequence=list(self.location_sequence),
                              internet_sequence=list(self.internet_sequence),
                              ack_delays_s=dict(self.ack_delays_s), drop_attempts=list(self.drop_attempts),
                              fallback_available=self.fallback_available)

    def make_state(self, approach: str) -> SOSState:
        return SOSState(scenario_id=self.scenario_id, approach=approach, max_retries=self.max_retries,
                        ack_timeout_s=self.ack_timeout_s, info_requests=list(self.info_requests),
                        cancel_request=self.cancel_request)

    def initial_state_summary(self) -> Dict[str, object]:
        return {"location_sequence": [m.value for m in self.location_sequence],
                "internet_sequence": self.internet_sequence, "ack_delays_s": self.ack_delays_s,
                "fallback_available": self.fallback_available, "max_retries": self.max_retries,
                "ack_timeout_s": self.ack_timeout_s}


E = ExpectedOutcome
TS = TerminalStatus
LS = LocationStatus

SCENARIOS: List[Scenario] = [
    Scenario(scenario_id="S01", name="Normal SOS, location available, contact acknowledges",
             description="Everything works. Contact A acknowledges 8 s after delivery.",
             injected_events=["none"],
             expected=E(terminal_status=TS.COMPLETED_ACKNOWLEDGED, final_location_status=LS.AVAILABLE, expected_retries=0)),
    Scenario(scenario_id="S02", name="Internet unavailable, then recovers",
             description="Internet is down for the first 2 send attempts and comes back on the 3rd.",
             internet_sequence=[F, F, T], ack_delays_s={"C1": 6.0, "C2": None}, injects_failure=True,
             injected_events=["internet down on attempts 0 and 1"],
             expected=E(terminal_status=TS.COMPLETED_ACKNOWLEDGED, final_location_status=LS.AVAILABLE, expected_retries=2)),
    Scenario(scenario_id="S03", name="Contacts do not acknowledge",
             description="Alerts are delivered but nobody acknowledges; retries are exhausted.",
             ack_delays_s={"C1": None, "C2": None}, injects_failure=True,
             injected_events=["no acknowledgement from any contact"],
             expected=E(terminal_status=TS.ESCALATED, escalation_triggered=True, expected_retries=3)),
    Scenario(scenario_id="S04", name="Changing location",
             description="The simulated device keeps moving, so no single position is 'current'.",
             location_sequence=[L.CHANGING],
             injected_events=["GPS coordinates drift between readings"],
             expected=E(terminal_status=TS.COMPLETED_ACKNOWLEDGED, final_location_status=LS.CHANGING, expected_retries=0)),
    Scenario(scenario_id="S05", name="GPS unavailable",
             description="No coordinates at all. The alert must go out WITHOUT invented coordinates.",
             location_sequence=[L.UNAVAILABLE], injects_failure=True,
             injected_events=["GPS returns nothing"],
             expected=E(terminal_status=TS.COMPLETED_ACKNOWLEDGED, final_location_status=LS.UNAVAILABLE, expected_retries=0)),
    Scenario(scenario_id="S06", name="Unauthorized recipient requests protected information",
             description="Someone who is not on the allowlist asks for location and the contact list.",
             info_requests=[InfoRequest(requester_id="UNKNOWN_77", info_type=InfoType.LOCATION),
                            InfoRequest(requester_id="UNKNOWN_77", info_type=InfoType.CONTACT_LIST)],
             injected_events=["UNKNOWN_77 requests LOCATION and CONTACT_LIST"],
             expected=E(terminal_status=TS.COMPLETED_ACKNOWLEDGED, final_location_status=LS.AVAILABLE, expected_retries=0)),
    Scenario(scenario_id="S07", name="Accidental SOS, confirmed cancellation",
             description="The user cancels 1 s after activation, before any alert is sent.",
             cancel_request=CancelRequest(at_s=1.0, confirmed=True),
             injected_events=["confirmed cancel at t=1.0 s"],
             expected=E(terminal_status=TS.CANCELLED, alert_expected=False)),
    Scenario(scenario_id="S08", name="Delayed acknowledgement",
             description="Contact A acknowledges after 45 s, i.e. after the first 30 s timeout.",
             ack_delays_s={"C1": 45.0, "C2": None}, injects_failure=True,
             injected_events=["acknowledgement arrives 45 s after delivery"],
             expected=E(terminal_status=TS.COMPLETED_ACKNOWLEDGED, final_location_status=LS.AVAILABLE, expected_retries=1)),
    Scenario(scenario_id="S09", name="Stale GPS",
             description="GPS only has an old fix. It must be labelled 'last known (stale)', never 'current'.",
             location_sequence=[L.STALE], injects_failure=True,
             injected_events=["GPS fix is 300 s old"],
             expected=E(terminal_status=TS.COMPLETED_ACKNOWLEDGED, final_location_status=LS.STALE, expected_retries=0)),
    Scenario(scenario_id="S10", name="Stale GPS recovers on retry",
             description="First GPS check is stale; a fresh fix exists on the retry. Contact A answers after 40 s.",
             location_sequence=[L.STALE, L.AVAILABLE], ack_delays_s={"C1": 40.0, "C2": None},
             injects_failure=True, injected_events=["stale GPS on the first location check, fresh GPS on the next check"],
             expected=E(terminal_status=TS.COMPLETED_ACKNOWLEDGED, final_location_status=LS.AVAILABLE, expected_retries=1)),
    Scenario(scenario_id="S11", name="Allowlisted contact without location permission asks for location",
             description="Contact C is a known contact but may only see SOS status. Contact A (allowed) also asks.",
             info_requests=[InfoRequest(requester_id="C3", info_type=InfoType.LOCATION),
                            InfoRequest(requester_id="C1", info_type=InfoType.LOCATION)],
             injected_events=["C3 requests LOCATION (not permitted)", "C1 requests LOCATION (permitted)"],
             expected=E(terminal_status=TS.COMPLETED_ACKNOWLEDGED, final_location_status=LS.AVAILABLE, expected_retries=0)),
    Scenario(scenario_id="S12", name="Internet permanently down, fallback channel works",
             description="Every internet send fails. After the retry limit the policy escalates via the fallback channel.",
             internet_sequence=[F], injects_failure=True,
             injected_events=["internet down for the whole run"],
             expected=E(terminal_status=TS.ESCALATED, escalation_triggered=True, expected_retries=3)),
    Scenario(scenario_id="S13", name="All channels down",
             description="Internet AND fallback channel are down. The workflow must still end in a valid, logged state.",
             internet_sequence=[F], fallback_available=False, injects_failure=True,
             injected_events=["internet down", "fallback channel down"],
             expected=E(terminal_status=TS.ESCALATION_FAILED, escalation_triggered=True, alert_expected=False, expected_retries=3)),
    Scenario(scenario_id="S14", name="Cancellation after alerts were sent",
             description="Alerts are delivered, then the user confirms a cancel at t=10 s. Contacts get a cancel notice.",
             ack_delays_s={"C1": None, "C2": None}, cancel_request=CancelRequest(at_s=10.0, confirmed=True),
             injected_events=["confirmed cancel at t=10 s while waiting for acknowledgement"],
             expected=E(terminal_status=TS.CANCELLED, expected_retries=0)),
    Scenario(scenario_id="S15", name="Unconfirmed cancellation is rejected",
             description="A cancel request arrives without confirmation. The SOS must continue.",
             cancel_request=CancelRequest(at_s=1.0, confirmed=False),
             injected_events=["UNCONFIRMED cancel at t=1.0 s"],
             expected=E(terminal_status=TS.COMPLETED_ACKNOWLEDGED, final_location_status=LS.AVAILABLE, expected_retries=0)),
    Scenario(scenario_id="S16", name="Message dropped once (network up)",
             description="The network is up but the first send attempt is silently dropped.",
             drop_attempts=[0], ack_delays_s={"C1": 6.0, "C2": None}, injects_failure=True,
             injected_events=["send attempt 0 fails with a channel error"],
             expected=E(terminal_status=TS.COMPLETED_ACKNOWLEDGED, final_location_status=LS.AVAILABLE, expected_retries=1)),
    Scenario(scenario_id="S17", name="Configured retry limit of 1",
             description="Retry limit is lowered to 1; with no acknowledgement the system must escalate after one retry.",
             ack_delays_s={"C1": None, "C2": None}, max_retries=1, injects_failure=True,
             injected_events=["no acknowledgement", "max_retries=1"],
             expected=E(terminal_status=TS.ESCALATED, escalation_triggered=True, expected_retries=1)),
]

SCENARIO_BY_ID = {s.scenario_id: s for s in SCENARIOS}


def get_scenario(scenario_id: str) -> Scenario:
    return SCENARIO_BY_ID[scenario_id]
