# KARDASHEV

**An Artificial Civilization Evolution Simulator**

> *"From the first spark of intelligence to the mastery of the cosmos."*

> **Status:** Early-stage experimental project (Milestone 2: The World Engine)

---

## Project Vision

KARDASHEV is an AI-powered civilization simulation where independent artificial intelligence agents govern civilizations evolving from the Stone Age toward planetary (Type I), stellar (Type II), and galactic (Type III) scales.

Inspired by the **Kardashev Scale**, the developer acts as an external observer and orchestrator who can create worlds, inspect civilizations, step simulation time forward, and (in future milestones) introduce shocks, interventions, and multi-agent survival experiments.

## Core Concept

1. **Engine as Single Source of Truth:** The simulation engine is completely decoupled from AI providers and visualization layers.
2. **Proposals vs. Execution:** AI agents (LLM-backed or rule-based) emit structured JSON decisions. The engine validates preconditions and applies deterministic state transitions.
3. **Scientific Grounding:** Civilization progress is tracked using Carl Sagan's continuous extension of the Kardashev Scale:

   $$K = \frac{\log_{10}(P) - 6}{10}$$

   where $P$ is total harnessed power output in Watts ($10^{16}\text{ W} \rightarrow K = 1.0$, $10^{26}\text{ W} \rightarrow K = 2.0$, $10^{36}\text{ W} \rightarrow K = 3.0$).
4. **Deterministic Worlds:** Given the same initial configuration and random seed, every tick reproduces identical population, resource, energy, and historical state changes.

## Completed Milestones

### Milestone 1 — Project Foundation
- [x] Modular project architecture (`backend/`, `frontend/`, `docs/`)
- [x] World, civilization, resource, population, and tick-history Pydantic data models
- [x] Deterministic core simulation engine with Sagan Kardashev calculation & era progression
- [x] Provider-independent agent interface (`AgentProvider`) with a deterministic rule-based baseline
- [x] SQLite persistence layer and FastAPI REST API (`/api/v1`)
- [x] React + TypeScript + Vite dashboard & automated Pytest suite

### Milestone 2 — The World Engine
- [x] Deterministic procedural world generator (`world_generator.py`) with multi-octave value noise, continents, oceans, lakes, rivers, elevation, temperature, rainfall, and climate zones
- [x] Geographically correlated resource deposits (`wood`, `stone`, `iron`, `copper`, `coal`, `freshwater`, `fertile_land`) with availability and regeneration rates
- [x] Environmental system (`environment.py`) with seasonal shifts, climate summaries, and validated natural disaster events
- [x] Simulation clock with ticks, years, seasons, pause/resume, configurable playback speed, and deterministic reset
- [x] Fair, spatially separated civilization spawner (default: 4 civilizations, 100 inhabitants each, initial food/water, settlements, nearby resources)
- [x] New API endpoints (`/worlds/generate`, `/worlds/{id}/map`, `/worlds/{id}/tiles`, `/worlds/{id}/environment`, `/worlds/{id}/clock`, `/worlds/{id}/reset`)
- [x] Interactive 2D world map canvas with terrain/resource/elevation/temperature/rainfall/climate overlays, legend, tile inspector, and playback controls

## Planned Features & Roadmap

- **Milestone 2 — Richer Economy & Environment:** Carrying capacity, ecological depletion, disasters, trade networks, and resource scarcity feedback loops.
- **Milestone 3 — LLM Agent Integration:** Provider-independent adapters (OpenAI, Gemini, Anthropic, local models) returning strict JSON decisions with retry and fallback handling.
- **Milestone 4 — Diplomacy, Politics & Warfare:** Governance systems, alliances, treaties, revolutions, and territorial conflict.
- **Milestone 5 — Space Exploration & Type I–III Expansion:** Orbital infrastructure, planetary colonization, Dyson swarms, and galactic networks.
- **Milestone 6 — RL & Visualization:** Gymnasium / Stable-Baselines3 environments for survival experiments and interactive Three.js world visualization.

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Backend** | Python 3.14 (via `uv`), FastAPI, Pydantic v2, SQLite |
| **Frontend** | React 19, TypeScript, Vite *(Three.js planned for later milestone)* |
| **AI Architecture** | Provider-independent interface, structured JSON decisions *(LLM APIs & Gymnasium/SB3 planned)* |
| **Testing & Tooling** | Pytest, HTTPX, Git, GitHub |

## Project Structure

```text
Kardeshev/
├── docs/
│   └── architecture.md        # Detailed architecture and simulation invariants
├── backend/
│   ├── pyproject.toml
│   ├── .env.example
│   ├── app/
│   │   ├── main.py            # FastAPI app & lifespan initialization
│   │   ├── config.py          # Environment-backed settings
│   │   ├── api/               # REST API routes
│   │   ├── db/                # SQLite persistence layer
│   │   ├── models/            # Pydantic domain models
│   │   ├── simulation/        # Deterministic engine & civilization manager
│   │   └── agents/            # Provider-independent agent interface & baseline policy
│   └── tests/                 # Pytest unit, DB, and API tests
└── frontend/
    ├── .env.example
    ├── index.html
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── App.tsx            # Observability dashboard
        ├── api/               # Typed API client
        └── types/             # TypeScript domain interfaces
```

## Quick Start

### Prerequisites

- **Python** (3.11+ recommended; tested with Python 3.14 via `uv`)
- **Node.js** (20+ recommended; tested with Node 24)
- **Git**

### 1. Backend

```powershell
cd backend
uv venv
uv pip install -e ".[dev]"
uv run pytest
uv run uvicorn app.main:app --reload --port 8000
```

API docs are available at `http://127.0.0.1:8000/docs`.

### 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite local URL shown in your terminal (default: `http://127.0.0.1:5173`).

> **Note:** Never commit `.env` files, API keys, or generated SQLite databases. Copy `.env.example` to `.env` for local overrides.

## License

TBD — early-stage experimental repository.
