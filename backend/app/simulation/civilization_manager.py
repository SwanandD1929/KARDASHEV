"""Civilization creation, decision validation, and deterministic state updates."""

from __future__ import annotations

import random

from app.models.civilization import (
    AgentAction,
    AgentDecision,
    Civilization,
    CivilizationCreateRequest,
)
from app.models.resources import Population, Resources
from app.models.world import CivilizationTickLog
from app.simulation.constants import (
    classify_kardashev_type,
    compute_kardashev_score,
    determine_era,
    knowledge_required_for_next_tech,
)


class CivilizationManager:
    """Validates AI agent proposals and applies deterministic state transitions."""

    def create_civilization(
        self,
        world_id: str,
        req: CivilizationCreateRequest,
        *,
        nearby_resources: dict[str, float] | None = None,
    ) -> Civilization:
        k_score = compute_kardashev_score(req.initial_energy_watts)
        civ_name = req.name.strip()
        settlement = (req.settlement_name or f"{civ_name} Prime").strip()

        civ = Civilization(
            world_id=world_id,
            name=civ_name,
            settlement_name=settlement,
            spawn_x=req.spawn_x,
            spawn_y=req.spawn_y,
            nearby_resources=nearby_resources or {},
            ai_provider=req.ai_provider,
            tech_level=1,
            kardashev_score=k_score,
            kardashev_type=classify_kardashev_type(k_score),
            era=determine_era(1, req.initial_energy_watts),
            population=Population(
                total=req.initial_population,
                carrying_capacity=max(req.initial_population * 10, 1_000),
            ),
            resources=Resources(
                food=req.initial_food,
                water=req.initial_water,
                materials=req.initial_materials,
                knowledge=5.0,
                energy_output_watts=req.initial_energy_watts,
            ),
        )
        return civ

    def validate_decision(
        self,
        civ: Civilization,
        decision: AgentDecision,
    ) -> tuple[AgentAction, bool, str]:
        """Validate a proposed AgentDecision against current resource constraints.

        Returns (effective_action, accepted, note).
        """
        if not civ.is_alive:
            return AgentAction.CONSERVE, False, "Civilization is extinct."

        if decision.action == AgentAction.EXPAND and civ.resources.materials < 15.0:
            return (
                AgentAction.GATHER_FOOD,
                False,
                "Insufficient materials for expansion (need 15); redirected to gather_food.",
            )

        if decision.action == AgentAction.HARVEST_ENERGY and civ.resources.materials < 8.0:
            return (
                AgentAction.GATHER_FOOD,
                False,
                "Insufficient materials to expand energy infrastructure (need 8); redirected to gather_food.",
            )

        if decision.action == AgentAction.RESEARCH and civ.resources.food < 20.0:
            return (
                AgentAction.GATHER_FOOD,
                False,
                "Food reserves too low for research (need 20); redirected to gather_food.",
            )

        return decision.action, True, "Proposal validated and executed."

    def apply_tick(
        self,
        civ: Civilization,
        proposed_decision: AgentDecision,
        rng: random.Random,
        *,
        rainfall_multiplier: float = 1.0,
    ) -> CivilizationTickLog:
        """Mutate a civilization copy for one tick and return its immutable log entry."""
        if not civ.is_alive:
            return CivilizationTickLog(
                civilization_id=civ.id,
                civilization_name=civ.name,
                proposed_decision=proposed_decision,
                executed_action="none",
                accepted=False,
                note="Civilization is extinct.",
                population_after=0,
                energy_watts_after=civ.resources.energy_output_watts,
                kardashev_score_after=civ.kardashev_score,
                era_after=civ.era,
            )

        action, accepted, note = self.validate_decision(civ, proposed_decision)
        intensity = max(0.1, min(1.0, proposed_decision.intensity))
        weather_factor = rng.uniform(0.90, 1.12)
        tech_multiplier = 1.0 + 0.18 * civ.tech_level

        # Baseline sustenance and passive yields.
        food_consumption = max(5.0, civ.population.total * 0.04)
        base_food_yield = max(8.0, civ.population.total * 0.032) * weather_factor
        water_consumption = max(4.0, civ.population.total * 0.03)
        nearby_fw = civ.nearby_resources.get("freshwater", 60.0)
        base_water_yield = max(6.0, min(120.0, nearby_fw * 0.18)) * rainfall_multiplier
        base_material_yield = max(4.0, civ.population.total * 0.015) * tech_multiplier * weather_factor
        base_knowledge_yield = 2.0 * tech_multiplier

        food_delta = base_food_yield - food_consumption
        water_delta = base_water_yield - water_consumption
        materials_delta = base_material_yield
        knowledge_delta = base_knowledge_yield
        energy_growth_factor = 1.02 + 0.01 * civ.tech_level
        capacity_delta = 0

        if action == AgentAction.GATHER_FOOD:
            food_delta += 35.0 * intensity * tech_multiplier * weather_factor
            water_delta += 12.0 * intensity * rainfall_multiplier
            materials_delta += 4.0 * intensity
        elif action == AgentAction.HARVEST_ENERGY:
            materials_delta -= 8.0 * intensity
            energy_growth_factor += (0.20 + 0.10 * civ.tech_level) * intensity * weather_factor
            materials_delta += 6.0 * intensity * tech_multiplier
        elif action == AgentAction.RESEARCH:
            knowledge_delta += 18.0 * intensity * tech_multiplier * weather_factor
            food_delta -= 6.0 * intensity
        elif action == AgentAction.EXPAND:
            materials_delta -= 15.0 * intensity
            capacity_delta = int(max(250, civ.population.carrying_capacity * 0.25 * intensity))
            energy_growth_factor += 0.08 * intensity
        elif action == AgentAction.CONSERVE:
            food_delta += 18.0 * intensity
            water_delta += 16.0 * intensity
            materials_delta += 10.0 * intensity
            civ.population.health = min(1.0, round(civ.population.health + 0.04 * intensity, 4))

        civ.resources.food = round(max(0.0, civ.resources.food + food_delta), 2)
        civ.resources.water = round(max(0.0, civ.resources.water + water_delta), 2)
        civ.resources.materials = round(max(0.0, civ.resources.materials + materials_delta), 2)
        civ.resources.knowledge = round(max(0.0, civ.resources.knowledge + knowledge_delta), 2)
        civ.resources.energy_output_watts = float(
            min(1.0e40, civ.resources.energy_output_watts * energy_growth_factor)
        )
        civ.population.carrying_capacity += capacity_delta

        # Technology advancement check.
        next_tech_cost = knowledge_required_for_next_tech(civ.tech_level)
        if civ.resources.knowledge >= next_tech_cost:
            civ.tech_level += 1
            civ.population.carrying_capacity = int(civ.population.carrying_capacity * 1.4)
            note = f"{note} Advanced to tech level {civ.tech_level}!"

        # Population dynamics (logistic growth with famine feedback).
        if civ.resources.food <= 0.0:
            civ.population.health = max(0.0, round(civ.population.health - 0.12, 4))
            pop_change = -max(1, int(civ.population.total * 0.15))
            note = f"{note} Famine reduced population."
        else:
            surplus_ratio = min(1.0, civ.resources.food / max(food_consumption * 2.0, 1.0))
            headroom = 1.0 - (civ.population.total / max(civ.population.carrying_capacity, 1))
            effective_rate = civ.population.growth_rate * surplus_ratio * max(-0.2, headroom)
            if action == AgentAction.EXPAND:
                effective_rate += 0.04 * intensity * max(0.0, headroom)
            pop_change = int(round(civ.population.total * effective_rate))
            civ.population.health = min(1.0, round(civ.population.health + 0.015 * surplus_ratio, 4))

        civ.population.total = max(0, civ.population.total + pop_change)
        if civ.population.total == 0:
            civ.is_alive = False
            note = f"{note} Civilization went extinct."

        # Update Kardashev metrics and Era.
        civ.kardashev_score = compute_kardashev_score(civ.resources.energy_output_watts)
        civ.kardashev_type = classify_kardashev_type(civ.kardashev_score)
        civ.era = determine_era(civ.tech_level, civ.resources.energy_output_watts)
        civ.last_decision = proposed_decision

        return CivilizationTickLog(
            civilization_id=civ.id,
            civilization_name=civ.name,
            proposed_decision=proposed_decision,
            executed_action=action.value,
            accepted=accepted,
            note=note.strip(),
            population_after=civ.population.total,
            energy_watts_after=civ.resources.energy_output_watts,
            kardashev_score_after=civ.kardashev_score,
            era_after=civ.era,
        )
