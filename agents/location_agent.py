"""Location Agent: turns raw simulated GPS readings into a trustworthy status."""
from __future__ import annotations

from agents.base import AgentBase
from tools.mock_gps import LocationRequest, get_simulated_location
from workflow.state import EventType, LocationInfo, LocationStatus, SOSState

STALE_AFTER_S = 60.0         # a fix older than this is never "current"
MOVE_THRESHOLD_DEG = 0.0002  # movement between two samples that counts as "changing"
SAMPLES_PER_CHECK = 2


class LocationAgent(AgentBase):
    name = "LocationAgent"

    @staticmethod
    def classify(readings) -> LocationInfo:
        """Deterministic rules. Never invents coordinates, never calls stale data current."""
        valid = [r for r in readings if r.ok and r.latitude is not None and r.longitude is not None]
        last_idx = readings[-1].reading_index if readings else None
        if not valid:
            return LocationInfo(status=LocationStatus.UNAVAILABLE, reading_index=last_idx,
                                note="no coordinates received; nothing was invented")
        latest = valid[-1]
        base = dict(latitude=latest.latitude, longitude=latest.longitude,
                    age_seconds=latest.age_seconds, reading_index=latest.reading_index)
        if latest.age_seconds is None or latest.age_seconds > STALE_AFTER_S:
            return LocationInfo(status=LocationStatus.STALE, is_current=False,
                                note=f"fix is older than {STALE_AFTER_S:.0f}s: last known only", **base)
        if len(valid) >= 2:
            moved = max(abs(valid[-1].latitude - valid[0].latitude),
                        abs(valid[-1].longitude - valid[0].longitude))
            if moved > MOVE_THRESHOLD_DEG:
                return LocationInfo(status=LocationStatus.CHANGING, is_current=False,
                                    note="position changed between samples: latest position only", **base)
        return LocationInfo(status=LocationStatus.AVAILABLE, is_current=True, note="fresh and stable", **base)

    def run(self, s: SOSState) -> SOSState:
        self.invoked(s, s.task.value)
        readings = []
        check_idx, mode = self.env.begin_check()
        for _ in range(SAMPLES_PER_CHECK):
            idx = self.env.next_reading_index()
            r = self.call_tool(s, get_simulated_location, LocationRequest(mode=mode, reading_index=idx))
            s.sim_time_s += r.latency_s
            readings.append(r)
        s.location = self.classify(readings)
        s.location.reading_index = check_idx  # = which location CHECK this came from
        self.log(s, EventType.LOCATION, f"location status = {s.location.status.value}",
                 {"is_current": s.location.is_current, "has_coordinates": s.location.latitude is not None})
        self.set_result(s, status=s.location.status.value, is_current=s.location.is_current)
        return s
