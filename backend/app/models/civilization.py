"""Civilization, era, Kardashev classification, survival, and agent decision models."""

from __future__ import annotations

from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, Field

from app.models.resources import Population, Resources


class Era(str, Enum):
    STONE_AGE = "Stone Age"
    AGRICULTURAL_AGE = "Agricultural Age"
    INDUSTRIAL_AGE = "Industrial Age"
    INFORMATION_AGE = "Information Age"
    PLANETARY_TYPE_I = "Planetary (Type I)"
    STELLAR_TYPE_II = "Stellar (Type II)"
    GALACTIC_TYPE_III = "Galactic (Type III)"


class KardashevType(str, Enum):
    PRE_TYPE_I = "Pre-Type I"
    TYPE_I = "Type I"
    TYPE_II = "Type II"
    TYPE_III = "Type III"


class SurvivalStatus(str, Enum):
    HEALTHY = "healthy"
    STRUGGLING = "struggling"
    COLLAPSED = "collapsed"


class AgentAction(str, Enum):
    GATHER_FOOD = "gather_food"
    COLLECT_WATER = "collect_water"
    GATHER_WOOD = "gather_wood"
    GATHER_STONE = "gather_stone"
    HARVEST_ENERGY = "harvest_energy"
    RESEARCH = "research"
    EXPAND = "expand"
    CONSERVE = "conserve"


class AgentDecision(BaseModel):
    """Structured JSON proposal emitted by an AI agent."""

    action: AgentAction
    intensity: float = Field(default=0.6, ge=0.1, le=1.0)
    rationale: str = Field(default="", max_length=280)


class Civilization(BaseModel):
    """Complete state of a single civilization at the current world tick."""

    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    world_id: str
    name: str = Field(min_length=1, max_length=80)
    settlement_name: str | None = Field(default=None, max_length=80)
    spawn_x: int | None = Field(default=None, ge=0)
    spawn_y: int | None = Field(default=None, ge=0)
    nearby_resources: dict[str, float] = Field(default_factory=dict)
    is_alive: bool = True
    survival_status: SurvivalStatus = SurvivalStatus.HEALTHY
    stability: float = Field(default=0.85, ge=0.0, le=1.0)
    food_shortage_ticks: int = Field(default=0, ge=0)
    water_shortage_ticks: int = Field(default=0, ge=0)
    last_consumed: dict[str, float] = Field(default_factory=dict)
    last_gathered: dict[str, float] = Field(default_factory=dict)
    era: Era = Era.STONE_AGE
    tech_level: int = Field(default=1, ge=0)
    kardashev_score: float = Field(default=0.2, ge=0.0)
    kardashev_type: KardashevType = KardashevType.PRE_TYPE_I
    ai_provider: str = Field(default="rule_based", max_length=64)
    population: Population = Field(default_factory=Population)
    resources: Resources = Field(default_factory=Resources)
    last_decision: AgentDecision | None = None


class CivilizationCreateRequest(BaseModel):
    """Payload to spawn a new civilization inside an existing world."""

    name: str = Field(min_length=1, max_length=80)
    settlement_name: str | None = Field(default=None, max_length=80)
    ai_provider: str = Field(default="rule_based", max_length=64)
    initial_population: int = Field(default=100, ge=10, le=100_000_000)
    initial_food: float = Field(default=120.0, ge=10.0)
    initial_water: float = Field(default=120.0, ge=10.0)
    initial_wood: float = Field(default=40.0, ge=0.0)
    initial_stone: float = Field(default=30.0, ge=0.0)
    initial_materials: float = Field(default=80.0, ge=0.0)
    initial_energy_watts: float = Field(default=1.0e8, gt=0.0)
    spawn_x: int | None = Field(default=None, ge=0)
    spawn_y: int | None = Field(default=None, ge=0)
