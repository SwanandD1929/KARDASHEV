"""World state, stepping, and historical snapshot models."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field

from app.models.civilization import AgentDecision, Civilization, Era


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class CivilizationTickLog(BaseModel):
    """Immutable record of one civilization's validated decision and outcome."""

    civilization_id: str
    civilization_name: str
    proposed_decision: AgentDecision
    executed_action: str
    accepted: bool
    note: str
    population_after: int
    energy_watts_after: float
    kardashev_score_after: float
    era_after: Era


class TickSnapshot(BaseModel):
    """Persisted record of a completed simulation tick."""

    world_id: str
    tick: int
    year: int
    timestamp: datetime = Field(default_factory=utc_now)
    events: list[CivilizationTickLog] = Field(default_factory=list)


class WorldState(BaseModel):
    """Full state of a simulated universe."""

    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    name: str = Field(min_length=1, max_length=80)
    seed: int = Field(default=42)
    tick: int = Field(default=0, ge=0)
    year: int = Field(default=0, ge=0)
    years_per_tick: int = Field(default=10, ge=1, le=1000)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    civilizations: list[Civilization] = Field(default_factory=list)


class WorldSummary(BaseModel):
    """Lightweight world entry for list views."""

    id: str
    name: str
    seed: int
    tick: int
    year: int
    civilization_count: int
    created_at: datetime
    updated_at: datetime


class WorldCreateRequest(BaseModel):
    """Payload to create a new simulated world."""

    name: str = Field(min_length=1, max_length=80)
    seed: int = Field(default=42)
    years_per_tick: int = Field(default=10, ge=1, le=1000)
    initial_civilizations: list[str] = Field(
        default_factory=lambda: ["Aurelia", "Solari"],
        max_length=12,
    )


class WorldStepRequest(BaseModel):
    """Payload to advance simulation time by one or more ticks."""

    ticks: int = Field(default=1, ge=1, le=100)
