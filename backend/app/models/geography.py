"""Geographical tile, terrain, resource deposit, and world map models."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from app.models.environment import ClimateZone


class TerrainType(str, Enum):
    DEEP_OCEAN = "deep_ocean"
    OCEAN = "ocean"
    COAST = "coast"
    LAKE = "lake"
    RIVER = "river"
    PLAINS = "plains"
    FOREST = "forest"
    HILLS = "hills"
    MOUNTAIN = "mountain"
    DESERT = "desert"
    TUNDRA = "tundra"
    SNOW = "snow"


class ResourceType(str, Enum):
    WOOD = "wood"
    STONE = "stone"
    IRON = "iron"
    COPPER = "copper"
    COAL = "coal"
    FRESHWATER = "freshwater"
    FERTILE_LAND = "fertile_land"


class TileResource(BaseModel):
    """A geographical resource deposit on a map tile."""

    quantity: float = Field(ge=0.0)
    max_quantity: float = Field(ge=0.0)
    availability: float = Field(ge=0.0, le=1.0)
    regeneration_rate: float = Field(default=0.0, ge=0.0)


class Tile(BaseModel):
    """Single cell in the deterministic procedural world grid."""

    x: int = Field(ge=0)
    y: int = Field(ge=0)
    elevation: float = Field(ge=0.0, le=1.0)
    temperature_c: float
    rainfall_mm: float = Field(ge=0.0)
    terrain: TerrainType
    climate_zone: ClimateZone
    has_river: bool = False
    continent_id: int | None = None
    habitability_score: float = Field(default=0.0, ge=0.0, le=1.0)
    resources: dict[ResourceType, TileResource] = Field(default_factory=dict)


class WorldMapMetadata(BaseModel):
    """Lightweight summary metadata for a generated world map."""

    width: int = Field(ge=4, le=160)
    height: int = Field(ge=4, le=120)
    seed: int
    ocean_ratio: float = Field(ge=0.0, le=1.0)
    continent_count: int = Field(ge=0)
    river_count: int = Field(ge=0)
    lake_count: int = Field(ge=0)
    terrain_counts: dict[str, int] = Field(default_factory=dict)
    resource_totals: dict[str, float] = Field(default_factory=dict)


class WorldMap(WorldMapMetadata):
    """Complete procedural map including all grid tiles."""

    tiles: list[Tile] = Field(default_factory=list)
