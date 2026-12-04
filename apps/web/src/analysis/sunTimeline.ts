/**
 * Sun timeline for one tapped point (B-026, D-031).
 *
 * For every step of a day the sun direction comes from SolarCore; a ray from
 * the point towards the sun is tested against
 *   - the LoD2 roof height map (buildings as a height field, bl-lod2-heightmap),
 *   - the tree crowns of the Berlin tree register as ellipsoids (bl-trees).
 * That is the same geometry that casts the shadows in the LoD2 mode, so the
 * timeline and the picture agree. One day in 5-minute steps is a few hundred
 * rays and takes a few milliseconds, so it runs in the browser on tap; the area
 * wide atlas stays an offline step (B-044, CLAUDE.md rule 2).
 * Pure functions, no WebGL.
 */
import type { HeightGrid } from "../viewer/splatShadow";

/** One crown in the local ENU frame of the photomesh tileset, metres. */
export interface Crown {
  e: number;
  n: number;
  ground: number;
  base: number;
  top: number;
  r: number;
  deciduous: boolean;
}

/** JSON written by `bl-trees`. */
export interface TreesDoc {
  schema: string;
  /** Column-major 4×4 local-to-ECEF matrix of the frame the numbers are in. */
  transform: number[];
  columns: string[];
  leaf_season: { from: [number, number]; to: [number, number] };
  tilesets: { deciduous?: string; evergreen?: string };
  trees: number[][];
}

export interface Trees {
  transform: number[];
  crowns: Crown[];
  leafSeason: { from: [number, number]; to: [number, number] };
  tilesets: { deciduous?: string; evergreen?: string };
}

export function decodeTrees(doc: TreesDoc): Trees {
  if (doc.schema !== "berlin-lab/trees@1") throw new Error(`unknown trees schema ${doc.schema}`);
  const col = (name: string) => {
    const i = doc.columns.indexOf(name);
    if (i < 0) throw new Error(`trees.json lacks column ${name}`);
    return i;
  };
  const [e, n, g, b, t, r, d] = [
    "east",
    "north",
    "ground",
    "crown_base",
    "top",
    "crown_radius",
    "deciduous",
  ].map(col);
  return {
    transform: doc.transform,
    leafSeason: doc.leaf_season,
    tilesets: doc.tilesets,
    crowns: doc.trees.map((row) => ({
      e: row[e],
      n: row[n],
      ground: row[g],
      base: row[b],
      top: row[t],
      r: row[r],
      deciduous: row[d] === 1,
    })),
  };
}

/** Broadleaf trees carry leaves between the two dates (month, day; both inclusive). */
export function inLeafSeason(day: string, season: Trees["leafSeason"]): boolean {
  const [, m, d] = day.split("-").map(Number);
  const v = m * 100 + d;
  return v >= season.from[0] * 100 + season.from[1] && v <= season.to[0] * 100 + season.to[1];
}

/**
 * What the sun does at a point: up and shining, blocked by a building or a
 * leafy crown, or shining through a bare broadleaf crown (winter).
 */
export type Exposure = "night" | "sun" | "bare" | "tree" | "building";

const MAX_RAY_M = 1500;
const SUN_RADIUS_DEG = 0.27;
/** Horizontal distance before the march starts; the tapped cell may hold the roof edge it stands under. */
const START_M = 1;

const gridMaxCache = new WeakMap<HeightGrid, number>();
function gridMax(grid: HeightGrid): number {
  let m = gridMaxCache.get(grid);
  if (m === undefined) {
    m = -Infinity;
    for (const v of grid.heights) if (v > m) m = v;
    gridMaxCache.set(grid, m);
  }
  return m;
}

/** True if a building of the height map rises above the ray from p towards the sun. */
export function blockedByBuilding(
  grid: HeightGrid,
  p: [number, number, number],
  azimuthDeg: number,
  elevationDeg: number,
): boolean {
  const az = (azimuthDeg * Math.PI) / 180;
  const dx = Math.sin(az);
  const dy = Math.cos(az);
  const tanE = Math.tan((elevationDeg * Math.PI) / 180);
  const top = gridMax(grid);
  const step = grid.cell / 2;
  const { origin, cell, width, height, heights } = grid;
  for (let t = START_M; t < MAX_RAY_M; t += step) {
    const z = p[2] + t * tanE;
    if (z > top) return false;
    const i = Math.floor((p[0] + dx * t - origin[0]) / cell);
    const j = Math.floor((p[1] + dy * t - origin[1]) / cell);
    if (i < 0 || j < 0 || i >= width || j >= height) return false;
    const h = heights[j * width + i];
    if (h > z) return true; // NaN (no roof) compares false
  }
  return false;
}

/** First crown the ray from p towards the sun passes through, or null. */
export function crownOnRay(
  crowns: Crown[],
  p: [number, number, number],
  azimuthDeg: number,
  elevationDeg: number,
): Crown | null {
  const az = (azimuthDeg * Math.PI) / 180;
  const el = (elevationDeg * Math.PI) / 180;
  const d = [Math.sin(az) * Math.cos(el), Math.cos(az) * Math.cos(el), Math.sin(el)];
  let best: Crown | null = null;
  let bestT = Infinity;
  for (const c of crowns) {
    const h = (c.top - c.base) / 2;
    if (h <= 0 || c.r <= 0) continue;
    // Scale the ellipsoid to a unit sphere and solve |o + t·d|² = 1.
    const ox = (p[0] - c.e) / c.r;
    const oy = (p[1] - c.n) / c.r;
    const oz = (p[2] - (c.base + h)) / h;
    const vx = d[0] / c.r;
    const vy = d[1] / c.r;
    const vz = d[2] / h;
    const a = vx * vx + vy * vy + vz * vz;
    const b = 2 * (ox * vx + oy * vy + oz * vz);
    const k = ox * ox + oy * oy + oz * oz - 1;
    const disc = b * b - 4 * a * k;
    if (disc < 0) continue;
    const far = (-b + Math.sqrt(disc)) / (2 * a);
    if (far <= 0) continue; // crown lies behind the point
    const near = Math.max(0, (-b - Math.sqrt(disc)) / (2 * a));
    if (near < bestT) {
      bestT = near;
      best = c;
    }
  }
  return best;
}

/**
 * A tap on a tree lands on its crown. The question then is "how sunny is it
 * under this tree", so the point drops to the ground below the crown.
 */
export function groundUnderCrown(crowns: Crown[], p: [number, number, number]): [number, number, number] {
  for (const c of crowns) {
    const h = (c.top - c.base) / 2;
    if (h <= 0 || c.r <= 0) continue;
    const dx = (p[0] - c.e) / (c.r * 1.2);
    const dy = (p[1] - c.n) / (c.r * 1.2);
    const dz = (p[2] - (c.base + h)) / (h * 1.2);
    if (dx * dx + dy * dy + dz * dz <= 1) return [p[0], p[1], c.ground];
  }
  return p;
}

export interface Scene {
  grid: HeightGrid | null;
  crowns: Crown[];
  /** Broadleaf crowns carry leaves (otherwise the sun shines through them). */
  leaves: boolean;
}

export function exposure(
  scene: Scene,
  p: [number, number, number],
  azimuthDeg: number,
  elevationDeg: number,
): Exposure {
  // Sunrise and sunset count from the upper rim of the disc.
  if (elevationDeg <= -SUN_RADIUS_DEG) return "night";
  if (scene.grid && blockedByBuilding(scene.grid, p, azimuthDeg, elevationDeg)) return "building";
  const crown = crownOnRay(scene.crowns, p, azimuthDeg, elevationDeg);
  if (!crown) return "sun";
  return crown.deciduous && !scene.leaves ? "bare" : "tree";
}

export interface Sample {
  /** Minutes after local midnight. */
  minute: number;
  exposure: Exposure;
}

export interface Timeline {
  stepMin: number;
  samples: Sample[];
  /** Minutes with direct sun, including sun through bare crowns. */
  sunMinutes: number;
  /** Of these, minutes through bare broadleaf crowns. */
  bareMinutes: number;
  daylightMinutes: number;
  /** First and last minute with the sun above the horizon, null on polar days. */
  sunrise: number | null;
  sunset: number | null;
  /** Sunny periods as [start, end) in minutes. */
  sunny: [number, number][];
}

export const isSunny = (x: Exposure) => x === "sun" || x === "bare";

/**
 * Sample a day. `sunAt(minute)` returns the sun position for that local time,
 * so the caller decides the date, time zone and location (SolarCore).
 */
export function dayTimeline(
  scene: Scene,
  p: [number, number, number],
  sunAt: (minute: number) => { azimuth: number; elevation: number },
  stepMin = 5,
): Timeline {
  const samples: Sample[] = [];
  for (let m = 0; m < 24 * 60; m += stepMin) {
    const s = sunAt(m + stepMin / 2);
    samples.push({ minute: m, exposure: exposure(scene, p, s.azimuth, s.elevation) });
  }
  const day = samples.filter((s) => s.exposure !== "night");
  const sunny: [number, number][] = [];
  for (const s of samples) {
    if (!isSunny(s.exposure)) continue;
    const last = sunny[sunny.length - 1];
    if (last && last[1] === s.minute) last[1] = s.minute + stepMin;
    else sunny.push([s.minute, s.minute + stepMin]);
  }
  return {
    stepMin,
    samples,
    sunMinutes: samples.filter((s) => isSunny(s.exposure)).length * stepMin,
    bareMinutes: samples.filter((s) => s.exposure === "bare").length * stepMin,
    daylightMinutes: day.length * stepMin,
    sunrise: day.length ? day[0].minute : null,
    sunset: day.length ? day[day.length - 1].minute + stepMin : null,
    sunny,
  };
}

/** "6 h 35 min", "45 min", "0 min". */
export function formatDuration(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  if (h === 0) return `${m} min`;
  return m === 0 ? `${h} h` : `${h} h ${m} min`;
}

/** "09:05" */
export function formatClock(minutes: number): string {
  const m = Math.round(minutes) % (24 * 60);
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}
