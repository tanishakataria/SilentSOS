"""Small helper base class shared by all agents (and both baselines)."""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from tools.mock_messaging import AlertRequest, build_alert_body, send_simulated_alert
from tools.simulation_tools import SimEnvironment, record_event
from workflow.state import (AlertRecord, DisclosureRecord, EventType, InfoType, MessageStatus,
                            SOSState)

# Simulated time costs (seconds) so latency can be measured reproducibly.
PRIVACY_COST_S = 0.2
SAFETY_COST_S = 0.1
CANCEL_GRACE_S = 3.0  # cancel countdown before the first alert (same for all 3 approaches)


class AgentBase:
    name = "Agent"

    def __init__(self, env: SimEnvironment):
        self.env = env

    # --- logging -------------------------------------------------------
    def log(self, s: SOSState, etype: EventType, message: str, data: Optional[Dict[str, Any]] = None):
        return record_event(s.event_logs, sim_time_s=s.sim_time_s, actor=self.name,
                            event_type=etype, message=message, data=data)

    def invoked(self, s: SOSState, task: str):
        self.log(s, EventType.AGENT_INVOKED, f"{self.name} started task {task}")

    def call_tool(self, s: SOSState, tool: Callable, request):
        """Call a tool, log the call, and log a FAILURE if the tool reports an error."""
        result = tool(request)
        self.log(s, EventType.TOOL_CALLED, f"tool {tool.__name__} called", {"ok": getattr(result, "ok", True)})
        if not getattr(result, "ok", True):
            s.failure_count += 1
            self.log(s, EventType.FAILURE, f"tool {tool.__name__} failed: {result.error}")
        return result

    def set_result(self, s: SOSState, **data):
        s.agent_results[self.name] = data

    # --- shared messaging wrapper (same code path for all three approaches) --
    def send_message(self, s: SOSState, recipient_id: str, kind: str, channel: str, available: bool,
                  allow_location: bool) -> MessageStatus:
        """Send one message. Location is added only if `allow_location` is True (decided by the caller's privacy logic)."""
        include = allow_location and s.location.latitude is not None
        label = location_label(s.location.status) if include else "NONE"
        body = build_alert_body(kind, label, s.location.latitude, s.location.longitude, include)
        res = self.call_tool(s, send_simulated_alert, AlertRequest(
            recipient_id=recipient_id, kind=kind, channel=channel, channel_available=available,
            attempt_no=s.attempts_made, drop_attempts=self.env.drop_attempts, body=body))
        s.sim_time_s += res.latency_s
        status = res.status
        s.message_status[recipient_id] = status
        s.alerts.append(AlertRecord(
            kind=kind, recipient_id=recipient_id, attempt_no=s.attempts_made, channel=channel, status=status,
            sim_time_s=round(s.sim_time_s, 3), latency_s=res.latency_s, location_label=label,
            latitude=s.location.latitude if include else None, longitude=s.location.longitude if include else None,
            location_reading_index=s.location.reading_index if include else None))
        self.log(s, EventType.ALERT_ATTEMPT, f"{kind} to {recipient_id}: {status.value}",
                 {"attempt": s.attempts_made, "location_label": label})
        if status == MessageStatus.DELIVERED and kind in ("ALERT", "ESCALATION"):
            ch = "ALERT" if kind == "ALERT" else "ESCALATION"
            s.disclosure_log.append(DisclosureRecord(recipient_id=recipient_id, info_type=InfoType.SOS_STATUS,
                                                     channel=ch, sim_time_s=s.sim_time_s))
            if include:
                s.disclosure_log.append(DisclosureRecord(recipient_id=recipient_id, info_type=InfoType.LOCATION,
                                                         channel=ch, sim_time_s=s.sim_time_s))
        return status


def location_label(status) -> str:
    """How a location must be described in any outgoing message."""
    from workflow.state import LocationStatus
    return {LocationStatus.AVAILABLE: "CURRENT", LocationStatus.CHANGING: "CHANGING",
            LocationStatus.STALE: "LAST_KNOWN_STALE"}.get(status, "NONE")
