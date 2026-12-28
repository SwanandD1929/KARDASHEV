"""World state, stepping, generation, civilization events, and historical snapshot models."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, Field

from app.models.civilization import AgentDecision, Civilization, Era, SurvivalStatus
from app.models.environment import DisasterEvent, EnvironmentState, Season, SimulationClock
from app.models.geography import WorldMapMetadata


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


DEFAULT_CIVILIZATION_NAMES: list[str] = [
    "Aurelia",
    "Solari",
    "Valeria",
    "Khoros",
    "Lyra",
    "Helios",
    "Thalassa",
    "Orionis",
    "Eryndor",
    "Calypso",
    "Zephyria",
    "Astral",
]


class CivilizationEventType(str, Enum):
    RESOURCE_GATHERED = "resource_gathered"
    FOOD_SHORTAGE = "food_shortage"
    WATER_SHORTAGE = "water_shortage"
    POPULATION_GROWTH = "population_growth"
    POPULATION_DECLINE = "population_decline"
    CIVILIZATION_COLLAPSE = "civilization_collapse"
    TECH_ADVANCEMENT = "tech_advancement"
    ACTION_REDIRECTED = "action_redirected"


class CivilizationEvent(BaseModel):
    """Structured historical event emitted by a civilization during a simulation tick."""

    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    tick: int = Field(ge=0)
    year: int = Field(ge=0)
    season: Season = Season.SPRING
    civilization_id: str
    civilization_name: str
    event_type: CivilizationEventType
    severity: str = Field(default="info", pattern="^(info|warning|critical)$")
    message: str = Field(max_length=320)


class CivilizationTickLog(BaseModel):
    """Immutable record of one civilization's validated decision and outcome."""

    civilization_id: str
    civilization_name: str
    proposed_decision: AgentDecision
    executed_action: str
    accepted: bool
    note: str
    population_after: int
    food_after: float = 0.0
    water_after: float = 0.0
    wood_after: float = 0.0
    stone_after: float = 0.0
    stability_after: float = 0.85
    survival_status_after: SurvivalStatus = SurvivalStatus.HEALTHY
    gathered: dict[str, float] = Field(default_factory=dict)
    consumed: dict[str, float] = Field(default_factory=dict)
    energy_watts_after: float
    kardashev_score_after: float
    era_after: Era


class TickSnapshot(BaseModel):
    """Persisted record of a completed simulation tick."""

    world_id: str
    tick: int
    year: int
    season: Season = Season.SPRING
    timestamp: datetime = Field(default_factory=utc_now)
    events: list[CivilizationTickLog] = Field(default_factory=list)
    civilization_events: list[CivilizationEvent] = Field(default_factory=list)
    disasters: list[DisasterEvent] = Field(default_factory=list)


class WorldState(BaseModel):
    """Full state of a simulated universe (tiles served via /map or /tiles)."""

    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    name: str = Field(min_length=1, max_length=80)
    seed: int = Field(default=42)
    width: int = Field(default=40, ge=8, le=120)
    height: int = Field(default=24, ge=8, le=80)
    tick: int = Field(default=0, ge=0)
    year: int = Field(default=0, ge=0)
    years_per_tick: int = Field(default=1, ge=1, le=1000)
    clock: SimulationClock = Field(default_factory=SimulationClock)
    environment: EnvironmentState = Field(default_factory=EnvironmentState)
    map_metadata: WorldMapMetadata | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    civilizations: list[Civilization] = Field(default_factory=list)


class WorldSummary(BaseModel):
    """Lightweight world entry for list views."""

    id: str
    name: str
    seed: int
    width: int = 40
    height: int = 24
    tick: int
    year: int
    season: Season = Season.SPRING
    paused: bool = True
    civilization_count: int
    created_at: datetime
    updated_at: datetime


class WorldCreateRequest(BaseModel):
    """Payload to create and procedurally generate a new simulated world."""

    name: str = Field(min_length=1, max_length=80)
    seed: int = Field(default=42)
    width: int = Field(default=40, ge=12, le=96)
    height: int = Field(default=24, ge=10, le=64)
    years_per_tick: int = Field(default=1, ge=1, le=1000)
    ticks_per_season: int = Field(default=1, ge=1, le=12)
    initial_population: int = Field(default=100, ge=10, le=100_000_000)
    civilization_count: int | None = Field(default=None, ge=0, le=12)
    initial_civilizations: list[str] | None = Field(default=None, max_length=12)


class WorldStepRequest(BaseModel):
    """Payload to advance simulation time by one or more ticks."""

    ticks: int = Field(default=1, ge=1, le=100)
