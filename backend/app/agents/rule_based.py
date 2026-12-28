"""Deterministic survival-oriented rule-based agent (no external LLM dependency)."""

from __future__ import annotations

from dataclasses import dataclass

from app.agents.base import AgentProvider
from app.models.civilization import AgentAction, AgentDecision, Civilization
from app.models.world import WorldState


@dataclass(frozen=True)
class RuleBasedPolicyConfig:
    """Configurable decision thresholds for the survival rule-based agent."""

    estimated_food_per_capita: float = 0.25
    estimated_water_per_capita: float = 0.30
    critical_water_ticks: float = 3.0
    critical_food_ticks: float = 3.0
    target_wood_reserve: float = 65.0
    target_stone_reserve: float = 55.0
    comfortable_water_ticks: float = 4.5
    comfortable_food_ticks: float = 4.5
    expand_capacity_ratio: float = 0.78


class RuleBasedAgentProvider(AgentProvider):
    """Survival-first heuristic controller returning structured AgentDecision proposals."""

    provider_name = "rule_based"

    def __init__(self, config: RuleBasedPolicyConfig | None = None) -> None:
        self._config = config or RuleBasedPolicyConfig()

    def decide(self, world: WorldState, civilization: Civilization) -> AgentDecision:
        cfg = self._config
        if not civilization.is_alive or civilization.population.total <= 0:
            return AgentDecision(
                action=AgentAction.CONSERVE,
                intensity=0.1,
                rationale="Civilization has collapsed; no active population remains.",
            )

        pop = civilization.population.total
        capacity = max(civilization.population.carrying_capacity, 1)
        water_need = max(1.0, pop * cfg.estimated_water_per_capita)
        food_need = max(1.0, pop * cfg.estimated_food_per_capita)

        water = civilization.resources.water
        food = civilization.resources.food
        wood = civilization.resources.wood
        stone = civilization.resources.stone
        materials = civilization.resources.materials
        nearby = civilization.nearby_resources

        # Priority 1: Critical water shortage.
        if water < water_need * cfg.critical_water_ticks or civilization.water_shortage_ticks > 0:
            return AgentDecision(
                action=AgentAction.COLLECT_WATER,
                intensity=0.95,
                rationale="Water reserves are critically low; prioritizing freshwater collection.",
            )

        # Priority 2: Critical food shortage.
        if food < food_need * cfg.critical_food_ticks or civilization.food_shortage_ticks > 0:
            return AgentDecision(
                action=AgentAction.GATHER_FOOD,
                intensity=0.95,
                rationale="Food reserves are critically low; prioritizing food gathering.",
            )

        # Priority 3: Build construction reserves (wood & stone) if available nearby.
        if wood < cfg.target_wood_reserve and nearby.get("wood", 10.0) > 0.0:
            return AgentDecision(
                action=AgentAction.GATHER_WOOD,
                intensity=0.80,
                rationale="Food and water secure; replenishing timber reserves.",
            )

        if stone < cfg.target_stone_reserve and nearby.get("stone", 10.0) > 0.0:
            return AgentDecision(
                action=AgentAction.GATHER_STONE,
                intensity=0.75,
                rationale="Food and water secure; quarrying stone for settlement durability.",
            )

        # Priority 4: Expand habitat & storage when approaching capacity.
        if pop >= capacity * cfg.expand_capacity_ratio and materials >= 15.0:
            return AgentDecision(
                action=AgentAction.EXPAND,
                intensity=0.75,
                rationale="Approaching carrying capacity; expanding settlement and storage.",
            )

        # Priority 5: Long-term technological and Kardashev progression during surplus.
        if water >= water_need * cfg.comfortable_water_ticks and food >= food_need * cfg.comfortable_food_ticks:
            if (world.tick + civilization.tech_level) % 3 == 0 and materials >= 8.0:
                return AgentDecision(
                    action=AgentAction.HARVEST_ENERGY,
                    intensity=0.80,
                    rationale="Resources abundant; scaling energy generation along the Kardashev curve.",
                )
            return AgentDecision(
                action=AgentAction.RESEARCH,
                intensity=0.75,
                rationale="Surplus food and water enable sustained scientific research.",
            )

        return AgentDecision(
            action=AgentAction.CONSERVE,
            intensity=0.55,
            rationale="Consolidating reserves to preserve stability.",
        )
