"""Remaining simulated tools: cancellation, event recording, and the environment container."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from tools.mock_gps import LocationMode
from workflow.state import CancellationState, EventRecord, EventType

SIM_START = datetime(2026, 1, 1, 10, 0, 0)  # fixed fake start so logs are reproducible


# ------------------------------------------------------------------ cancellation tool
class CancellationRequest(BaseModel):
    requested_at_s: float
    confirmed: bool            # simulated confirmation (e.g. PIN / second tap)


class CancellationResult(BaseModel):
    ok: bool = True
    error: Optional[str] = None
    accepted: bool = False
    state: CancellationState = CancellationState.NONE
    reason: str = ""


def simulate_cancellation(request: CancellationRequest) -> CancellationResult:
    """TOOL: apply the (simulated) cancel confirmation rule.

    A cancel request is only accepted when it was confirmed. An unconfirmed
    request is rejected so a coerced / accidental tap cannot silently stop an SOS.
    """
    try:
        if request.confirmed:
            return CancellationResult(accepted=True, state=CancellationState.CANCELLED,
                                      reason="cancel confirmed")
        return CancellationResult(accepted=False, state=CancellationState.REJECTED_UNCONFIRMED,
                                  reason="cancel requested but NOT confirmed -> SOS continues")
    except Exception as exc:
        return CancellationResult(ok=False, error=str(exc))


# ------------------------------------------------------------------ event recording tool
def format_timestamp(sim_time_s: float) -> str:
    return (SIM_START + timedelta(seconds=sim_time_s)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def record_event(events: List[EventRecord], *, sim_time_s: float, actor: str,
                 event_type: EventType, message: str,
                 data: Optional[Dict[str, Any]] = None) -> EventRecord:
    """TOOL: append one readable event to the log (and return it). Never stores real personal data."""
    try:
        rec = EventRecord(seq=len(events) + 1, timestamp=format_timestamp(sim_time_s),
                          sim_time_s=round(sim_time_s, 3), actor=actor, event_type=event_type,
                          message=message, data=data or {})
    except Exception as exc:  # logging must never crash the workflow
        rec = EventRecord(seq=len(events) + 1, timestamp=format_timestamp(0), sim_time_s=0.0,
                          actor="record_event", event_type=EventType.FAILURE,
                          message=f"could not record event: {exc}")
    events.append(rec)
    return rec


# ------------------------------------------------------------------ environment
class SimEnvironment(BaseModel):
    """The injected 'world' for one run. The same object type feeds all 3 approaches."""
    location_sequence: List[LocationMode] = Field(default_factory=lambda: [LocationMode.AVAILABLE])
    internet_sequence: List[bool] = Field(default_factory=lambda: [True])
    ack_delays_s: Dict[str, Optional[float]] = Field(default_factory=dict)
    drop_attempts: List[int] = Field(default_factory=list)
    fallback_available: bool = True
    _reading_counter: int = 0
    _check_counter: int = 0

    def begin_check(self) -> tuple[int, LocationMode]:
        """Start one location CHECK (a check may take several readings).
        The injected mode depends on the check number, so every approach sees the same
        'world' however many samples it takes per check."""
        idx = self._check_counter
        self._check_counter += 1
        return idx, self.location_sequence[min(idx, len(self.location_sequence) - 1)]

    def next_reading_index(self) -> int:
        """Global reading counter (used so a 'changing' device keeps drifting)."""
        idx = self._reading_counter
        self._reading_counter += 1
        return idx

    def mode_at(self, check_index: int) -> LocationMode:
        """Ground truth for a check. Used ONLY by the evaluator, never by agents."""
        return self.location_sequence[min(check_index, len(self.location_sequence) - 1)]
