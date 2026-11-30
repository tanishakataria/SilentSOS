"""Safety and Escalation Agent: deterministic policies only.

POLICY (written out so it can be explained in the course evaluation):
  P1  A *confirmed* cancel request that arrives before the first alert (during the
      short cancel countdown) stops the SOS.
  P2  A *confirmed* cancel request that arrives while waiting also stops the SOS
      (contacts already alerted then get a cancel notice).
  P3  An UNCONFIRMED cancel request is rejected; the SOS continues.
  P4  The first acknowledgement ends the SOS successfully.
  P5  If the wait window ends with no acknowledgement (or nothing was delivered)
      and retries remain -> RETRY (after a back-off if nothing was delivered).
  P6  If retries are exhausted -> ESCALATE to the simulated emergency service.
The agent never decides that "a crime happened" or who is dangerous. Escalation is
triggered ONLY by P6 (failed communication), never by guesses about a threat.
"""
from __future__ import annotations

from agents.base import CANCEL_GRACE_S, SAFETY_COST_S, AgentBase
from tools.simulation_tools import CancellationRequest, simulate_cancellation
from workflow.state import (AckInfo, CancellationState, EscalationState, EventType, SOSState, Task)


class SafetyAgent(AgentBase):
    name = "SafetyEscalationAgent"

    def _try_cancel(self, s: SOSState) -> bool:
        """Apply P1/P2/P3. Returns True if the SOS is cancelled."""
        req = s.cancel_request
        res = self.call_tool(s, simulate_cancellation,
                             CancellationRequest(requested_at_s=req.at_s, confirmed=req.confirmed))
        if res.accepted:
            s.cancellation_state = CancellationState.CANCELLED
            s.sim_time_s = max(s.sim_time_s, req.at_s)
            self.log(s, EventType.CANCELLATION, "cancellation confirmed -> SOS stops", {"at_s": req.at_s})
            return True
        s.cancellation_state = CancellationState.REJECTED_UNCONFIRMED
        self.log(s, EventType.CANCELLATION, res.reason, {"at_s": req.at_s})
        return False

    def run(self, s: SOSState) -> SOSState:
        self.invoked(s, s.task.value)
        s.sim_time_s += SAFETY_COST_S
        can_check_cancel = (s.cancel_request is not None
                            and s.cancellation_state != CancellationState.REJECTED_UNCONFIRMED)
        if s.task == Task.SAFETY_PRESEND:
            s.sim_time_s += CANCEL_GRACE_S
            self.log(s, EventType.TOOL_CALLED, f"cancel countdown of {CANCEL_GRACE_S}s")
            if can_check_cancel and s.cancel_request.at_s <= s.sim_time_s and self._try_cancel(s):
                s.safety_decision = "CANCEL"
            else:
                s.safety_decision = "PROCEED"
        else:  # SAFETY_EVAL after one send attempt
            horizon = (s.ack_candidate_time_s if s.ack_candidate_time_s is not None
                       else (s.window_end_s if s.window_end_s is not None else s.sim_time_s))
            if can_check_cancel and s.cancel_request.at_s <= horizon and self._try_cancel(s):
                s.safety_decision = "CANCEL"
            elif s.ack_candidate_time_s is not None:
                s.sim_time_s = max(s.sim_time_s, s.ack_candidate_time_s)
                contact = s.agent_results.get("CommunicationAgent", {}).get("ack_candidate_contact")
                s.ack = AckInfo(received=True, contact_id=contact, ack_time_s=s.ack_candidate_time_s,
                                delayed=s.ack_timeouts > 0)
                self.log(s, EventType.ACK_STATUS,
                         f"acknowledgement received from {contact}" + (" (DELAYED)" if s.ack.delayed else ""))
                s.safety_decision = "ACK"
            else:
                if s.last_attempt_delivered:
                    s.ack_timeouts += 1
                    s.sim_time_s = max(s.sim_time_s, s.window_end_s)
                    self.log(s, EventType.ACK_STATUS, "acknowledgement TIMEOUT")
                else:
                    s.sim_time_s += s.retry_backoff_s  # nothing delivered: wait before retrying
                if s.retry_count < s.max_retries:
                    s.safety_decision = "RETRY"
                else:
                    s.safety_decision = "ESCALATE"
                    s.escalation_state = EscalationState.TRIGGERED
                    self.log(s, EventType.ESCALATION,
                             f"policy P6: retry limit ({s.max_retries}) reached without acknowledgement -> escalate")
        self.set_result(s, decision=s.safety_decision)
        return s
