import { FormEvent, useCallback, useEffect, useState } from "react";
import { api } from "./api/client";
import { MapOverlay, WorldMapCanvas } from "./components/WorldMapCanvas";
import type {
  TickSnapshot,
  Tile,
  WorldMap,
  WorldState,
  WorldSummary,
} from "./types/simulation";

const OVERLAYS: { id: MapOverlay; label: string }[] = [
  { id: "terrain", label: "Terrain" },
  { id: "resources", label: "Resources" },
  { id: "elevation", label: "Elevation" },
  { id: "temperature", label: "Temp" },
  { id: "rainfall", label: "Rainfall" },
  { id: "climate", label: "Climate" },
];

export default function App() {
  const [apiStatus, setApiStatus] = useState<"checking" | "online" | "offline">("checking");
  const [worlds, setWorlds] = useState<WorldSummary[]>([]);
  const [selectedWorld, setSelectedWorld] = useState<WorldState | null>(null);
  const [worldMap, setWorldMap] = useState<WorldMap | null>(null);
  const [selectedTile, setSelectedTile] = useState<Tile | null>(null);
  const [overlay, setOverlay] = useState<MapOverlay>("terrain");
  const [history, setHistory] = useState<TickSnapshot[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [newWorldName, setNewWorldName] = useState("Gaia Prime");
  const [newWorldSeed, setNewWorldSeed] = useState(42);
  const [newWidth, setNewWidth] = useState(40);
  const [newHeight, setNewHeight] = useState(24);
  const [civCount, setCivCount] = useState(4);
  const [yearsPerTick, setYearsPerTick] = useState(1);
  const [newCivName, setNewCivName] = useState("");

  const [isRunning, setIsRunning] = useState(false);
  const [speed, setSpeed] = useState(1.0);

  const refreshWorld = useCallback(async (worldId: string) => {
    const [world, ticks, mapData] = await Promise.all([
      api.getWorld(worldId),
      api.getHistory(worldId, 15),
      api.getWorldMap(worldId).catch(() => null),
    ]);
    setSelectedWorld(world);
    setHistory(ticks);
    setWorldMap(mapData);
    setSpeed(world.clock.speed_ticks_per_sec);
    setIsRunning(!world.clock.paused);
    if (mapData && mapData.tiles.length > 0) {
      const firstCiv = world.civilizations[0];
      const target =
        firstCiv && firstCiv.spawn_x !== null && firstCiv.spawn_y !== null
          ? mapData.tiles.find(
              (t) => t.x === firstCiv.spawn_x && t.y === firstCiv.spawn_y
            )
          : mapData.tiles[0];
      setSelectedTile(target ?? mapData.tiles[0]);
    } else {
      setSelectedTile(null);
    }
  }, []);

  useEffect(() => {
    async function boot() {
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
    void boot();
  }, [refreshWorld]);

  const performStep = useCallback(
    async (ticks: number) => {
      if (!selectedWorld) return;
      try {
        const res = await api.stepWorld(selectedWorld.id, ticks);
        setSelectedWorld(res.world);
        const [list, latestHistory, mapData] = await Promise.all([
          api.listWorlds(),
          api.getHistory(selectedWorld.id, 15),
          api.getWorldMap(selectedWorld.id).catch(() => null),
        ]);
        setWorlds(list);
        setHistory(latestHistory);
        if (mapData) {
          setWorldMap(mapData);
          if (selectedTile) {
            const refreshedTile = mapData.tiles.find(
              (t) => t.x === selectedTile.x && t.y === selectedTile.y
            );
            if (refreshedTile) setSelectedTile(refreshedTile);
          }
        }
      } catch (err) {
        setIsRunning(false);
        setError(err instanceof Error ? err.message : "Simulation step failed.");
      }
    },
    [selectedWorld, selectedTile]
  );

  // Automatic playback timer driven by simulation clock speed.
  useEffect(() => {
    if (!isRunning || !selectedWorld) return;
    const intervalMs = Math.max(250, Math.round(1000 / Math.max(0.25, speed)));
    const timer = window.setInterval(() => {
      void performStep(1);
    }, intervalMs);
    return () => window.clearInterval(timer);
  }, [isRunning, speed, selectedWorld, performStep]);

  async function handleGenerateWorld(e: FormEvent) {
    e.preventDefault();
    if (!newWorldName.trim()) return;
    setIsRunning(false);
    setBusy(true);
    setError(null);
    try {
      const created = await api.generateWorld({
        name: newWorldName.trim(),
        seed: Number(newWorldSeed) || 42,
        width: Number(newWidth) || 40,
        height: Number(newHeight) || 24,
        years_per_tick: Number(yearsPerTick) || 1,
        civilization_count: Number(civCount) || 4,
        initial_population: 100,
      });
      const list = await api.listWorlds();
      setWorlds(list);
      await refreshWorld(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate world.");
    } finally {
      setBusy(false);
    }
  }

  async function handleTogglePlay() {
    if (!selectedWorld) return;
    const nextRunning = !isRunning;
    setIsRunning(nextRunning);
    try {
      await api.updateClock(selectedWorld.id, {
        paused: !nextRunning,
        speed_ticks_per_sec: speed,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update clock.");
    }
  }

  async function handleSpeedChange(nextSpeed: number) {
    setSpeed(nextSpeed);
    if (!selectedWorld) return;
    try {
      await api.updateClock(selectedWorld.id, { speed_ticks_per_sec: nextSpeed });
    } catch {
      // Non-fatal UI sync issue.
    }
  }

  async function handleResetWorld() {
    if (!selectedWorld) return;
    setIsRunning(false);
    setBusy(true);
    setError(null);
    try {
      await api.resetWorld(selectedWorld.id);
      const list = await api.listWorlds();
      setWorlds(list);
      await refreshWorld(selectedWorld.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset world.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSelectWorld(worldId: string) {
    setIsRunning(false);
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
    setIsRunning(false);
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
        setWorldMap(null);
        setSelectedTile(null);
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
            Artificial Civilization Evolution Simulator &mdash; Milestone 2: The World Engine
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
            <h2>Generate World</h2>
            <form className="form-stack" onSubmit={handleGenerateWorld}>
              <label className="label-small">
                World Name
                <input
                  value={newWorldName}
                  onChange={(e) => setNewWorldName(e.target.value)}
                  required
                />
              </label>
              <div className="form-row">
                <label className="label-small">
                  Seed
                  <input
                    type="number"
                    value={newWorldSeed}
                    onChange={(e) => setNewWorldSeed(Number(e.target.value))}
                  />
                </label>
                <label className="label-small">
                  Years/Tick
                  <input
                    type="number"
                    min={1}
                    max={100}
                    value={yearsPerTick}
                    onChange={(e) => setYearsPerTick(Number(e.target.value))}
                  />
                </label>
              </div>
              <div className="form-row">
                <label className="label-small">
                  Width
                  <input
                    type="number"
                    min={16}
                    max={80}
                    value={newWidth}
                    onChange={(e) => setNewWidth(Number(e.target.value))}
                  />
                </label>
                <label className="label-small">
                  Height
                  <input
                    type="number"
                    min={12}
                    max={50}
                    value={newHeight}
                    onChange={(e) => setNewHeight(Number(e.target.value))}
                  />
                </label>
              </div>
              <label className="label-small">
                Starting Civilizations (100 pop each)
                <input
                  type="number"
                  min={0}
                  max={12}
                  value={civCount}
                  onChange={(e) => setCivCount(Number(e.target.value))}
                />
              </label>
              <button type="submit" disabled={busy || apiStatus !== "online"}>
                Generate World
              </button>
            </form>
          </section>

          <section className="panel">
            <h2>Worlds ({worlds.length})</h2>
            <div className="world-list">
              {worlds.length === 0 ? (
                <p className="empty-state">No worlds yet. Generate one above.</p>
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
                      {w.width}&times;{w.height} &middot; Seed {w.seed} &middot; Tick {w.tick} ({w.season})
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
                Generate or select a world to inspect terrain, climate, resources, and civilizations.
              </p>
            </section>
          ) : (
            <>
              {/* Simulation Clock & Controls */}
              <section className="panel">
                <div className="header" style={{ marginBottom: 12 }}>
                  <div>
                    <h2 style={{ marginBottom: 3 }}>{selectedWorld.name}</h2>
                    <div className="world-meta">
                      Seed {selectedWorld.seed} &middot; {selectedWorld.width}&times;{selectedWorld.height} grid
                      {selectedWorld.map_metadata && (
                        <>
                          {" "}&middot; {selectedWorld.map_metadata.continent_count} continent(s)
                          {" "}&middot; {selectedWorld.map_metadata.river_count} river(s)
                          {" "}&middot; {selectedWorld.map_metadata.lake_count} lake(s)
                        </>
                      )}
                    </div>
                  </div>
                  <div className="form-row">
                    <button type="button" onClick={handleTogglePlay} disabled={busy}>
                      {isRunning ? "Pause" : "Start"}
                    </button>
                    <button
                      type="button"
                      className="secondary"
                      onClick={() => void performStep(1)}
                      disabled={busy || isRunning}
                    >
                      Step +1
                    </button>
                    <button
                      type="button"
                      className="secondary"
                      onClick={() => void performStep(5)}
                      disabled={busy || isRunning}
                    >
                      Step +5
                    </button>
                    <button
                      type="button"
                      className="secondary"
                      onClick={handleResetWorld}
                      disabled={busy}
                    >
                      Reset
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
                    <div className="metric-label">Tick</div>
                    <div className="metric-value">{selectedWorld.tick}</div>
                  </div>
                  <div className="metric-card">
                    <div className="metric-label">Sim Year</div>
                    <div className="metric-value">{selectedWorld.year}</div>
                  </div>
                  <div className="metric-card">
                    <div className="metric-label">Season</div>
                    <div className="metric-value">{selectedWorld.clock.season}</div>
                  </div>
                  <div className="metric-card">
                    <div className="metric-label">Mean Temp</div>
                    <div className="metric-value">
                      {selectedWorld.environment.global_mean_temp_c.toFixed(1)} &deg;C
                    </div>
                  </div>
                  <div className="metric-card">
                    <div className="metric-label">Mean Rain</div>
                    <div className="metric-value">
                      {Math.round(selectedWorld.environment.global_mean_rainfall_mm)} mm
                    </div>
                  </div>
                </div>

                <div className="form-row" style={{ justifyContent: "space-between" }}>
                  <div className="speed-control">
                    <span>Speed: {speed.toFixed(1)} ticks/s</span>
                    <input
                      type="range"
                      min={0.5}
                      max={4}
                      step={0.5}
                      value={speed}
                      onChange={(e) => void handleSpeedChange(Number(e.target.value))}
                    />
                  </div>
                  <div className="form-row">
                    {OVERLAYS.map((ov) => (
                      <button
                        key={ov.id}
                        type="button"
                        className={`secondary ${overlay === ov.id ? "active-tab" : ""}`}
                        onClick={() => setOverlay(ov.id)}
                      >
                        {ov.label}
                      </button>
                    ))}
                  </div>
                </div>
              </section>

              {/* 2D World Map + Tile Inspector */}
              <section className="panel">
                <h2>World Map &amp; Tile Inspector</h2>
                {worldMap ? (
                  <div className="map-layout">
                    <WorldMapCanvas
                      worldMap={worldMap}
                      civilizations={selectedWorld.civilizations}
                      activeDisasters={selectedWorld.environment.active_disasters}
                      overlay={overlay}
                      selectedTile={selectedTile}
                      onSelectTile={setSelectedTile}
                    />
                    <div className="tile-inspector">
                      {selectedTile ? (
                        <>
                          <h3>
                            Tile ({selectedTile.x}, {selectedTile.y})
                          </h3>
                          <div className="kv-row">
                            <span>Terrain</span>
                            <strong>{selectedTile.terrain.replace("_", " ")}</strong>
                          </div>
                          <div className="kv-row">
                            <span>Climate</span>
                            <strong>{selectedTile.climate_zone}</strong>
                          </div>
                          <div className="kv-row">
                            <span>Elevation</span>
                            <span>{selectedTile.elevation.toFixed(3)}</span>
                          </div>
                          <div className="kv-row">
                            <span>Temp</span>
                            <span>{selectedTile.temperature_c.toFixed(1)} &deg;C</span>
                          </div>
                          <div className="kv-row">
                            <span>Rainfall</span>
                            <span>{Math.round(selectedTile.rainfall_mm)} mm</span>
                          </div>
                          <div className="kv-row">
                            <span>Habitability</span>
                            <span>{(selectedTile.habitability_score * 100).toFixed(0)}%</span>
                          </div>
                          <div className="kv-row">
                            <span>Continent</span>
                            <span>{selectedTile.continent_id ?? "Ocean"}</span>
                          </div>
                          <h3 style={{ marginTop: 12 }}>Tile Resources</h3>
                          {Object.entries(selectedTile.resources).map(([name, dep]) => (
                            <div key={name} className="kv-row">
                              <span>{name.replace("_", " ")}</span>
                              <span>
                                {dep.quantity.toFixed(1)}
                                {dep.regeneration_rate > 0 ? " ↻" : ""}
                              </span>
                            </div>
                          ))}
                        </>
                      ) : (
                        <p className="empty-state">Click any tile on the map to inspect details.</p>
                      )}
                    </div>
                  </div>
                ) : (
                  <p className="empty-state">
                    No tile grid stored for this world. Generate a new world to view its 2D map.
                  </p>
                )}
              </section>

              {/* Civilizations Table */}
              <section className="panel">
                <div className="header" style={{ marginBottom: 10 }}>
                  <h2 style={{ marginBottom: 0 }}>
                    Civilizations ({selectedWorld.civilizations.length})
                  </h2>
                  <form className="form-row" onSubmit={handleAddCiv}>
                    <input
                      style={{ width: 200 }}
                      value={newCivName}
                      onChange={(e) => setNewCivName(e.target.value)}
                      placeholder="Spawn new civ..."
                    />
                    <button type="submit" className="secondary" disabled={busy}>
                      Spawn
                    </button>
                  </form>
                </div>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Name</th>
                        <th>Settlement</th>
                        <th>Location</th>
                        <th>Pop</th>
                        <th>Food</th>
                        <th>Water</th>
                        <th>Era</th>
                        <th>K-Score</th>
                        <th>Nearby Key Resources</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedWorld.civilizations.map((civ) => (
                        <tr key={civ.id}>
                          <td>
                            <strong>{civ.name}</strong>
                          </td>
                          <td>{civ.settlement_name ?? "—"}</td>
                          <td>
                            {civ.spawn_x !== null && civ.spawn_y !== null
                              ? `(${civ.spawn_x}, ${civ.spawn_y})`
                              : "—"}
                          </td>
                          <td>{civ.population.total.toLocaleString()}</td>
                          <td>{civ.resources.food.toFixed(1)}</td>
                          <td>{civ.resources.water.toFixed(1)}</td>
                          <td>{civ.era}</td>
                          <td>{civ.kardashev_score.toFixed(4)}</td>
                          <td style={{ fontSize: "0.78rem", color: "var(--muted)" }}>
                            W:{Math.round(civ.nearby_resources.wood ?? 0)} S:
                            {Math.round(civ.nearby_resources.stone ?? 0)} FW:
                            {Math.round(civ.nearby_resources.freshwater ?? 0)} F:
                            {Math.round(civ.nearby_resources.fertile_land ?? 0)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              {/* Environment & History */}
              <div className="two-col">
                <section className="panel">
                  <h2>World Resources &amp; Climate</h2>
                  {selectedWorld.map_metadata && (
                    <div className="metrics-row" style={{ marginBottom: 14 }}>
                      {Object.entries(selectedWorld.map_metadata.resource_totals).map(
                        ([resName, total]) => (
                          <div key={resName} className="metric-card">
                            <div className="metric-label">
                              {resName.replace("_", " ")}
                            </div>
                            <div className="metric-value" style={{ fontSize: "1.02rem" }}>
                              {Math.round(total).toLocaleString()}
                            </div>
                          </div>
                        )
                      )}
                    </div>
                  )}
                  <h2 style={{ marginTop: 8 }}>Recent Natural Disasters</h2>
                  <div className="history-list">
                    {selectedWorld.environment.recent_disasters.length === 0 ? (
                      <p className="empty-state">No natural disasters recorded yet.</p>
                    ) : (
                      selectedWorld.environment.recent_disasters.map((d) => (
                        <div key={d.id} className="history-entry">
                          <div className="history-head">
                            {d.disaster_type} &middot; Tick {d.tick} ({d.season})
                          </div>
                          <div className="history-event">{d.effects_summary}</div>
                        </div>
                      ))
                    )}
                  </div>
                </section>

                <section className="panel">
                  <h2>Historical Tick Log</h2>
                  <div className="history-list">
                    {history.length === 0 ? (
                      <p className="empty-state">
                        No ticks executed yet. Click &ldquo;Start&rdquo; or &ldquo;Step +1&rdquo;.
                      </p>
                    ) : (
                      history.map((snap) => (
                        <div key={snap.tick} className="history-entry">
                          <div className="history-head">
                            Tick {snap.tick} &middot; Year {snap.year} &middot; {snap.season}
                          </div>
                          {snap.events.map((ev) => (
                            <div key={ev.civilization_id} className="history-event">
                              <strong>{ev.civilization_name}</strong>:{" "}
                              <code>{ev.executed_action}</code> (pop{" "}
                              {ev.population_after.toLocaleString()}, K=
                              {ev.kardashev_score_after.toFixed(4)})
                            </div>
                          ))}
                          {snap.disasters.map((d) => (
                            <div key={d.id} className="disaster-tag">
                              ⚠ {d.disaster_type} at ({d.epicenter_x}, {d.epicenter_y})
                            </div>
                          ))}
                        </div>
                      ))
                    )}
                  </div>
                </section>
              </div>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
