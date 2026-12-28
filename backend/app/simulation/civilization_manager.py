"""Civilization creation, decision validation, survival economy, and stability updates."""

from __future__ import annotations

import random

from app.models.civilization import (
    AgentAction,
    AgentDecision,
    Civilization,
    CivilizationCreateRequest,
    SurvivalStatus,
)
from app.models.environment import Season
from app.models.geography import ResourceType, WorldMap
from app.models.resources import Population, Resources
from app.models.world import (
    CivilizationEvent,
    CivilizationEventType,
    CivilizationTickLog,
)
from app.simulation.constants import (
    classify_kardashev_type,
    compute_kardashev_score,
    determine_era,
    knowledge_required_for_next_tech,
)
from app.simulation.economy_config import EconomyConfig
from app.simulation.gathering import gather_from_map, is_valid_gather_origin
from app.simulation.spawner import summarize_nearby_resources


class CivilizationManager:
    """Validates AI proposals and executes deterministic survival economy rules."""

    def __init__(self, config: EconomyConfig | None = None) -> None:
        self._config = config or EconomyConfig()

    @property
    def config(self) -> EconomyConfig:
        return self._config

    def create_civilization(
        self,
        world_id: str,
        req: CivilizationCreateRequest,
        *,
        nearby_resources: dict[str, float] | None = None,
    ) -> Civilization:
        cfg = self._config
        k_score = compute_kardashev_score(req.initial_energy_watts)
        civ_name = req.name.strip()
        settlement = (req.settlement_name or f"{civ_name} Prime").strip()

        return Civilization(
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
            stability=0.85,
            survival_status=SurvivalStatus.HEALTHY,
            population=Population(
                total=req.initial_population,
                growth_rate=cfg.base_growth_rate,
                carrying_capacity=max(req.initial_population * 10, 1_000),
            ),
            resources=Resources(
                food=req.initial_food,
                water=req.initial_water,
                wood=req.initial_wood,
                stone=req.initial_stone,
                materials=req.initial_materials,
                knowledge=5.0,
                storage_capacity=cfg.default_storage_capacity,
                energy_output_watts=req.initial_energy_watts,
            ),
        )

    def validate_decision(
        self,
        civ: Civilization,
        decision: AgentDecision,
        world_map: WorldMap | None = None,
    ) -> tuple[AgentAction, bool, str]:
        """Validate a proposed AgentDecision against resource & geography constraints."""
        cfg = self._config
        if not civ.is_alive or civ.population.total <= 0:
            return AgentAction.CONSERVE, False, "Civilization has collapsed."

        if decision.action == AgentAction.EXPAND and civ.resources.materials < cfg.expand_materials_cost:
            return (
                AgentAction.GATHER_FOOD,
                False,
                f"Insufficient materials for expansion (need {cfg.expand_materials_cost:.0f}); redirected to gather_food.",
            )

        if decision.action == AgentAction.HARVEST_ENERGY and civ.resources.materials < cfg.energy_materials_cost:
            return (
                AgentAction.GATHER_FOOD,
                False,
                f"Insufficient materials to expand energy infrastructure (need {cfg.energy_materials_cost:.0f}); redirected to gather_food.",
            )

        if decision.action == AgentAction.RESEARCH and civ.resources.food < cfg.research_food_cost:
            return (
                AgentAction.GATHER_FOOD,
                False,
                f"Food reserves too low for research (need {cfg.research_food_cost:.0f}); redirected to gather_food.",
            )

        if world_map is not None and decision.action in {
            AgentAction.GATHER_FOOD,
            AgentAction.COLLECT_WATER,
            AgentAction.GATHER_WOOD,
            AgentAction.GATHER_STONE,
        }:
            if not is_valid_gather_origin(world_map, civ.spawn_x, civ.spawn_y):
                return (
                    AgentAction.CONSERVE,
                    False,
                    "Settlement coordinates invalid or inaccessible for gathering; redirected to conserve.",
                )

        return decision.action, True, "Proposal validated and executed."

    def compute_stability(
        self,
        civ: Civilization,
        food_need: float,
        water_need: float,
        *,
        season: Season = Season.SPRING,
        disaster_exposed: bool = False,
    ) -> float:
        """Deterministically calculate civilization stability in [0.0, 1.0]."""
        if not civ.is_alive or civ.population.total <= 0:
            return 0.0

        cfg = self._config
        food_cov = min(1.0, civ.resources.food / max(food_need * cfg.surplus_coverage_ticks, 1.0))
        water_cov = min(1.0, civ.resources.water / max(water_need * cfg.surplus_coverage_ticks, 1.0))
        pop_pressure = min(1.0, civ.population.total / max(civ.population.carrying_capacity, 1))
        pop_score = max(0.0, civ.population.health * (1.0 - 0.35 * max(0.0, pop_pressure - 0.7)))

        env_score = 1.0
        if season == Season.WINTER:
            env_score -= 0.15
        elif season == Season.SUMMER:
            env_score -= 0.06
        if disaster_exposed:
            env_score -= 0.35
        env_score = max(0.1, env_score)

        stability = 0.30 * food_cov + 0.30 * water_cov + 0.22 * pop_score + 0.18 * env_score
        return round(max(0.0, min(1.0, stability)), 3)

    def _cap_stockpile(self, value: float, capacity: float) -> float:
        return round(max(0.0, min(capacity, value)), 2)

    def _emit_event(
        self,
        *,
        tick: int,
        year: int,
        season: Season,
        civ: Civilization,
        event_type: CivilizationEventType,
        severity: str,
        message: str,
    ) -> CivilizationEvent:
        return CivilizationEvent(
            tick=tick,
            year=year,
            season=season,
            civilization_id=civ.id,
            civilization_name=civ.name,
            event_type=event_type,
            severity=severity,
            message=message,
        )

    def apply_tick(
        self,
        civ: Civilization,
        proposed_decision: AgentDecision,
        rng: random.Random,
        *,
        tick: int = 0,
        year: int = 0,
        season: Season = Season.SPRING,
        rainfall_multiplier: float = 1.0,
        world_map: WorldMap | None = None,
        disaster_exposed: bool = False,
    ) -> tuple[CivilizationTickLog, list[CivilizationEvent]]:
        """Execute one deterministic survival-economy tick for a single civilization."""
        if not civ.is_alive or civ.population.total <= 0:
            civ.is_alive = False
            civ.survival_status = SurvivalStatus.COLLAPSED
            civ.stability = 0.0
            civ.last_consumed = {"food": 0.0, "water": 0.0}
            civ.last_gathered = {}
            return (
                CivilizationTickLog(
                    civilization_id=civ.id,
                    civilization_name=civ.name,
                    proposed_decision=proposed_decision,
                    executed_action="none",
                    accepted=False,
                    note="Civilization has collapsed.",
                    population_after=0,
                    food_after=civ.resources.food,
                    water_after=civ.resources.water,
                    wood_after=civ.resources.wood,
                    stone_after=civ.resources.stone,
                    stability_after=0.0,
                    survival_status_after=SurvivalStatus.COLLAPSED,
                    gathered={},
                    consumed={"food": 0.0, "water": 0.0},
                    energy_watts_after=civ.resources.energy_output_watts,
                    kardashev_score_after=civ.kardashev_score,
                    era_after=civ.era,
                ),
                [],
            )

        cfg = self._config
        events: list[CivilizationEvent] = []
        action, accepted, note = self.validate_decision(civ, proposed_decision, world_map=world_map)
        if not accepted:
            events.append(
                self._emit_event(
                    tick=tick,
                    year=year,
                    season=season,
                    civ=civ,
                    event_type=CivilizationEventType.ACTION_REDIRECTED,
                    severity="warning",
                    message=note,
                )
            )

        intensity = max(0.1, min(1.0, proposed_decision.intensity))
        weather_factor = rng.uniform(0.90, 1.12)
        tech_multiplier = 1.0 + 0.18 * civ.tech_level
        can_gather_map = (
            world_map is not None
            and is_valid_gather_origin(world_map, civ.spawn_x, civ.spawn_y)
        )

        gathered: dict[str, float] = {}
        food_gain = 0.0
        water_gain = 0.0
        wood_gain = 0.0
        stone_gain = 0.0
        materials_delta = 0.0
        knowledge_delta = 2.0 * tech_multiplier
        energy_growth_factor = 1.02 + 0.01 * civ.tech_level
        capacity_delta = 0
        storage_delta = 0.0
        extra_food_cost = 0.0
        extra_water_cost = 0.0

        # Small passive subsistence foraging around the settlement.
        passive_food_target = (civ.population.total * cfg.passive_forage_food_ratio) * weather_factor
        passive_water_target = (civ.population.total * cfg.passive_forage_water_ratio) * rainfall_multiplier
        if can_gather_map and world_map is not None and civ.spawn_x is not None and civ.spawn_y is not None:
            pf, _ = gather_from_map(
                world_map,
                civ.spawn_x,
                civ.spawn_y,
                ResourceType.FERTILE_LAND,
                passive_food_target * 0.45,
                radius=cfg.gather_radius,
            )
            pw, _ = gather_from_map(
                world_map,
                civ.spawn_x,
                civ.spawn_y,
                ResourceType.FRESHWATER,
                passive_water_target * 0.50,
                radius=cfg.gather_radius,
            )
            food_gain += pf * 1.65
            water_gain += pw * 1.65
        else:
            food_gain += passive_food_target
            water_gain += passive_water_target

        # Execute validated active action.
        if action == AgentAction.GATHER_FOOD:
            target = cfg.food_gather_base * intensity * tech_multiplier * weather_factor
            if can_gather_map and world_map is not None and civ.spawn_x is not None and civ.spawn_y is not None:
                raw, tapped = gather_from_map(
                    world_map,
                    civ.spawn_x,
                    civ.spawn_y,
                    ResourceType.FERTILE_LAND,
                    target * 0.60,
                    radius=cfg.gather_radius,
                )
                gained = round(raw * 1.9, 2)
                food_gain += gained
                gathered["food"] = gained
                if gained > 0:
                    events.append(
                        self._emit_event(
                            tick=tick,
                            year=year,
                            season=season,
                            civ=civ,
                            event_type=CivilizationEventType.RESOURCE_GATHERED,
                            severity="info",
                            message=f"Gathered {gained:.1f} food from {tapped} surrounding tile(s).",
                        )
                    )
            else:
                gained = round(target, 2)
                food_gain += gained
                gathered["food"] = gained
            extra_water_cost += cfg.gathering_water_cost * intensity

        elif action == AgentAction.COLLECT_WATER:
            target = cfg.water_gather_base * intensity * tech_multiplier * rainfall_multiplier
            if can_gather_map and world_map is not None and civ.spawn_x is not None and civ.spawn_y is not None:
                raw, tapped = gather_from_map(
                    world_map,
                    civ.spawn_x,
                    civ.spawn_y,
                    ResourceType.FRESHWATER,
                    target * 0.65,
                    radius=cfg.gather_radius,
                )
                gained = round(raw * 1.85, 2)
                water_gain += gained
                gathered["water"] = gained
                if gained > 0:
                    events.append(
                        self._emit_event(
                            tick=tick,
                            year=year,
                            season=season,
                            civ=civ,
                            event_type=CivilizationEventType.RESOURCE_GATHERED,
                            severity="info",
                            message=f"Collected {gained:.1f} freshwater from {tapped} tile(s).",
                        )
                    )
            else:
                gained = round(target, 2)
                water_gain += gained
                gathered["water"] = gained
            extra_food_cost += cfg.gathering_food_cost * intensity

        elif action == AgentAction.GATHER_WOOD:
            target = cfg.wood_gather_base * intensity * tech_multiplier * weather_factor
            if can_gather_map and world_map is not None and civ.spawn_x is not None and civ.spawn_y is not None:
                gained, tapped = gather_from_map(
                    world_map,
                    civ.spawn_x,
                    civ.spawn_y,
                    ResourceType.WOOD,
                    target,
                    radius=cfg.gather_radius,
                )
                wood_gain += gained
                materials_delta += gained * 0.55
                gathered["wood"] = gained
                if gained > 0:
                    events.append(
                        self._emit_event(
                            tick=tick,
                            year=year,
                            season=season,
                            civ=civ,
                            event_type=CivilizationEventType.RESOURCE_GATHERED,
                            severity="info",
                            message=f"Harvested {gained:.1f} wood from {tapped} tile(s).",
                        )
                    )
            else:
                gained = round(target, 2)
                wood_gain += gained
                materials_delta += gained * 0.55
                gathered["wood"] = gained
            extra_food_cost += cfg.gathering_food_cost * intensity
            extra_water_cost += cfg.gathering_water_cost * intensity

        elif action == AgentAction.GATHER_STONE:
            target = cfg.stone_gather_base * intensity * tech_multiplier * weather_factor
            if can_gather_map and world_map is not None and civ.spawn_x is not None and civ.spawn_y is not None:
                gained, tapped = gather_from_map(
                    world_map,
                    civ.spawn_x,
                    civ.spawn_y,
                    ResourceType.STONE,
                    target,
                    radius=cfg.gather_radius,
                )
                stone_gain += gained
                materials_delta += gained * 0.65
                gathered["stone"] = gained
                if gained > 0:
                    events.append(
                        self._emit_event(
                            tick=tick,
                            year=year,
                            season=season,
                            civ=civ,
                            event_type=CivilizationEventType.RESOURCE_GATHERED,
                            severity="info",
                            message=f"Quarried {gained:.1f} stone from {tapped} tile(s).",
                        )
                    )
            else:
                gained = round(target, 2)
                stone_gain += gained
                materials_delta += gained * 0.65
                gathered["stone"] = gained
            extra_food_cost += cfg.gathering_food_cost * intensity
            extra_water_cost += cfg.gathering_water_cost * intensity

        elif action == AgentAction.HARVEST_ENERGY:
            materials_delta -= cfg.energy_materials_cost * intensity
            energy_growth_factor += (0.20 + 0.10 * civ.tech_level) * intensity * weather_factor
            materials_delta += 6.0 * intensity * tech_multiplier

        elif action == AgentAction.RESEARCH:
            knowledge_delta += 18.0 * intensity * tech_multiplier * weather_factor
            extra_food_cost += 6.0 * intensity

        elif action == AgentAction.EXPAND:
            materials_delta -= cfg.expand_materials_cost * intensity
            capacity_delta = int(max(250, civ.population.carrying_capacity * 0.25 * intensity))
            storage_delta = cfg.storage_per_expand * intensity
            energy_growth_factor += 0.08 * intensity

        elif action == AgentAction.CONSERVE:
            food_gain += 16.0 * intensity
            water_gain += 18.0 * intensity
            materials_delta += 8.0 * intensity
            civ.population.health = min(1.0, round(civ.population.health + 0.04 * intensity, 4))

        # Add gathered resources (capped by storage capacity).
        cap = civ.resources.storage_capacity + storage_delta
        civ.resources.storage_capacity = round(cap, 2)
        civ.resources.food = self._cap_stockpile(civ.resources.food + food_gain, cap)
        civ.resources.water = self._cap_stockpile(civ.resources.water + water_gain, cap)
        civ.resources.wood = self._cap_stockpile(civ.resources.wood + wood_gain, cap)
        civ.resources.stone = self._cap_stockpile(civ.resources.stone + stone_gain, cap)
        civ.resources.materials = self._cap_stockpile(civ.resources.materials + materials_delta, cap)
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
            civ.resources.storage_capacity = round(
                civ.resources.storage_capacity + cfg.storage_per_tech_level, 2
            )
            note = f"{note} Advanced to tech level {civ.tech_level}!"
            events.append(
                self._emit_event(
                    tick=tick,
                    year=year,
                    season=season,
                    civ=civ,
                    event_type=CivilizationEventType.TECH_ADVANCEMENT,
                    severity="info",
                    message=f"Advanced to tech level {civ.tech_level}; storage and capacity expanded.",
                )
            )

        # Population-scaled food and water consumption.
        food_need = round(max(1.0, civ.population.total * cfg.food_per_capita) + extra_food_cost, 2)
        water_need = round(max(1.0, civ.population.total * cfg.water_per_capita) + extra_water_cost, 2)

        actual_food_consumed = min(civ.resources.food, food_need)
        actual_water_consumed = min(civ.resources.water, water_need)
        civ.resources.food = round(max(0.0, civ.resources.food - actual_food_consumed), 2)
        civ.resources.water = round(max(0.0, civ.resources.water - actual_water_consumed), 2)

        food_shortage = actual_food_consumed + 0.01 < food_need
        water_shortage = actual_water_consumed + 0.01 < water_need

        if food_shortage:
            civ.food_shortage_ticks += 1
            events.append(
                self._emit_event(
                    tick=tick,
                    year=year,
                    season=season,
                    civ=civ,
                    event_type=CivilizationEventType.FOOD_SHORTAGE,
                    severity="critical",
                    message=f"Food shortage! Needed {food_need:.1f}, consumed {actual_food_consumed:.1f}.",
                )
            )
        else:
            civ.food_shortage_ticks = 0

        if water_shortage:
            civ.water_shortage_ticks += 1
            events.append(
                self._emit_event(
                    tick=tick,
                    year=year,
                    season=season,
                    civ=civ,
                    event_type=CivilizationEventType.WATER_SHORTAGE,
                    severity="critical",
                    message=f"Water shortage! Needed {water_need:.1f}, consumed {actual_water_consumed:.1f}.",
                )
            )
        else:
            civ.water_shortage_ticks = 0

        # Refresh nearby resources telemetry from map after gathering.
        if can_gather_map and world_map is not None and civ.spawn_x is not None and civ.spawn_y is not None:
            civ.nearby_resources = summarize_nearby_resources(
                world_map, civ.spawn_x, civ.spawn_y, radius=cfg.gather_radius
            )

        # Population dynamics: slow logistic growth under surplus; decline on shortages.
        pop_before = civ.population.total
        if food_shortage or water_shortage:
            mortality = 0.0
            if food_shortage:
                mortality += cfg.starvation_mortality_rate
                civ.population.health = max(0.0, round(civ.population.health - 0.10, 4))
            if water_shortage:
                mortality += cfg.dehydration_mortality_rate
                civ.population.health = max(0.0, round(civ.population.health - 0.14, 4))
            mortality = min(cfg.max_crisis_mortality_rate, mortality)
            pop_change = -max(1, int(round(pop_before * mortality)))
            cause = "starvation and dehydration" if (food_shortage and water_shortage) else (
                "dehydration" if water_shortage else "starvation"
            )
            note = f"{note} Population declined due to {cause}."
        else:
            food_ratio = min(1.0, civ.resources.food / max(food_need * 2.0, 1.0))
            water_ratio = min(1.0, civ.resources.water / max(water_need * 2.0, 1.0))
            surplus_ratio = min(food_ratio, water_ratio)
            headroom = 1.0 - (pop_before / max(civ.population.carrying_capacity, 1))
            effective_rate = civ.population.growth_rate * surplus_ratio * max(-0.2, headroom)
            if action == AgentAction.EXPAND:
                effective_rate += 0.025 * intensity * max(0.0, headroom)
            pop_change = int(round(pop_before * effective_rate))
            civ.population.health = min(1.0, round(civ.population.health + 0.02 * surplus_ratio, 4))

        civ.population.total = max(0, pop_before + pop_change)
        delta_pop = civ.population.total - pop_before

        if civ.population.total == 0:
            civ.is_alive = False
            civ.survival_status = SurvivalStatus.COLLAPSED
            note = f"{note} Civilization collapsed."
            events.append(
                self._emit_event(
                    tick=tick,
                    year=year,
                    season=season,
                    civ=civ,
                    event_type=CivilizationEventType.CIVILIZATION_COLLAPSE,
                    severity="critical",
                    message=f"{civ.name} collapsed after reaching zero population.",
                )
            )
        elif delta_pop > 0:
            events.append(
                self._emit_event(
                    tick=tick,
                    year=year,
                    season=season,
                    civ=civ,
                    event_type=CivilizationEventType.POPULATION_GROWTH,
                    severity="info",
                    message=f"Population grew by +{delta_pop} to {civ.population.total}.",
                )
            )
        elif delta_pop < 0:
            events.append(
                self._emit_event(
                    tick=tick,
                    year=year,
                    season=season,
                    civ=civ,
                    event_type=CivilizationEventType.POPULATION_DECLINE,
                    severity="warning",
                    message=f"Population declined by {delta_pop} to {civ.population.total}.",
                )
            )

        # Compute stability & survival status.
        civ.stability = self.compute_stability(
            civ,
            food_need,
            water_need,
            season=season,
            disaster_exposed=disaster_exposed,
        )
        if not civ.is_alive:
            civ.survival_status = SurvivalStatus.COLLAPSED
        elif food_shortage or water_shortage or civ.stability < cfg.struggling_stability_threshold:
            civ.survival_status = SurvivalStatus.STRUGGLING
        else:
            civ.survival_status = SurvivalStatus.HEALTHY

        consumed = {"food": round(actual_food_consumed, 2), "water": round(actual_water_consumed, 2)}
        civ.last_consumed = consumed
        civ.last_gathered = gathered

        # Update Kardashev metrics and Era.
        civ.kardashev_score = compute_kardashev_score(civ.resources.energy_output_watts)
        civ.kardashev_type = classify_kardashev_type(civ.kardashev_score)
        civ.era = determine_era(civ.tech_level, civ.resources.energy_output_watts)
        civ.last_decision = proposed_decision

        log = CivilizationTickLog(
            civilization_id=civ.id,
            civilization_name=civ.name,
            proposed_decision=proposed_decision,
            executed_action=action.value,
            accepted=accepted,
            note=note.strip(),
            population_after=civ.population.total,
            food_after=civ.resources.food,
            water_after=civ.resources.water,
            wood_after=civ.resources.wood,
            stone_after=civ.resources.stone,
            stability_after=civ.stability,
            survival_status_after=civ.survival_status,
            gathered=gathered,
            consumed=consumed,
            energy_watts_after=civ.resources.energy_output_watts,
            kardashev_score_after=civ.kardashev_score,
            era_after=civ.era,
        )
        return log, events
