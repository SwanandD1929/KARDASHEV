import type {
  Civilization,
  CivilizationEvent,
  HealthResponse,
  SimulationClock,
  StepResponse,
  TickSnapshot,
  WorldMap,
  WorldState,
  WorldSummary,
} from "../types/simulation";

const API_BASE =
  import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
    ...init,
  });

  if (!response.ok) {
    const body = await response.text();
    throw new Error(body || `HTTP ${response.status}: ${response.statusText}`);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export const api = {
  health: () => request<HealthResponse>("/health"),
  listWorlds: () => request<WorldSummary[]>("/worlds"),
  getWorld: (worldId: string) => request<WorldState>(`/worlds/${worldId}`),
  getWorldMap: (worldId: string) => request<WorldMap>(`/worlds/${worldId}/map`),
  generateWorld: (payload: {
    name: string;
    seed: number;
    width: number;
    height: number;
    years_per_tick: number;
    civilization_count: number;
    initial_population: number;
  }) =>
    request<WorldState>("/worlds/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateClock: (
    worldId: string,
    payload: { paused?: boolean; speed_ticks_per_sec?: number }
  ) =>
    request<SimulationClock>(`/worlds/${worldId}/clock`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  resetWorld: (worldId: string) =>
    request<WorldState>(`/worlds/${worldId}/reset`, { method: "POST" }),
  deleteWorld: (worldId: string) =>
    request<void>(`/worlds/${worldId}`, { method: "DELETE" }),
  addCivilization: (worldId: string, name: string) =>
    request<Civilization>(`/worlds/${worldId}/civilizations`, {
      method: "POST",
      body: JSON.stringify({ name, initial_population: 100 }),
    }),
  stepWorld: (worldId: string, ticks: number) =>
    request<StepResponse>(`/worlds/${worldId}/step`, {
      method: "POST",
      body: JSON.stringify({ ticks }),
    }),
  getHistory: (worldId: string, limit = 20) =>
    request<TickSnapshot[]>(`/worlds/${worldId}/history?limit=${limit}`),
  getEvents: (worldId: string, limit = 30) =>
    request<CivilizationEvent[]>(`/worlds/${worldId}/events?limit=${limit}`),
};
