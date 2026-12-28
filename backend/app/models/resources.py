"""Resource and population data structures."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Resources(BaseModel):
    """Tracked stockpile metrics for a civilization.

    energy_output_watts represents sustained harnessed power (P) used to
    compute the continuous Sagan Kardashev score.
    """

    food: float = Field(default=120.0, ge=0.0)
    water: float = Field(default=120.0, ge=0.0)
    wood: float = Field(default=40.0, ge=0.0)
    stone: float = Field(default=30.0, ge=0.0)
    materials: float = Field(default=80.0, ge=0.0)
    knowledge: float = Field(default=5.0, ge=0.0)
    storage_capacity: float = Field(default=500.0, gt=0.0)
    energy_output_watts: float = Field(default=1.0e8, gt=0.0)


class Population(BaseModel):
    """Demographic summary for a civilization."""

    total: int = Field(default=100, ge=0)
    growth_rate: float = Field(default=0.025, ge=-0.5, le=0.5)
    health: float = Field(default=0.85, ge=0.0, le=1.0)
    carrying_capacity: int = Field(default=5_000, ge=1)
