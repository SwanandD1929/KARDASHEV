"""Environmental simulation models: seasons, climate zones, disasters, and clock."""

from __future__ import annotations

from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, Field


class Season(str, Enum):
    SPRING = "Spring"
    SUMMER = "Summer"
    AUTUMN = "Autumn"
    WINTER = "Winter"


class ClimateZone(str, Enum):
    POLAR = "Polar"
    ALPINE = "Alpine"
    ARID = "Arid"
    TEMPERATE = "Temperate"
    SUBTROPICAL = "Subtropical"
    TROPICAL = "Tropical"


class DisasterType(str, Enum):
    DROUGHT = "Drought"
    FLOOD = "Flood"
    WILDFIRE = "Wildfire"
    COLD_SNAP = "Cold Snap"
    EARTHQUAKE = "Earthquake"
    STORM = "Storm"


class DisasterEvent(BaseModel):
    """Validated natural disaster event with bounded environmental effects."""

    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    tick: int = Field(ge=0)
    year: int = Field(ge=0)
    season: Season
    disaster_type: DisasterType
    severity: float = Field(ge=0.1, le=1.0)
    epicenter_x: int = Field(ge=0)
    epicenter_y: int = Field(ge=0)
    radius: int = Field(default=2, ge=1, le=10)
    affected_tiles: int = Field(default=0, ge=0)
    affected_civilizations: list[str] = Field(default_factory=list)
    effects_summary: str = Field(default="", max_length=320)
    validated: bool = True


class SimulationClock(BaseModel):
    """Simulation timekeeping and playback control state."""

    tick: int = Field(default=0, ge=0)
    year: int = Field(default=0, ge=0)
    season: Season = Season.SPRING
    years_per_tick: int = Field(default=1, ge=1, le=1000)
    ticks_per_season: int = Field(default=1, ge=1, le=20)
    paused: bool = True
    speed_ticks_per_sec: float = Field(default=1.0, ge=0.25, le=10.0)


class ClockUpdateRequest(BaseModel):
    """Payload to pause/resume or adjust simulation playback speed."""

    paused: bool | None = None
    speed_ticks_per_sec: float | None = Field(default=None, ge=0.25, le=10.0)


class EnvironmentState(BaseModel):
    """Aggregate planetary environment snapshot for a world."""

    global_mean_temp_c: float = 15.0
    global_mean_rainfall_mm: float = 900.0
    season: Season = Season.SPRING
    seasonal_temp_offset_c: float = 0.0
    seasonal_rainfall_multiplier: float = 1.0
    climate_distribution: dict[str, int] = Field(default_factory=dict)
    active_disasters: list[DisasterEvent] = Field(default_factory=list)
    recent_disasters: list[DisasterEvent] = Field(default_factory=list)
