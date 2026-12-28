import type { Civilization } from "../types/simulation";

interface CivilizationOverviewProps {
  civilizations: Civilization[];
}

function pct(value: number, max: number): number {
  if (max <= 0) return 0;
  return Math.max(0, Math.min(100, Math.round((value / max) * 100)));
}

function stabilityColor(stability: number): string {
  if (stability >= 0.65) return "#38c98a";
  if (stability >= 0.45) return "#f4b644";
  return "#f06565";
}

function ResourceBar({
  label,
  value,
  capacity,
  color,
  extra,
}: {
  label: string;
  value: number;
  capacity: number;
  color: string;
  extra?: string;
}) {
  const width = pct(value, capacity);
  return (
    <div className="res-bar-block">
      <div className="res-bar-head">
        <span>{label}</span>
        <span>
          {value.toFixed(1)}
          {extra ? <em className="res-extra"> {extra}</em> : null}
        </span>
      </div>
      <div className="res-bar-track">
        <div
          className="res-bar-fill"
          style={{ width: `${width}%`, background: color }}
        />
      </div>
    </div>
  );
}

export function CivilizationOverview({ civilizations }: CivilizationOverviewProps) {
  if (civilizations.length === 0) {
    return <p className="empty-state">No civilizations spawned in this world yet.</p>;
  }

  return (
    <div className="civ-grid">
      {civilizations.map((civ) => {
        const cap = Math.max(civ.resources.storage_capacity || 500, 1);
        const status = civ.survival_status ?? (civ.is_alive ? "healthy" : "collapsed");
        const stabPct = Math.round((civ.stability ?? 0) * 100);
        const foodCons = civ.last_consumed?.food;
        const waterCons = civ.last_consumed?.water;

        return (
          <article key={civ.id} className={`civ-card status-${status}`}>
            <div className="civ-card-head">
              <div>
                <h3 className="civ-name">{civ.name}</h3>
                <div className="world-meta">
                  {civ.settlement_name ?? "Settlement"} &middot;{" "}
                  {civ.spawn_x !== null && civ.spawn_y !== null
                    ? `(${civ.spawn_x}, ${civ.spawn_y})`
                    : "Unplaced"}
                </div>
              </div>
              <span className={`status-pill pill-${status}`}>
                {status}
              </span>
            </div>

            <div className="civ-kpi-row">
              <div>
                <span className="kpi-label">Population</span>
                <strong className="kpi-val">
                  {civ.population.total.toLocaleString()}
                </strong>
              </div>
              <div>
                <span className="kpi-label">Stability</span>
                <strong
                  className="kpi-val"
                  style={{ color: stabilityColor(civ.stability ?? 0) }}
                >
                  {stabPct}%
                </strong>
              </div>
              <div>
                <span className="kpi-label">K-Score</span>
                <strong className="kpi-val">{civ.kardashev_score.toFixed(3)}</strong>
              </div>
            </div>

            <div className="res-bar-track" style={{ marginBottom: 10, height: 6 }}>
              <div
                className="res-bar-fill"
                style={{
                  width: `${stabPct}%`,
                  background: stabilityColor(civ.stability ?? 0),
                }}
              />
            </div>

            <div className="civ-bars">
              <ResourceBar
                label="Food"
                value={civ.resources.food}
                capacity={cap}
                color="#7bd36f"
                extra={foodCons ? `(-${foodCons.toFixed(0)}/t)` : undefined}
              />
              <ResourceBar
                label="Water"
                value={civ.resources.water}
                capacity={cap}
                color="#4cb4df"
                extra={waterCons ? `(-${waterCons.toFixed(0)}/t)` : undefined}
              />
              <ResourceBar
                label="Wood"
                value={civ.resources.wood ?? 0}
                capacity={cap}
                color="#c79253"
              />
              <ResourceBar
                label="Stone"
                value={civ.resources.stone ?? 0}
                capacity={cap}
                color="#9aa8bd"
              />
            </div>

            <div className="civ-footer">
              <span
                className="action-chip"
                title={civ.last_decision?.rationale ?? "No action executed yet"}
              >
                Action: {civ.last_decision?.action ?? "idle"}
              </span>
              <span className="world-meta">
                Cap {Math.round(cap)} &middot; Lv.{civ.tech_level}
              </span>
            </div>
          </article>
        );
      })}
    </div>
  );
}
