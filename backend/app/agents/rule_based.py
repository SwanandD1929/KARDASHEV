"""Deterministic rule-based agent used as the Milestone 1 baseline policy."""

from __future__ import annotations

from app.agents.base import AgentProvider
from app.models.civilization import AgentAction, AgentDecision, Civilization
from app.models.world import WorldState


class RuleBasedAgentProvider(AgentProvider):
    """Heuristic decision-maker requiring no external API keys or network calls."""

    provider_name = "rule_based"

    def decide(self, world: WorldState, civilization: Civilization) -> AgentDecision:
        food = civilization.resources.food
        materials = civilization.resources.materials
        pop = civilization.population.total
        capacity = max(civilization.population.carrying_capacity, 1)

        if not civilization.is_alive:
            return AgentDecision(
                action=AgentAction.CONSERVE,
                intensity=0.1,
                rationale="No active population remaining.",
            )

        if food < max(45.0, pop * 0.08):
            return AgentDecision(
                action=AgentAction.GATHER_FOOD,
                intensity=0.85,
                rationale="Food reserves are low; prioritizing agricultural output.",
            )

        if pop >= capacity * 0.78 and materials >= 15.0:
            return AgentDecision(
                action=AgentAction.EXPAND,
                intensity=0.75,
                rationale="Approaching carrying capacity; expanding habitat and infrastructure.",
            )

        if (world.tick + civilization.tech_level) % 3 == 0 and materials >= 8.0:
            return AgentDecision(
                action=AgentAction.HARVEST_ENERGY,
                intensity=0.8,
                rationale="Scaling energy generation to advance along the Kardashev curve.",
            )

        if food >= 60.0:
            return AgentDecision(
                action=AgentAction.RESEARCH,
                intensity=0.75,
                rationale="Surplus food supports sustained scientific research.",
            )

        return AgentDecision(
            action=AgentAction.CONSERVE,
            intensity=0.5,
            rationale="Consolidating reserves before the next growth cycle.",
        )
