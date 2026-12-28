# KARDASHEV

**An Artificial Civilization Evolution Simulator**

> *"From the first spark of intelligence to the mastery of the cosmos."*

> **Status:** Early-stage experimental project (Milestone 1: Project Foundation)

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

## Current Milestone (Implemented)

- [x] Modular project architecture (`backend/`, `frontend/`, `docs/`)
- [x] World, civilization, resource, population, and tick-history Pydantic data models
- [x] Deterministic core simulation engine with Sagan Kardashev calculation & era progression
- [x] Provider-independent agent interface (`AgentProvider`) with a deterministic rule-based baseline
- [x] SQLite persistence layer for worlds, civilizations, and historical tick records
- [x] FastAPI REST API (`/api/v1`) with health check, world CRUD, simulation stepping, and history endpoints
- [x] React + TypeScript + Vite observability dashboard
- [x] Automated Pytest suite covering simulation determinism, validation, persistence, and API endpoints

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
