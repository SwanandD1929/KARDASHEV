# KARDASHEV Architecture

## Design Philosophy

KARDASHEV separates **simulation truth**, **agent reasoning**, **persistence**, and **presentation** into strict layers:

```mermaid
flowchart LR
    UI["Frontend Dashboard (React + TS)"] -->|REST / JSON| API["FastAPI Layer (app/api)"]
    API --> DB["SQLite Repository (app/db)"]
    API --> Agents["Agent Providers (app/agents)"]
    Agents -->|"Structured AgentDecision"| Engine["Simulation Engine (app/simulation)"]
    API --> Engine
    Engine -->|"Validated TickSnapshot"| DB
```

### Layer Responsibilities

| Layer | Module | Allowed Dependencies | Purpose |
| --- | --- | --- | --- |
| **Models** | `app/models/` | Pydantic, stdlib | Canonical data contracts shared across layers. |
| **Simulation** | `app/simulation/` | `app/models/`, stdlib | Pure, deterministic state transitions and Kardashev math. Zero AI, DB, or HTTP imports. |
| **Agents** | `app/agents/` | `app/models/`, stdlib | Provider-independent `AgentProvider` interface producing structured `AgentDecision` proposals. |
| **Database** | `app/db/` | `app/models/`, `sqlite3`, stdlib | Persistent storage for worlds, civilizations, and immutable tick history. |
| **API** | `app/api/` | FastAPI, all above | Validates HTTP inputs, orchestrates agent proposals -> engine execution -> DB persistence. |
| **Frontend** | `frontend/src/` | React, browser `fetch` | Displays simulation state and sends observer commands. Never computes simulation rules. |

## Determinism Strategy

Every world owns an integer `seed`. For a given `(seed, tick, civilization_id)`, stochastic variations are derived from a SHA-256 digest seeded into a local `random.Random` instance:

```python
digest = hashlib.sha256(f"{seed}:{tick}:{civilization_id}".encode("utf-8")).digest()
rng = random.Random(int.from_bytes(digest[:8], "big"))
```

This guarantees:

1. **Exact reproducibility** for identical seeds and decisions.
2. **Persistence safety** — no fragile serialization of global RNG state across SQLite save/reload cycles.
3. **Order independence** — adding or reordering civilizations does not perturb another civilization's random stream.

## Kardashev Scale & Era Progression

Power consumption $P$ (Watts) maps continuously to the Sagan Kardashev index:

$$K = \frac{\log_{10}(P) - 6}{10}$$

Classification bands:

- **Pre-Type I** ($K < 1.0$)
- **Type I** ($1.0 \le K < 2.0$) — Planetary energy mastery ($10^{16}$–$10^{26}$ W)
- **Type II** ($2.0 \le K < 3.0$) — Stellar energy mastery ($10^{26}$–$10^{36}$ W)
- **Type III** ($K \ge 3.0$) — Galactic energy mastery ($\ge 10^{36}$ W)

Civilization **Eras** progress based on combined technology level and energy output:

| Era | Min Tech Level | Min Power (W) | Approx. K |
| --- | --- | --- | --- |
| Stone Age | 0 | 0 | 0.10+ |
| Agricultural Age | 2 | $10^9$ | 0.30+ |
| Industrial Age | 5 | $10^{12}$ | 0.60+ |
| Information Age | 8 | $10^{13}$ | 0.70+ |
| Planetary (Type I) | 12 | $10^{16}$ | 1.00+ |
| Stellar (Type II) | 18 | $10^{26}$ | 2.00+ |
| Galactic (Type III) | 25 | $10^{36}$ | 3.00+ |

## Agent Boundary & Future Extensibility

`AgentProvider.decide(world, civilization)` returns a strict `AgentDecision` JSON schema:

- `action`: `gather_food` | `harvest_energy` | `research` | `expand` | `conserve`
- `intensity`: float in `[0.1, 1.0]`
- `rationale`: concise natural-language explanation

`CivilizationManager` validates every proposal against current resources, population, and bounds. Invalid or unaffordable actions are safely converted/rejected and logged in the tick snapshot.

This same `observe -> AgentDecision -> step` loop directly prepares KARDASHEV for:

- **LLM Providers** (OpenAI, Gemini, Anthropic, Ollama) via a new subclass of `AgentProvider`.
- **RL Environments** (`gymnasium.Env`) wrapping `SimulationEngine.step()` and exposing civilization telemetry as observation vectors.
- **3D Visualization** (Three.js) consuming read-only world/civilization snapshots from `/api/v1`.
