import { MouseEvent, useEffect, useRef } from "react";
import type {
  Civilization,
  DisasterEvent,
  TerrainType,
  Tile,
  WorldMap,
} from "../types/simulation";

export type MapOverlay =
  | "terrain"
  | "elevation"
  | "temperature"
  | "rainfall"
  | "resources"
  | "climate";

export const TERRAIN_COLORS: Record<TerrainType, string> = {
  deep_ocean: "#0c2240",
  ocean: "#15416e",
  coast: "#2d749c",
  lake: "#2d8cb8",
  river: "#4cb4df",
  plains: "#76a656",
  forest: "#2f6e3f",
  hills: "#9e8d62",
  mountain: "#7d7977",
  desert: "#d4b46a",
  tundra: "#8c9c90",
  snow: "#e6eef5",
};

const CLIMATE_COLORS: Record<string, string> = {
  Polar: "#bdd7ee",
  Alpine: "#8f85a8",
  Arid: "#d9a452",
  Temperate: "#5ca668",
  Subtropical: "#9bc456",
  Tropical: "#2b8a57",
};

const CIV_COLORS = ["#ffcb47", "#ff6b6b", "#5ce1e6", "#c77dff", "#ff9f43", "#4ade80"];

interface WorldMapCanvasProps {
  worldMap: WorldMap;
  civilizations: Civilization[];
  activeDisasters: DisasterEvent[];
  overlay: MapOverlay;
  selectedTile: Tile | null;
  onSelectTile: (tile: Tile) => void;
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function tileFill(tile: Tile, overlay: MapOverlay): string {
  if (overlay === "elevation") {
    const shade = Math.round(clamp(tile.elevation, 0, 1) * 235) + 12;
    return `rgb(${shade}, ${shade}, ${Math.min(255, shade + 10)})`;
  }
  if (overlay === "temperature") {
    const t = clamp((tile.temperature_c + 20) / 55, 0, 1);
    const r = Math.round(40 + t * 210);
    const g = Math.round(120 + (1 - Math.abs(t - 0.5) * 2) * 100);
    const b = Math.round(230 - t * 195);
    return `rgb(${r}, ${g}, ${b})`;
  }
  if (overlay === "rainfall") {
    const m = clamp(tile.rainfall_mm / 2000, 0, 1);
    const r = Math.round(205 - m * 185);
    const g = Math.round(190 - m * 70);
    const b = Math.round(120 + m * 125);
    return `rgb(${r}, ${g}, ${b})`;
  }
  if (overlay === "climate") {
    return CLIMATE_COLORS[tile.climate_zone] ?? "#556677";
  }

  const [r, g, b] = hexToRgb(TERRAIN_COLORS[tile.terrain]);
  // Subtle elevation shading to give landforms visual depth.
  const factor = 0.84 + tile.elevation * 0.34;
  return `rgb(${clamp(Math.round(r * factor), 0, 255)}, ${clamp(
    Math.round(g * factor),
    0,
    255
  )}, ${clamp(Math.round(b * factor), 0, 255)})`;
}

export function WorldMapCanvas({
  worldMap,
  civilizations,
  activeDisasters,
  overlay,
  selectedTile,
  onSelectTile,
}: WorldMapCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const cellSize = 18;
  const widthPx = worldMap.width * cellSize;
  const heightPx = worldMap.height * cellSize;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.clearRect(0, 0, widthPx, heightPx);

    for (const tile of worldMap.tiles) {
      const px = tile.x * cellSize;
      const py = tile.y * cellSize;
      ctx.fillStyle = tileFill(tile, overlay);
      ctx.fillRect(px, py, cellSize, cellSize);

      // Draw crisp grid border for readability.
      ctx.strokeStyle = "rgba(8, 12, 22, 0.22)";
      ctx.lineWidth = 0.7;
      ctx.strokeRect(px, py, cellSize, cellSize);

      // Resource deposit markers in resource overlay mode.
      if (overlay === "resources") {
        const res = tile.resources;
        if (res.iron?.quantity > 0) {
          ctx.fillStyle = "#e0e6f0";
          ctx.beginPath();
          ctx.arc(px + 5, py + 5, 2.8, 0, Math.PI * 2);
          ctx.fill();
        }
        if (res.copper?.quantity > 0) {
          ctx.fillStyle = "#f2994a";
          ctx.beginPath();
          ctx.arc(px + 13, py + 5, 2.8, 0, Math.PI * 2);
          ctx.fill();
        }
        if (res.coal?.quantity > 0) {
          ctx.fillStyle = "#181d26";
          ctx.fillRect(px + 11, py + 11, 5, 5);
        }
        if (res.wood?.quantity >= 60) {
          ctx.fillStyle = "#62e38f";
          ctx.beginPath();
          ctx.arc(px + 5, py + 13, 2.4, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    }

    // Highlight active disaster zones.
    for (const d of activeDisasters) {
      const cx = (d.epicenter_x + 0.5) * cellSize;
      const cy = (d.epicenter_y + 0.5) * cellSize;
      ctx.strokeStyle = "#ff5b5b";
      ctx.fillStyle = "rgba(255, 91, 91, 0.16)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(cx, cy, d.radius * cellSize, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }

    // Highlight selected tile.
    if (selectedTile) {
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 2.2;
      ctx.strokeRect(
        selectedTile.x * cellSize + 1,
        selectedTile.y * cellSize + 1,
        cellSize - 2,
        cellSize - 2
      );
    }

    // Draw civilization settlement markers on top.
    civilizations.forEach((civ, idx) => {
      if (civ.spawn_x === null || civ.spawn_y === null) return;
      const cx = (civ.spawn_x + 0.5) * cellSize;
      const cy = (civ.spawn_y + 0.5) * cellSize;
      const color = CIV_COLORS[idx % CIV_COLORS.length];

      ctx.fillStyle = "rgba(6, 10, 18, 0.85)";
      ctx.beginPath();
      ctx.arc(cx, cy, 8, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = color;
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.arc(cx, cy, 7, 0, Math.PI * 2);
      ctx.stroke();

      ctx.fillStyle = color;
      ctx.font = "bold 9px system-ui, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(civ.name.slice(0, 1).toUpperCase(), cx, cy + 0.5);
    });
  }, [worldMap, civilizations, activeDisasters, overlay, selectedTile, widthPx, heightPx]);

  function handleClick(e: MouseEvent<HTMLCanvasElement>) {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    const gx = Math.floor(((e.clientX - rect.left) * scaleX) / cellSize);
    const gy = Math.floor(((e.clientY - rect.top) * scaleY) / cellSize);
    const tile = worldMap.tiles.find((t) => t.x === gx && t.y === gy);
    if (tile) onSelectTile(tile);
  }

  return (
    <div className="map-container">
      <canvas
        ref={canvasRef}
        width={widthPx}
        height={heightPx}
        className="world-canvas"
        onClick={handleClick}
        title="Click any tile to inspect its geography and resources"
      />
      <div className="legend-row">
        {(Object.entries(TERRAIN_COLORS) as [TerrainType, string][]).map(
          ([terrain, color]) => (
            <div key={terrain} className="legend-item">
              <span className="legend-swatch" style={{ background: color }} />
              <span>{terrain.replace("_", " ")}</span>
            </div>
          )
        )}
      </div>
      {overlay === "resources" && (
        <div className="legend-row" style={{ marginTop: 6 }}>
          <span className="legend-item">
            <span className="legend-dot" style={{ background: "#e0e6f0" }} />
            Iron
          </span>
          <span className="legend-item">
            <span className="legend-dot" style={{ background: "#f2994a" }} />
            Copper
          </span>
          <span className="legend-item">
            <span className="legend-swatch" style={{ background: "#181d26", border: "1px solid #666" }} />
            Coal
          </span>
          <span className="legend-item">
            <span className="legend-dot" style={{ background: "#62e38f" }} />
            Dense Wood
          </span>
        </div>
      )}
    </div>
  );
}
