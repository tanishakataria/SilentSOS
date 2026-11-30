"""Coordinator Agent: owns the workflow. It never talks to the outside world itself;
it looks at the shared state and decides which specialist runs next (hub-and-spoke)."""
from __future__ import annotations

from agents.base import AgentBase
from workflow.state import (EscalationState, EventType, SOSState, SOSStatus, Task, TerminalStatus)

MAX_STEPS = 60  # safety net against infinite loops

LOCATION, PRIVACY, COMM, SAFETY = "location", "privacy", "communication", "safety"


class CoordinatorAgent(AgentBase):
    name = "CoordinatorAgent"

    def _go(self, s: SOSState, agent: str, task: Task):
        s.next_agent, s.task = agent, task
        self.log(s, EventType.AGENT_INVOKED, f"delegating {task.value} -> {agent}")

    def _finish(self, s: SOSState, status: TerminalStatus):
        s.terminal_status, s.sos_status = status, SOSStatus.FINISHED
        s.next_agent, s.task = None, Task.DONE
        self.log(s, EventType.WORKFLOW_COMPLETE, f"workflow finished: {status.value}",
                 {"retries": s.retry_count, "sim_time_s": round(s.sim_time_s, 3)})

    def _after_cancel(self, s: SOSState):
        """Cancelled: tell contacts that were already alerted, otherwise just stop."""
        if s.delivery_times and s.task != Task.SEND_CANCEL_NOTICE:
            self._go(s, COMM, Task.SEND_CANCEL_NOTICE)
        else:
            self._finish(s, TerminalStatus.CANCELLED)

    def run(self, s: SOSState) -> SOSState:
        s.step_count += 1
        last, task = s.last_agent, s.task

        if s.error:  # an agent crashed -> valid, safe terminal state
            self.log(s, EventType.FAILURE, f"agent error handled: {s.error}")
            self._finish(s, TerminalStatus.ERROR)
        elif s.step_count > MAX_STEPS:
            s.error = "step budget exceeded"
            self._finish(s, TerminalStatus.ERROR)
        elif last is None:  # first call = SOS activation
            s.sos_status = SOSStatus.ACTIVE
            self.log(s, EventType.SOS_ACTIVATED, "SIMULATED SOS activated", {"scenario": s.scenario_id})
            self._go(s, LOCATION, Task.LOCATION)
        else:
            res = s.agent_results.get(self._agent_name(last), {})
            self.log(s, EventType.AGENT_INVOKED, f"collected result from {last}: {res}")
            if last == LOCATION:
                if task == Task.LOCATION:
                    self._go(s, PRIVACY, Task.PRIVACY_PRESEND)
                else:  # refresh before a retry
                    self._go(s, COMM, Task.SEND)
            elif last == PRIVACY:
                if task == Task.PRIVACY_PRESEND:
                    self._go(s, SAFETY, Task.SAFETY_PRESEND)
                else:
                    self._go(s, COMM, Task.SEND_ESCALATION)
            elif last == SAFETY:
                d = s.safety_decision
                if d == "PROCEED":
                    self._go(s, COMM, Task.SEND)
                elif d == "CANCEL":
                    self._after_cancel(s)
                elif d == "ACK":
                    self._finish(s, TerminalStatus.COMPLETED_ACKNOWLEDGED)
                elif d == "RETRY":
                    s.retry_count += 1
                    self.log(s, EventType.RETRY, f"retry {s.retry_count}/{s.max_retries}")
                    self._go(s, LOCATION, Task.REFRESH_LOCATION)
                elif d == "ESCALATE":
                    self._go(s, PRIVACY, Task.PRIVACY_ESCALATION)
            elif last == COMM:
                if task == Task.SEND:
                    self._go(s, SAFETY, Task.SAFETY_EVAL)
                elif task == Task.SEND_ESCALATION:
                    ok = s.escalation_state == EscalationState.DELIVERED
                    self._finish(s, TerminalStatus.ESCALATED if ok else TerminalStatus.ESCALATION_FAILED)
                elif task == Task.SEND_CANCEL_NOTICE:
                    self._finish(s, TerminalStatus.CANCELLED)
        return s

    @staticmethod
    def _agent_name(node: str) -> str:
        return {"location": "LocationAgent", "privacy": "PrivacyAgent",
                "communication": "CommunicationAgent", "safety": "SafetyEscalationAgent"}.get(node, node)
