export interface Resources {
  food: number;
  materials: number;
  knowledge: number;
  energy_output_watts: number;
}

export interface Population {
  total: number;
  growth_rate: number;
  health: number;
  carrying_capacity: number;
}

export interface AgentDecision {
  action: "gather_food" | "harvest_energy" | "research" | "expand" | "conserve";
  intensity: number;
  rationale: string;
}

export interface Civilization {
  id: string;
  world_id: string;
  name: string;
  is_alive: boolean;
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
  energy_watts_after: number;
  kardashev_score_after: number;
  era_after: string;
}

export interface TickSnapshot {
  world_id: string;
  tick: number;
  year: number;
  timestamp: string;
  events: CivilizationTickLog[];
}

export interface WorldState {
  id: string;
  name: string;
  seed: number;
  tick: number;
  year: number;
  years_per_tick: number;
  created_at: string;
  updated_at: string;
  civilizations: Civilization[];
}

export interface WorldSummary {
  id: string;
  name: string;
  seed: number;
  tick: number;
  year: number;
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
