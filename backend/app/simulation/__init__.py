"""Pure, deterministic simulation engine for KARDASHEV."""

from app.simulation.civilization_manager import CivilizationManager
from app.simulation.constants import (
    classify_kardashev_type,
    compute_kardashev_score,
    determine_era,
)
from app.simulation.economy_config import EconomyConfig
from app.simulation.engine import SimulationEngine
from app.simulation.environment import EnvironmentEngine, compute_season
from app.simulation.gathering import gather_from_map, get_accessible_tiles, is_valid_gather_origin
from app.simulation.spawner import find_suitable_spawn_locations, summarize_nearby_resources
from app.simulation.world_generator import WorldGenerator

__all__ = [
    "CivilizationManager",
    "EconomyConfig",
    "EnvironmentEngine",
    "SimulationEngine",
    "WorldGenerator",
    "classify_kardashev_type",
    "compute_kardashev_score",
    "compute_season",
    "determine_era",
    "find_suitable_spawn_locations",
    "gather_from_map",
    "get_accessible_tiles",
    "is_valid_gather_origin",
    "summarize_nearby_resources",
]
