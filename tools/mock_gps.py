"""Simulated GPS tool. Synthetic coordinates only - no real location is ever read."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel

BASE_LAT, BASE_LON = 10.0000, 20.0000  # fictional place
CHANGING_STEP_DEG = 0.0008             # how far a "moving" device drifts per reading
STALE_AGE_S = 300.0                    # age reported for a stale fix


class LocationMode(str, Enum):
    """What the SIMULATOR injects (ground truth)."""
    AVAILABLE = "AVAILABLE"
    CHANGING = "CHANGING"
    STALE = "STALE"
    UNAVAILABLE = "UNAVAILABLE"


class LocationRequest(BaseModel):
    mode: LocationMode
    reading_index: int = 0


class LocationReading(BaseModel):
    ok: bool = True
    error: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    age_seconds: Optional[float] = None   # raw age of the fix; agents interpret it
    reading_index: int = 0
    latency_s: float = 0.5


def get_simulated_location(request: LocationRequest) -> LocationReading:
    """TOOL: return ONE raw synthetic GPS reading.

    The tool returns raw data only (coordinates + age). It does NOT say whether the
    data is good enough - deciding that is the Location Agent's job.
    UNAVAILABLE returns no coordinates at all (nothing is invented).
    """
    try:
        i = request.reading_index
        mode = LocationMode(request.mode)
        if mode == LocationMode.UNAVAILABLE:
            return LocationReading(reading_index=i, latency_s=0.5)
        if mode == LocationMode.AVAILABLE:
            return LocationReading(latitude=BASE_LAT, longitude=BASE_LON, age_seconds=1.0, reading_index=i)
        if mode == LocationMode.STALE:
            return LocationReading(latitude=BASE_LAT, longitude=BASE_LON, age_seconds=STALE_AGE_S, reading_index=i)
        # CHANGING: every reading is a bit further away
        return LocationReading(latitude=round(BASE_LAT + CHANGING_STEP_DEG * i, 6),
                               longitude=round(BASE_LON + CHANGING_STEP_DEG * i, 6),
                               age_seconds=1.0, reading_index=i)
    except Exception as exc:
        return LocationReading(ok=False, error=f"gps tool error: {exc}", reading_index=request.reading_index)
