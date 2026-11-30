"""Communication Agent: builds + sends simulated alerts, tracks delivery and acknowledgements."""
from __future__ import annotations

from agents.base import AgentBase
from tools.mock_messaging import (AckRequest, InternetRequest, simulate_acknowledgement,
                                  simulate_internet_status)
from workflow.state import EscalationState, EventType, MessageStatus, SOSState, Task


class CommunicationAgent(AgentBase):
    name = "CommunicationAgent"

    # ---------------------------------------------------------------- tasks
    def _send_alerts(self, s: SOSState):
        net = self.call_tool(s, simulate_internet_status,
                             InternetRequest(sequence=self.env.internet_sequence, attempt_index=s.attempts_made))
        s.internet_online = net.online
        recipients = [p for p in s.contact_permissions.values() if p.can_receive_alert]
        for cid, p in s.contact_permissions.items():
            if not p.can_receive_alert:
                s.message_status[cid] = MessageStatus.BLOCKED_BY_PRIVACY
        delivered_any = False
        for p in recipients:
            st = self.send_message(s, p.recipient_id, "ALERT", "INTERNET", net.online, p.can_receive_location)
            if st == MessageStatus.DELIVERED:
                delivered_any = True
                s.delivery_times.setdefault(p.recipient_id, round(s.sim_time_s, 3))
        if not delivered_any:
            s.failure_count += 1
            self.log(s, EventType.FAILURE, "no alert delivered in this attempt",
                     {"attempt": s.attempts_made, "internet_online": net.online})
        s.attempts_made += 1
        s.last_attempt_delivered = delivered_any
        s.ack_candidate_time_s, s.window_end_s = None, None
        contact = None
        if delivered_any:
            s.window_end_s = round(s.sim_time_s + s.ack_timeout_s, 3)
            best = None
            for cid, t_first in s.delivery_times.items():
                r = self.call_tool(s, simulate_acknowledgement, AckRequest(
                    contact_id=cid, ack_delay_s=self.env.ack_delays_s.get(cid),
                    first_delivery_time_s=t_first, window_end_s=s.window_end_s))
                if r.acknowledged and (best is None or r.ack_time_s < best[1]):
                    best = (cid, r.ack_time_s)
            if best:
                contact, s.ack_candidate_time_s = best
            self.log(s, EventType.ACK_STATUS,
                     f"waiting until t={s.window_end_s}s; acknowledgement expected: {bool(best)}")
        self.set_result(s, delivered_any=delivered_any, attempt=s.attempts_made, ack_candidate_contact=contact)

    def _send_escalation(self, s: SOSState):
        plan = s.escalation_plan
        if plan is None or not plan.can_receive_alert:
            s.escalation_state = EscalationState.FAILED
            s.message_status["SIM_EMS"] = MessageStatus.BLOCKED_BY_PRIVACY
            self.log(s, EventType.FAILURE, "escalation recipient not permitted by Privacy Agent")
            return
        st = self.send_message(s, "SIM_EMS", "ESCALATION", "FALLBACK", self.env.fallback_available,
                            plan.can_receive_location)
        if st == MessageStatus.DELIVERED:
            s.escalation_state = EscalationState.DELIVERED
            self.log(s, EventType.ESCALATION, "escalation delivered to SIMULATED emergency service")
        else:
            s.escalation_state = EscalationState.FAILED
            s.failure_count += 1
            self.log(s, EventType.FAILURE, f"escalation delivery failed: {st.value}")
        self.set_result(s, escalation_status=st.value)

    def _send_cancel_notice(self, s: SOSState):
        net = self.call_tool(s, simulate_internet_status,
                             InternetRequest(sequence=self.env.internet_sequence, attempt_index=s.attempts_made))
        for cid in list(s.delivery_times):
            self.send_message(s, cid, "CANCEL_NOTICE", "INTERNET", net.online, False)
        self.set_result(s, cancel_notice_to=list(s.delivery_times))

    def run(self, s: SOSState) -> SOSState:
        self.invoked(s, s.task.value)
        if s.task == Task.SEND:
            self._send_alerts(s)
        elif s.task == Task.SEND_ESCALATION:
            self._send_escalation(s)
        elif s.task == Task.SEND_CANCEL_NOTICE:
            self._send_cancel_notice(s)
        return s
