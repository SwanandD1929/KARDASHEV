"""Scientific constants and Kardashev Scale calculations."""

from __future__ import annotations

import math

from app.models.civilization import Era, KardashevType

# Carl Sagan's continuous Kardashev formula: K = (log10(P) - 6) / 10
# P is sustained harnessed power in Watts.
TYPE_I_WATTS = 1.0e16
TYPE_II_WATTS = 1.0e26
TYPE_III_WATTS = 1.0e36

ERA_THRESHOLDS: list[tuple[Era, int, float]] = [
    (Era.GALACTIC_TYPE_III, 25, TYPE_III_WATTS),
    (Era.STELLAR_TYPE_II, 18, TYPE_II_WATTS),
    (Era.PLANETARY_TYPE_I, 12, TYPE_I_WATTS),
    (Era.INFORMATION_AGE, 8, 1.0e13),
    (Era.INDUSTRIAL_AGE, 5, 1.0e12),
    (Era.AGRICULTURAL_AGE, 2, 1.0e9),
    (Era.STONE_AGE, 0, 0.0),
]


def compute_kardashev_score(energy_output_watts: float) -> float:
    """Return Sagan's continuous Kardashev score rounded to 4 decimals."""
    safe_watts = max(energy_output_watts, 1.0e6)
    return round((math.log10(safe_watts) - 6.0) / 10.0, 4)


def classify_kardashev_type(kardashev_score: float) -> KardashevType:
    """Classify a continuous Kardashev score into a discrete tier."""
    if kardashev_score >= 3.0:
        return KardashevType.TYPE_III
    if kardashev_score >= 2.0:
        return KardashevType.TYPE_II
    if kardashev_score >= 1.0:
        return KardashevType.TYPE_I
    return KardashevType.PRE_TYPE_I


def determine_era(tech_level: int, energy_output_watts: float) -> Era:
    """Determine the civilization era from tech level and power output."""
    for era, min_tech, min_watts in ERA_THRESHOLDS:
        if tech_level >= min_tech and energy_output_watts >= min_watts:
            return era
    return Era.STONE_AGE


def knowledge_required_for_next_tech(current_tech_level: int) -> float:
    """Knowledge threshold required to advance to the next tech level."""
    return 25.0 * (1.45 ** max(current_tech_level, 0))
