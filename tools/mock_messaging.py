"""Simulated internet + messaging tools. No real messaging API is ever called."""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from workflow.state import MessageStatus

DELIVERED_LATENCY_S = 1.0
FAILED_LATENCY_S = 0.5


# ------------------------------------------------------------------ internet
class InternetRequest(BaseModel):
    sequence: List[bool]        # injected: online/offline per send attempt (last value repeats)
    attempt_index: int = 0


class InternetStatus(BaseModel):
    ok: bool = True
    error: Optional[str] = None
    online: bool = False


def simulate_internet_status(request: InternetRequest) -> InternetStatus:
    """TOOL: is the (simulated) internet up for this send attempt?"""
    try:
        if not request.sequence:
            return InternetStatus(ok=False, error="empty internet schedule", online=False)
        idx = min(max(request.attempt_index, 0), len(request.sequence) - 1)
        return InternetStatus(online=bool(request.sequence[idx]))
    except Exception as exc:
        return InternetStatus(ok=False, error=str(exc), online=False)


# ------------------------------------------------------------------ alert sending
class AlertRequest(BaseModel):
    recipient_id: str
    kind: str = "ALERT"             # ALERT | ESCALATION | CANCEL_NOTICE
    channel: str = "INTERNET"       # INTERNET | FALLBACK
    channel_available: bool = True  # internet up (INTERNET) / fallback exists (FALLBACK)
    attempt_no: int = 0
    drop_attempts: List[int] = Field(default_factory=list)  # injected silent delivery failures
    body: str = ""                  # contains no personal data


class AlertResult(BaseModel):
    ok: bool = True
    error: Optional[str] = None
    status: MessageStatus = MessageStatus.NOT_SENT
    latency_s: float = FAILED_LATENCY_S


def send_simulated_alert(request: AlertRequest) -> AlertResult:
    """TOOL: pretend to send a message. Returns delivery status + simulated latency."""
    try:
        if not request.recipient_id:
            return AlertResult(ok=False, error="missing recipient", status=MessageStatus.NOT_SENT)
        if not request.channel_available:
            st = (MessageStatus.FAILED_NO_INTERNET if request.channel == "INTERNET"
                  else MessageStatus.FAILED_CHANNEL_UNAVAILABLE)
            return AlertResult(status=st, latency_s=FAILED_LATENCY_S)
        if request.kind == "ALERT" and request.attempt_no in request.drop_attempts:
            return AlertResult(status=MessageStatus.FAILED_CHANNEL_ERROR, latency_s=FAILED_LATENCY_S)
        return AlertResult(status=MessageStatus.DELIVERED, latency_s=DELIVERED_LATENCY_S)
    except Exception as exc:
        return AlertResult(ok=False, error=str(exc), status=MessageStatus.NOT_SENT)


# ------------------------------------------------------------------ acknowledgement
class AckRequest(BaseModel):
    contact_id: str
    ack_delay_s: Optional[float]     # injected: seconds after first delivery; None = never
    first_delivery_time_s: float
    window_end_s: float


class AckResult(BaseModel):
    ok: bool = True
    error: Optional[str] = None
    acknowledged: bool = False
    ack_time_s: Optional[float] = None


def simulate_acknowledgement(request: AckRequest) -> AckResult:
    """TOOL: did this contact acknowledge before the wait window closed?"""
    try:
        if request.ack_delay_s is None:
            return AckResult()
        t = request.first_delivery_time_s + request.ack_delay_s
        if t <= request.window_end_s:
            return AckResult(acknowledged=True, ack_time_s=round(t, 3))
        return AckResult()
    except Exception as exc:
        return AckResult(ok=False, error=str(exc))


# ------------------------------------------------------------------ payload helper
def build_alert_body(kind: str, label: str, lat: Optional[float], lon: Optional[float],
                     include_location: bool) -> str:
    """Human-readable simulated message. Coordinates are synthetic."""
    head = {"ALERT": "SIMULATED SOS ALERT", "ESCALATION": "SIMULATED SOS ESCALATION",
            "CANCEL_NOTICE": "SIMULATED SOS CANCELLED - no action needed"}[kind]
    if kind == "CANCEL_NOTICE" or not include_location or label == "NONE":
        return head + (" | location: not shared/unavailable" if kind != "CANCEL_NOTICE" else "")
    return f"{head} | location[{label}]: {lat}, {lon}"
