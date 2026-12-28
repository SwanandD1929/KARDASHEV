"""Configurable parameters for civilization economy, survival, and demographics."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EconomyConfig:
    """Centralized, tweakable economic and demographic simulation constants."""

    # Per-inhabitant resource consumption every simulation tick.
    food_per_capita: float = 0.25
    water_per_capita: float = 0.30

    # Tile-based gathering radius & base yields per unit of action intensity.
    gather_radius: int = 2
    food_gather_base: float = 55.0
    water_gather_base: float = 65.0
    wood_gather_base: float = 32.0
    stone_gather_base: float = 28.0
    passive_forage_food_ratio: float = 0.14
    passive_forage_water_ratio: float = 0.18
    gathering_food_cost: float = 2.0
    gathering_water_cost: float = 2.0

    # Stockpile storage defaults.
    default_storage_capacity: float = 500.0
    storage_per_tech_level: float = 250.0
    storage_per_expand: float = 150.0

    # Population growth & shortage mortality rates (kept gradual and bounded).
    base_growth_rate: float = 0.025
    starvation_mortality_rate: float = 0.12
    dehydration_mortality_rate: float = 0.18
    max_crisis_mortality_rate: float = 0.28

    # Survival & stability thresholds.
    surplus_coverage_ticks: float = 4.0
    struggling_stability_threshold: float = 0.48
    critical_reserve_ticks: float = 2.0

    # Minimum resource costs for non-gathering actions.
    expand_materials_cost: float = 15.0
    energy_materials_cost: float = 8.0
    research_food_cost: float = 20.0
