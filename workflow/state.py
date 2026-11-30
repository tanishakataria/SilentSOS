"""Shared state and data schemas for Silent SOS (ALL DATA IS SIMULATED).

Every agent reads and writes ONE structured object: `SOSState`.
No agent passes free-text "messages" to another agent - they only change fields
of this state, which makes the workflow easy to test and to explain.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------- enums
class LocationStatus(str, Enum):
    AVAILABLE = "AVAILABLE"      # fresh and stable coordinates
    CHANGING = "CHANGING"        # coordinates moved between two samples
    STALE = "STALE"              # coordinates exist but are too old
    UNAVAILABLE = "UNAVAILABLE"  # no coordinates at all
    UNKNOWN = "UNKNOWN"          # not checked yet


class InfoType(str, Enum):
    """Protected information that needs permission before it is shared."""
    LOCATION = "LOCATION"
    SOS_STATUS = "SOS_STATUS"
    CONTACT_LIST = "CONTACT_LIST"
    ALERT = "ALERT"  # permission to be sent an SOS alert at all


class MessageStatus(str, Enum):
    NOT_SENT = "NOT_SENT"
    DELIVERED = "DELIVERED"
    FAILED_NO_INTERNET = "FAILED_NO_INTERNET"
    FAILED_CHANNEL_ERROR = "FAILED_CHANNEL_ERROR"
    FAILED_CHANNEL_UNAVAILABLE = "FAILED_CHANNEL_UNAVAILABLE"
    BLOCKED_BY_PRIVACY = "BLOCKED_BY_PRIVACY"


class SOSStatus(str, Enum):
    IDLE = "IDLE"
    ACTIVE = "ACTIVE"
    FINISHED = "FINISHED"


class TerminalStatus(str, Enum):
    """The only valid ways a run can end."""
    COMPLETED_ACKNOWLEDGED = "COMPLETED_ACKNOWLEDGED"  # a contact acknowledged
    CANCELLED = "CANCELLED"                            # confirmed cancellation
    ESCALATED = "ESCALATED"                            # escalation message delivered
    ESCALATION_FAILED = "ESCALATION_FAILED"            # policy escalated, channel failed
    NO_ACKNOWLEDGEMENT = "NO_ACKNOWLEDGEMENT"          # (baseline) gave up silently
    DELIVERY_FAILED = "DELIVERY_FAILED"                # (baseline) alert never delivered
    ERROR = "ERROR"                                    # safety net (step budget exceeded)


class CancellationState(str, Enum):
    NONE = "NONE"
    REJECTED_UNCONFIRMED = "REJECTED_UNCONFIRMED"
    CANCELLED = "CANCELLED"


class EscalationState(str, Enum):
    NOT_TRIGGERED = "NOT_TRIGGERED"
    TRIGGERED = "TRIGGERED"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"


class EventType(str, Enum):
    SOS_ACTIVATED = "SOS_ACTIVATED"
    AGENT_INVOKED = "AGENT_INVOKED"
    TOOL_CALLED = "TOOL_CALLED"
    PERMISSION_CHECK = "PERMISSION_CHECK"
    ALERT_ATTEMPT = "ALERT_ATTEMPT"
    ACK_STATUS = "ACK_STATUS"
    RETRY = "RETRY"
    FAILURE = "FAILURE"
    CANCELLATION = "CANCELLATION"
    ESCALATION = "ESCALATION"
    LOCATION = "LOCATION"
    WORKFLOW_COMPLETE = "WORKFLOW_COMPLETE"


class Task(str, Enum):
    """What the Coordinator asks the next agent to do."""
    START = "START"
    LOCATION = "LOCATION"
    REFRESH_LOCATION = "REFRESH_LOCATION"
    PRIVACY_PRESEND = "PRIVACY_PRESEND"
    SAFETY_PRESEND = "SAFETY_PRESEND"
    SEND = "SEND"
    SAFETY_EVAL = "SAFETY_EVAL"
    PRIVACY_ESCALATION = "PRIVACY_ESCALATION"
    SEND_ESCALATION = "SEND_ESCALATION"
    SEND_CANCEL_NOTICE = "SEND_CANCEL_NOTICE"
    DONE = "DONE"


# --------------------------------------------------------------------------- small models
class LocationInfo(BaseModel):
    status: LocationStatus = LocationStatus.UNKNOWN
    latitude: Optional[float] = None   # synthetic only
    longitude: Optional[float] = None  # synthetic only
    age_seconds: Optional[float] = None
    is_current: bool = False           # True ONLY when status == AVAILABLE
    reading_index: Optional[int] = None  # which simulated reading this came from
    note: str = ""


class EventRecord(BaseModel):
    seq: int
    timestamp: str          # readable simulated wall-clock time
    sim_time_s: float       # seconds since SOS activation
    actor: str              # agent / tool name
    event_type: EventType
    message: str
    data: Dict[str, Any] = Field(default_factory=dict)


class AlertRecord(BaseModel):
    """One simulated message (alert, escalation, or cancel notice)."""
    kind: str                       # ALERT | ESCALATION | CANCEL_NOTICE
    recipient_id: str
    attempt_no: int
    channel: str                    # INTERNET | FALLBACK
    status: MessageStatus
    sim_time_s: float               # time the attempt finished
    latency_s: float
    location_label: str = "NONE"    # NONE | CURRENT | CHANGING | LAST_KNOWN_STALE
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_reading_index: Optional[int] = None


class DisclosureRecord(BaseModel):
    """Written every time protected information is actually released."""
    recipient_id: str
    info_type: InfoType
    channel: str                    # ALERT | ESCALATION | INFO_REQUEST
    sim_time_s: float


class PermissionDecision(BaseModel):
    recipient_id: str
    info_type: InfoType
    allowed: bool
    reason: str


class InfoRequest(BaseModel):
    """Injected event: someone asks the system for protected information."""
    requester_id: str
    info_type: InfoType


class CancelRequest(BaseModel):
    """Injected event: the user presses 'cancel' at `at_s` simulated seconds."""
    at_s: float
    confirmed: bool = True  # simulated confirmation (e.g. PIN) given or not


class AckInfo(BaseModel):
    received: bool = False
    contact_id: Optional[str] = None
    ack_time_s: Optional[float] = None
    delayed: bool = False   # arrived only after at least one timeout


class RecipientPlan(BaseModel):
    """Privacy Agent output: what each recipient may receive."""
    recipient_id: str
    can_receive_alert: bool
    can_receive_location: bool
    can_receive_status: bool


# --------------------------------------------------------------------------- THE shared state
class SOSState(BaseModel):
    # identity
    scenario_id: str = "UNSET"
    approach: str = "C_MULTI_AGENT"

    # overall status
    sos_status: SOSStatus = SOSStatus.IDLE
    terminal_status: Optional[TerminalStatus] = None

    # coordinator bookkeeping
    task: Task = Task.START
    next_agent: Optional[str] = None
    last_agent: Optional[str] = None
    node_trace: List[str] = Field(default_factory=list)
    step_count: int = 0

    # simulated environment readings
    location: LocationInfo = Field(default_factory=LocationInfo)
    internet_online: Optional[bool] = None

    # privacy
    contact_permissions: Dict[str, RecipientPlan] = Field(default_factory=dict)
    escalation_plan: Optional[RecipientPlan] = None
    permission_decisions: List[PermissionDecision] = Field(default_factory=list)
    info_requests: List[InfoRequest] = Field(default_factory=list)
    info_requests_handled: bool = False
    disclosure_log: List[DisclosureRecord] = Field(default_factory=list)

    # communication
    message_status: Dict[str, MessageStatus] = Field(default_factory=dict)
    alerts: List[AlertRecord] = Field(default_factory=list)
    delivery_times: Dict[str, float] = Field(default_factory=dict)  # first delivery per contact
    attempts_made: int = 0
    last_attempt_delivered: bool = False
    ack: AckInfo = Field(default_factory=AckInfo)
    ack_candidate_time_s: Optional[float] = None
    window_end_s: Optional[float] = None
    ack_timeouts: int = 0  # how many wait windows ended without an acknowledgement

    # safety / escalation
    retry_count: int = 0
    max_retries: int = 3
    ack_timeout_s: float = 30.0
    retry_backoff_s: float = 5.0
    cancel_request: Optional[CancelRequest] = None
    cancellation_state: CancellationState = CancellationState.NONE
    safety_decision: Optional[str] = None  # PROCEED|CANCEL|ACK|RETRY|ESCALATE
    escalation_state: EscalationState = EscalationState.NOT_TRIGGERED

    # results / logs / time
    agent_results: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    event_logs: List[EventRecord] = Field(default_factory=list)
    sim_time_s: float = 0.0
    started_at: str = ""
    failure_count: int = 0
    error: Optional[str] = None

    # ---- convenience helpers (read-only) ----
    @property
    def escalation_triggered(self) -> bool:
        return self.escalation_state != EscalationState.NOT_TRIGGERED

    @property
    def first_delivery_time_s(self) -> Optional[float]:
        times = [a.sim_time_s for a in self.alerts
                 if a.kind in ("ALERT", "ESCALATION") and a.status == MessageStatus.DELIVERED]
        return min(times) if times else None
