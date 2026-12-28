export type TerrainType =
  | "deep_ocean"
  | "ocean"
  | "coast"
  | "lake"
  | "river"
  | "plains"
  | "forest"
  | "hills"
  | "mountain"
  | "desert"
  | "tundra"
  | "snow";

export type ResourceType =
  | "wood"
  | "stone"
  | "iron"
  | "copper"
  | "coal"
  | "freshwater"
  | "fertile_land";

export type Season = "Spring" | "Summer" | "Autumn" | "Winter";

export type SurvivalStatus = "healthy" | "struggling" | "collapsed";

export interface TileResource {
  quantity: number;
  max_quantity: number;
  availability: number;
  regeneration_rate: number;
}

export interface Tile {
  x: number;
  y: number;
  elevation: number;
  temperature_c: number;
  rainfall_mm: number;
  terrain: TerrainType;
  climate_zone: string;
  has_river: boolean;
  continent_id: number | null;
  habitability_score: number;
  resources: Record<ResourceType, TileResource>;
}

export interface WorldMapMetadata {
  width: number;
  height: number;
  seed: number;
  ocean_ratio: number;
  continent_count: number;
  river_count: number;
  lake_count: number;
  terrain_counts: Record<string, number>;
  resource_totals: Record<string, number>;
}

export interface WorldMap extends WorldMapMetadata {
  tiles: Tile[];
}

export interface DisasterEvent {
  id: string;
  tick: number;
  year: number;
  season: Season;
  disaster_type: string;
  severity: number;
  epicenter_x: number;
  epicenter_y: number;
  radius: number;
  affected_tiles: number;
  affected_civilizations: string[];
  effects_summary: string;
  validated: boolean;
}

export interface CivilizationEvent {
  id: string;
  tick: number;
  year: number;
  season: Season;
  civilization_id: string;
  civilization_name: string;
  event_type: string;
  severity: "info" | "warning" | "critical";
  message: string;
}

export interface SimulationClock {
  tick: number;
  year: number;
  season: Season;
  years_per_tick: number;
  ticks_per_season: number;
  paused: boolean;
  speed_ticks_per_sec: number;
}

export interface EnvironmentState {
  global_mean_temp_c: number;
  global_mean_rainfall_mm: number;
  season: Season;
  seasonal_temp_offset_c: number;
  seasonal_rainfall_multiplier: number;
  climate_distribution: Record<string, number>;
  active_disasters: DisasterEvent[];
  recent_disasters: DisasterEvent[];
}

export interface Resources {
  food: number;
  water: number;
  wood: number;
  stone: number;
  materials: number;
  knowledge: number;
  storage_capacity: number;
  energy_output_watts: number;
}

export interface Population {
  total: number;
  growth_rate: number;
  health: number;
  carrying_capacity: number;
}

export interface AgentDecision {
  action:
    | "gather_food"
    | "collect_water"
    | "gather_wood"
    | "gather_stone"
    | "harvest_energy"
    | "research"
    | "expand"
    | "conserve";
  intensity: number;
  rationale: string;
}

export interface Civilization {
  id: string;
  world_id: string;
  name: string;
  settlement_name: string | null;
  spawn_x: number | null;
  spawn_y: number | null;
  nearby_resources: Record<string, number>;
  is_alive: boolean;
  survival_status: SurvivalStatus;
  stability: number;
  food_shortage_ticks: number;
  water_shortage_ticks: number;
  last_consumed: Record<string, number>;
  last_gathered: Record<string, number>;
  era: string;
  tech_level: number;
  kardashev_score: number;
  kardashev_type: string;
  ai_provider: string;
  population: Population;
  resources: Resources;
  last_decision: AgentDecision | null;
}

export interface CivilizationTickLog {
  civilization_id: string;
  civilization_name: string;
  proposed_decision: AgentDecision;
  executed_action: string;
  accepted: boolean;
  note: string;
  population_after: number;
  food_after: number;
  water_after: number;
  wood_after: number;
  stone_after: number;
  stability_after: number;
  survival_status_after: SurvivalStatus;
  gathered: Record<string, number>;
  consumed: Record<string, number>;
  energy_watts_after: number;
  kardashev_score_after: number;
  era_after: string;
}

export interface TickSnapshot {
  world_id: string;
  tick: number;
  year: number;
  season: Season;
  timestamp: string;
  events: CivilizationTickLog[];
  civilization_events: CivilizationEvent[];
  disasters: DisasterEvent[];
}

export interface WorldState {
  id: string;
  name: string;
  seed: number;
  width: number;
  height: number;
  tick: number;
  year: number;
  years_per_tick: number;
  clock: SimulationClock;
  environment: EnvironmentState;
  map_metadata: WorldMapMetadata | null;
  created_at: string;
  updated_at: string;
  civilizations: Civilization[];
}

export interface WorldSummary {
  id: string;
  name: string;
  seed: number;
  width: number;
  height: number;
  tick: number;
  year: number;
  season: Season;
  paused: boolean;
  civilization_count: number;
  created_at: string;
  updated_at: string;
}

export interface StepResponse {
  world: WorldState;
  snapshots: TickSnapshot[];
}

export interface HealthResponse {
  status: string;
  project: string;
  milestone: string;
}
