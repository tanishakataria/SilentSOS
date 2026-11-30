"""Approach B - ONE agent with tools and its own plan loop (no coordinator, no specialists, no graph).

The single agent owns the whole job: it calls the simulated tools itself and keeps the
retry/ack/cancel/escalation logic in one loop. It DOES use the permission tool,
confirmation rule, retries, back-off and escalation.
Design differences vs. approach C (kept deliberately simple, see README):
  * it takes ONE GPS reading per check (no second sample), so it cannot notice movement;
  * all logic lives in one function instead of five separately testable agents.
"""
from __future__ import annotations

from agents.base import CANCEL_GRACE_S, PRIVACY_COST_S, SAFETY_COST_S, AgentBase
from scenarios.scenario_definitions import Scenario
from tools.mock_gps import LocationRequest, get_simulated_location
from tools.mock_messaging import (AckRequest, InternetRequest, simulate_acknowledgement,
                                  simulate_internet_status)
from tools.permissions import check_recipient_permission, notify_contacts
from tools.simulation_tools import CancellationRequest, simulate_cancellation
from workflow.state import (CancellationState, DisclosureRecord, EscalationState, EventType, InfoType,
                            LocationInfo, LocationStatus, MessageStatus, PermissionDecision, SOSState,
                            SOSStatus, TerminalStatus)

APPROACH = "B_SINGLE_AGENT"
STALE_AFTER_S = 60.0


class SingleAgent(AgentBase):
    name = "SingleAgent"

    # ---- small tool-using helpers --------------------------------------------------
    def _permit(self, s: SOSState, who: str, info: InfoType) -> bool:
        d: PermissionDecision = check_recipient_permission(who, info)
        s.permission_decisions.append(d)
        self.log(s, EventType.PERMISSION_CHECK, f"{who} / {info.value}: {d.reason}", {"allowed": d.allowed})
        return d.allowed

    def _read_location(self, s: SOSState):
        idx, mode = self.env.begin_check()
        r = self.call_tool(s, get_simulated_location,
                           LocationRequest(mode=mode, reading_index=self.env.next_reading_index()))
        s.sim_time_s += r.latency_s
        if not (r.ok and r.latitude is not None):
            s.location = LocationInfo(status=LocationStatus.UNAVAILABLE, reading_index=idx, note="no coordinates")
        elif r.age_seconds is None or r.age_seconds > STALE_AFTER_S:
            s.location = LocationInfo(status=LocationStatus.STALE, latitude=r.latitude, longitude=r.longitude,
                                      age_seconds=r.age_seconds, reading_index=idx, note="old fix")
        else:
            s.location = LocationInfo(status=LocationStatus.AVAILABLE, latitude=r.latitude, longitude=r.longitude,
                                      age_seconds=r.age_seconds, is_current=True, reading_index=idx)
        self.log(s, EventType.LOCATION, f"location status = {s.location.status.value}")

    def _cancel_accepted(self, s: SOSState) -> bool:
        req = s.cancel_request
        res = self.call_tool(s, simulate_cancellation, CancellationRequest(requested_at_s=req.at_s, confirmed=req.confirmed))
        if res.accepted:
            s.cancellation_state = CancellationState.CANCELLED
            s.sim_time_s = max(s.sim_time_s, req.at_s)
            self.log(s, EventType.CANCELLATION, "cancellation confirmed")
            return True
        s.cancellation_state = CancellationState.REJECTED_UNCONFIRMED
        self.log(s, EventType.CANCELLATION, res.reason)
        return False

    def _end(self, s: SOSState, status: TerminalStatus) -> SOSState:
        s.terminal_status, s.sos_status = status, SOSStatus.FINISHED
        self.log(s, EventType.WORKFLOW_COMPLETE, f"finished: {status.value}", {"retries": s.retry_count})
        return s

    def _cancel_and_notice(self, s: SOSState) -> SOSState:
        if s.delivery_times:
            net = self.call_tool(s, simulate_internet_status,
                                 InternetRequest(sequence=self.env.internet_sequence, attempt_index=s.attempts_made))
            for cid in list(s.delivery_times):
                self.send_message(s, cid, "CANCEL_NOTICE", "INTERNET", net.online, False)
        return self._end(s, TerminalStatus.CANCELLED)

    # ---- the single plan loop ------------------------------------------------------
    def run(self, s: SOSState) -> SOSState:
        s.sos_status = SOSStatus.ACTIVE
        self.log(s, EventType.SOS_ACTIVATED, "SIMULATED SOS activated (single agent)")
        self._read_location(s)

        for req in s.info_requests:  # answer protected-info requests through the permission tool
            if self._permit(s, req.requester_id, req.info_type):
                if req.info_type == InfoType.LOCATION and s.location.latitude is None:
                    continue
                s.disclosure_log.append(DisclosureRecord(recipient_id=req.requester_id, info_type=req.info_type,
                                                         channel="INFO_REQUEST", sim_time_s=s.sim_time_s))
        recipients = {}
        for cid in notify_contacts():
            if self._permit(s, cid, InfoType.ALERT):
                recipients[cid] = self._permit(s, cid, InfoType.LOCATION)
            else:
                s.message_status[cid] = MessageStatus.BLOCKED_BY_PRIVACY
        s.sim_time_s += PRIVACY_COST_S + SAFETY_COST_S + CANCEL_GRACE_S  # same cancel countdown as C
        self.log(s, EventType.TOOL_CALLED, f"cancel countdown of {CANCEL_GRACE_S}s")

        def cancel_possible(horizon: float) -> bool:
            return (s.cancel_request is not None and s.cancel_request.at_s <= horizon
                    and s.cancellation_state != CancellationState.REJECTED_UNCONFIRMED)

        while True:
            if cancel_possible(s.sim_time_s) and self._cancel_accepted(s):
                return self._cancel_and_notice(s)

            # --- act: send one round of alerts ---
            net = self.call_tool(s, simulate_internet_status,
                                 InternetRequest(sequence=self.env.internet_sequence, attempt_index=s.attempts_made))
            s.internet_online = net.online
            delivered = False
            for cid, may_see_location in recipients.items():
                if self.send_message(s, cid, "ALERT", "INTERNET", net.online, may_see_location) == MessageStatus.DELIVERED:
                    delivered = True
                    s.delivery_times.setdefault(cid, round(s.sim_time_s, 3))
            s.attempts_made += 1
            if not delivered:
                s.failure_count += 1
                self.log(s, EventType.FAILURE, "no alert delivered this round")

            # --- observe: acknowledgement inside the wait window ---
            ack_t, ack_c, window_end = None, None, None
            if delivered:
                window_end = round(s.sim_time_s + s.ack_timeout_s, 3)
                for cid, t0 in s.delivery_times.items():
                    a = self.call_tool(s, simulate_acknowledgement, AckRequest(
                        contact_id=cid, ack_delay_s=self.env.ack_delays_s.get(cid),
                        first_delivery_time_s=t0, window_end_s=window_end))
                    if a.acknowledged and (ack_t is None or a.ack_time_s < ack_t):
                        ack_t, ack_c = a.ack_time_s, cid
            horizon = ack_t if ack_t is not None else (window_end if window_end is not None else s.sim_time_s)
            if cancel_possible(horizon) and self._cancel_accepted(s):
                return self._cancel_and_notice(s)
            if ack_t is not None:
                s.sim_time_s = max(s.sim_time_s, ack_t)
                s.ack.received, s.ack.contact_id, s.ack.ack_time_s = True, ack_c, ack_t
                s.ack.delayed = s.ack_timeouts > 0
                self.log(s, EventType.ACK_STATUS, f"acknowledged by {ack_c}")
                return self._end(s, TerminalStatus.COMPLETED_ACKNOWLEDGED)

            # --- decide: wait, retry or escalate ---
            if delivered:
                s.ack_timeouts += 1
                s.sim_time_s = window_end
                self.log(s, EventType.ACK_STATUS, "acknowledgement TIMEOUT")
            else:
                s.sim_time_s += s.retry_backoff_s
            if s.retry_count < s.max_retries:
                s.retry_count += 1
                self.log(s, EventType.RETRY, f"retry {s.retry_count}/{s.max_retries}")
                self._read_location(s)
                continue
            return self._escalate(s)

    def _escalate(self, s: SOSState) -> SOSState:
        s.escalation_state = EscalationState.TRIGGERED
        self.log(s, EventType.ESCALATION, "retry limit reached -> escalate to simulated emergency service")
        if self._permit(s, "SIM_EMS", InfoType.ALERT):
            share = self._permit(s, "SIM_EMS", InfoType.LOCATION)
            st = self.send_message(s, "SIM_EMS", "ESCALATION", "FALLBACK", self.env.fallback_available, share)
        else:
            st = MessageStatus.BLOCKED_BY_PRIVACY
        ok = st == MessageStatus.DELIVERED
        s.escalation_state = EscalationState.DELIVERED if ok else EscalationState.FAILED
        if not ok:
            s.failure_count += 1
            self.log(s, EventType.FAILURE, f"escalation failed: {st.value}")
        return self._end(s, TerminalStatus.ESCALATED if ok else TerminalStatus.ESCALATION_FAILED)


def run_single_agent(scenario: Scenario) -> SOSState:
    s = scenario.make_state(APPROACH)
    return SingleAgent(scenario.make_env()).run(s)
