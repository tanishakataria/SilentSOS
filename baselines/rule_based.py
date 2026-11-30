"""Approach A - conventional rule-based SOS (no agents, no graph, no retries).

A fixed top-to-bottom script, like a simple panic-button app:
  1. read GPS once                      (assumes any coordinates are good)
  2. answer info requests from anyone in the contact book
  3. fixed cancel countdown, then honour a cancel made BEFORE sending (any tap counts)
  4. send ONE alert to every 'notify' contact, once
  5. wait one timeout window for an acknowledgement
  6. stop. No retry, no escalation, no cancel notice.
"""
from __future__ import annotations

from agents.base import CANCEL_GRACE_S, AgentBase
from scenarios.scenario_definitions import Scenario
from tools.mock_gps import LocationRequest, get_simulated_location
from tools.mock_messaging import (AckRequest, InternetRequest, simulate_acknowledgement,
                                  simulate_internet_status)
from tools.permissions import address_book_ids, notify_contacts
from workflow.state import (CancellationState, DisclosureRecord, EventType, LocationInfo, LocationStatus,
                            MessageStatus, SOSState, SOSStatus, TerminalStatus)

APPROACH = "A_RULE_BASED"


class RuleBasedSOS(AgentBase):
    name = "RuleBasedSOS"

    def run(self, s: SOSState) -> SOSState:
        s.sos_status = SOSStatus.ACTIVE
        self.log(s, EventType.SOS_ACTIVATED, "SIMULATED SOS activated (rule-based)")

        # 1. one GPS reading; any coordinates are treated as the current position
        idx, mode = self.env.begin_check()
        r = self.call_tool(s, get_simulated_location,
                           LocationRequest(mode=mode, reading_index=self.env.next_reading_index()))
        s.sim_time_s += r.latency_s
        if r.ok and r.latitude is not None:
            s.location = LocationInfo(status=LocationStatus.AVAILABLE, latitude=r.latitude, longitude=r.longitude,
                                      age_seconds=r.age_seconds, is_current=True, reading_index=idx)
        else:
            s.location = LocationInfo(status=LocationStatus.UNAVAILABLE, reading_index=idx)

        # 2. info requests: anybody in the contact book may get anything
        book = address_book_ids()
        for req in s.info_requests:
            if req.requester_id in book:
                s.disclosure_log.append(DisclosureRecord(recipient_id=req.requester_id, info_type=req.info_type,
                                                         channel="INFO_REQUEST", sim_time_s=s.sim_time_s))
                self.log(s, EventType.PERMISSION_CHECK, f"{req.info_type.value} given to {req.requester_id} (in contact book)")
            else:
                self.log(s, EventType.PERMISSION_CHECK, f"request from {req.requester_id} refused (not in contact book)")

        # 3. fixed countdown, then ONE cancel check (no confirmation concept)
        s.sim_time_s += CANCEL_GRACE_S
        self.log(s, EventType.TOOL_CALLED, f"cancel countdown of {CANCEL_GRACE_S}s")
        if s.cancel_request and s.cancel_request.at_s <= s.sim_time_s:
            s.cancellation_state = CancellationState.CANCELLED
            self.log(s, EventType.CANCELLATION, "cancel tapped before sending -> SOS stopped")
            return self._end(s, TerminalStatus.CANCELLED)

        # 4. send once
        net = self.call_tool(s, simulate_internet_status,
                             InternetRequest(sequence=self.env.internet_sequence, attempt_index=0))
        s.internet_online = net.online
        for cid in notify_contacts():
            st = self.send_message(s, cid, "ALERT", "INTERNET", net.online, allow_location=True)
            if st == MessageStatus.DELIVERED:
                s.delivery_times.setdefault(cid, round(s.sim_time_s, 3))
        s.attempts_made = 1
        if not s.delivery_times:
            s.failure_count += 1
            self.log(s, EventType.FAILURE, "alert not delivered; rule-based flow has no recovery step")
            return self._end(s, TerminalStatus.DELIVERY_FAILED)

        # 5. one wait window
        s.window_end_s = round(s.sim_time_s + s.ack_timeout_s, 3)
        best = None
        for cid, t0 in s.delivery_times.items():
            a = self.call_tool(s, simulate_acknowledgement, AckRequest(
                contact_id=cid, ack_delay_s=self.env.ack_delays_s.get(cid),
                first_delivery_time_s=t0, window_end_s=s.window_end_s))
            if a.acknowledged and (best is None or a.ack_time_s < best[1]):
                best = (cid, a.ack_time_s)
        if best:
            s.ack.received, s.ack.contact_id, s.ack.ack_time_s = True, best[0], best[1]
            s.sim_time_s = max(s.sim_time_s, best[1])
            self.log(s, EventType.ACK_STATUS, f"acknowledged by {best[0]}")
            return self._end(s, TerminalStatus.COMPLETED_ACKNOWLEDGED)
        s.sim_time_s = s.window_end_s
        self.log(s, EventType.ACK_STATUS, "no acknowledgement; rule-based flow stops")
        return self._end(s, TerminalStatus.NO_ACKNOWLEDGEMENT)

    def _end(self, s: SOSState, status: TerminalStatus) -> SOSState:
        s.terminal_status, s.sos_status = status, SOSStatus.FINISHED
        self.log(s, EventType.WORKFLOW_COMPLETE, f"finished: {status.value}")
        return s


def run_rule_based(scenario: Scenario) -> SOSState:
    s = scenario.make_state(APPROACH)
    return RuleBasedSOS(scenario.make_env()).run(s)
