import { FormEvent, useEffect, useState } from "react";
import { api } from "./api/client";
import type { TickSnapshot, WorldState, WorldSummary } from "./types/simulation";

function formatWatts(watts: number): string {
  if (watts >= 1e9) {
    return `${watts.toExponential(2)} W`;
  }
  return `${watts.toLocaleString(undefined, { maximumFractionDigits: 0 })} W`;
}

export default function App() {
  const [apiStatus, setApiStatus] = useState<"checking" | "online" | "offline">("checking");
  const [worlds, setWorlds] = useState<WorldSummary[]>([]);
  const [selectedWorld, setSelectedWorld] = useState<WorldState | null>(null);
  const [history, setHistory] = useState<TickSnapshot[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [newWorldName, setNewWorldName] = useState("Sol Genesis");
  const [newWorldSeed, setNewWorldSeed] = useState(42);
  const [newCivName, setNewCivName] = useState("");
  const [initialCivs, setInitialCivs] = useState("Aurelia, Solari");

  async function refreshWorld(worldId: string) {
    const [world, ticks] = await Promise.all([
      api.getWorld(worldId),
      api.getHistory(worldId, 15),
    ]);
    setSelectedWorld(world);
    setHistory(ticks);
  }

  async function loadInitialData() {
    try {
      await api.health();
      setApiStatus("online");
      const list = await api.listWorlds();
      setWorlds(list);
      if (list.length > 0) {
        await refreshWorld(list[0].id);
      }
      setError(null);
    } catch (err) {
      setApiStatus("offline");
      setError(err instanceof Error ? err.message : "Failed to connect to backend API.");
    }
  }

  useEffect(() => {
    void loadInitialData();
  }, []);

  async function handleCreateWorld(e: FormEvent) {
    e.preventDefault();
    if (!newWorldName.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const civs = initialCivs
        .split(",")
        .map((c) => c.trim())
        .filter(Boolean);
      const created = await api.createWorld({
        name: newWorldName.trim(),
        seed: Number(newWorldSeed) || 42,
        years_per_tick: 10,
        initial_civilizations: civs,
      });
      const list = await api.listWorlds();
      setWorlds(list);
      setSelectedWorld(created);
      setHistory([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create world.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSelectWorld(worldId: string) {
    setBusy(true);
    setError(null);
    try {
      await refreshWorld(worldId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load world.");
    } finally {
      setBusy(false);
    }
  }

  async function handleStep(ticks: number) {
    if (!selectedWorld) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.stepWorld(selectedWorld.id, ticks);
      setSelectedWorld(res.world);
      const [list, latestHistory] = await Promise.all([
        api.listWorlds(),
        api.getHistory(selectedWorld.id, 15),
      ]);
      setWorlds(list);
      setHistory(latestHistory);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation step failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAddCiv(e: FormEvent) {
    e.preventDefault();
    if (!selectedWorld || !newCivName.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await api.addCivilization(selectedWorld.id, newCivName.trim());
      setNewCivName("");
      const [list] = await Promise.all([
        api.listWorlds(),
        refreshWorld(selectedWorld.id),
      ]);
      setWorlds(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not spawn civilization.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteWorld() {
    if (!selectedWorld) return;
    setBusy(true);
    setError(null);
    try {
      await api.deleteWorld(selectedWorld.id);
      const list = await api.listWorlds();
      setWorlds(list);
      if (list.length > 0) {
        await refreshWorld(list[0].id);
      } else {
        setSelectedWorld(null);
        setHistory([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete world.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app-shell">
      <header className="header">
        <div>
          <h1>KARDASHEV</h1>
          <p className="subtitle">
            Artificial Civilization Evolution Simulator &mdash; Milestone 1 Dashboard
          </p>
        </div>
        <div className="badge">
          <span className={`dot ${apiStatus}`} />
          <span>Backend API: {apiStatus}</span>
        </div>
      </header>

      {error && <div className="error-banner">{error}</div>}

      <div className="grid">
        <aside>
          <section className="panel">
            <h2>Create World</h2>
            <form className="form-stack" onSubmit={handleCreateWorld}>
              <input
                value={newWorldName}
                onChange={(e) => setNewWorldName(e.target.value)}
                placeholder="World name"
                required
              />
              <input
                type="number"
                value={newWorldSeed}
                onChange={(e) => setNewWorldSeed(Number(e.target.value))}
                placeholder="Random seed"
              />
              <input
                value={initialCivs}
                onChange={(e) => setInitialCivs(e.target.value)}
                placeholder="Starting civilizations (comma-separated)"
              />
              <button type="submit" disabled={busy || apiStatus !== "online"}>
                Initialize World
              </button>
            </form>
          </section>

          <section className="panel">
            <h2>Worlds ({worlds.length})</h2>
            <div className="world-list">
              {worlds.length === 0 ? (
                <p className="empty-state">No worlds yet. Create one above.</p>
              ) : (
                worlds.map((w) => (
                  <button
                    key={w.id}
                    type="button"
                    className={`world-item ${selectedWorld?.id === w.id ? "active" : ""}`}
                    onClick={() => handleSelectWorld(w.id)}
                  >
                    <strong>{w.name}</strong>
                    <div className="world-meta">
                      Seed {w.seed} &middot; Tick {w.tick} &middot; {w.civilization_count} civ(s)
                    </div>
                  </button>
                ))
              )}
            </div>
          </section>
        </aside>

        <main>
          {!selectedWorld ? (
            <section className="panel">
              <p className="empty-state">
                Select or initialize a simulated world to inspect civilizations and step time.
              </p>
            </section>
          ) : (
            <>
              <section className="panel">
                <div className="header" style={{ marginBottom: 14 }}>
                  <div>
                    <h2 style={{ marginBottom: 4 }}>{selectedWorld.name}</h2>
                    <div className="world-meta">
                      ID: {selectedWorld.id} &middot; Deterministic Seed: {selectedWorld.seed}
                    </div>
                  </div>
                  <div className="form-row">
                    <button type="button" onClick={() => handleStep(1)} disabled={busy}>
                      Step +1
                    </button>
                    <button
                      type="button"
                      className="secondary"
                      onClick={() => handleStep(5)}
                      disabled={busy}
                    >
                      Step +5
                    </button>
                    <button
                      type="button"
                      className="danger"
                      onClick={handleDeleteWorld}
                      disabled={busy}
                    >
                      Delete
                    </button>
                  </div>
                </div>

                <div className="metrics-row">
                  <div className="metric-card">
                    <div className="metric-label">Current Tick</div>
                    <div className="metric-value">{selectedWorld.tick}</div>
                  </div>
                  <div className="metric-card">
                    <div className="metric-label">Sim Year</div>
                    <div className="metric-value">{selectedWorld.year}</div>
                  </div>
                  <div className="metric-card">
                    <div className="metric-label">Civilizations</div>
                    <div className="metric-value">{selectedWorld.civilizations.length}</div>
                  </div>
                  <div className="metric-card">
                    <div className="metric-label">Highest K-Score</div>
                    <div className="metric-value">
                      {selectedWorld.civilizations.length > 0
                        ? Math.max(
                            ...selectedWorld.civilizations.map((c) => c.kardashev_score)
                          ).toFixed(3)
                        : "0.000"}
                    </div>
                  </div>
                </div>

                <form className="form-row" onSubmit={handleAddCiv} style={{ marginTop: 8 }}>
                  <input
                    value={newCivName}
                    onChange={(e) => setNewCivName(e.target.value)}
                    placeholder="Spawn new civilization name..."
                  />
                  <button type="submit" className="secondary" disabled={busy}>
                    Spawn Civ
                  </button>
                </form>
              </section>

              <section className="panel">
                <h2>Civilizations</h2>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Name</th>
                        <th>Era</th>
                        <th>K-Score</th>
                        <th>Power</th>
                        <th>Population</th>
                        <th>Tech</th>
                        <th>Food</th>
                        <th>Materials</th>
                        <th>Last Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedWorld.civilizations.map((civ) => (
                        <tr key={civ.id}>
                          <td>
                            <strong>{civ.name}</strong>
                          </td>
                          <td>{civ.era}</td>
                          <td>{civ.kardashev_score.toFixed(4)}</td>
                          <td>{formatWatts(civ.resources.energy_output_watts)}</td>
                          <td>{civ.population.total.toLocaleString()}</td>
                          <td>Lv.{civ.tech_level}</td>
                          <td>{civ.resources.food.toFixed(1)}</td>
                          <td>{civ.resources.materials.toFixed(1)}</td>
                          <td>{civ.last_decision?.action ?? "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="panel">
                <h2>Historical Tick Log</h2>
                <div className="history-list">
                  {history.length === 0 ? (
                    <p className="empty-state">
                      No ticks executed yet. Click &ldquo;Step +1&rdquo; to advance time.
                    </p>
                  ) : (
                    history.map((snap) => (
                      <div key={snap.tick} className="history-entry">
                        <div className="history-head">
                          Tick {snap.tick} &middot; Year {snap.year}
                        </div>
                        {snap.events.map((ev) => (
                          <div key={ev.civilization_id} className="history-event">
                            <strong>{ev.civilization_name}</strong>: proposed{" "}
                            <code>{ev.proposed_decision.action}</code> &rarr; executed{" "}
                            <code>{ev.executed_action}</code> (pop{" "}
                            {ev.population_after.toLocaleString()}, K=
                            {ev.kardashev_score_after.toFixed(4)}) &mdash; {ev.note}
                          </div>
                        ))}
                      </div>
                    ))
                  )}
                </div>
              </section>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
