/**
 * Guided golden-hour flight (B-027): the last light of any day at any place.
 *
 * The path is built from the sun, not from a hand-made list of buildings: it starts with the
 * sun behind the camera (lit fronts), swings to side light (long shadows), sinks towards the
 * roofs and ends looking into the sunset. Works wherever the visitor is looking.
 */
import { shadowLength } from "@berlin-lab/solar-core";
import type { Keyframe } from "./referenceFlight";

export interface Place {
  lon: number;
  lat: number;
  /** Ellipsoid height of the ground there, metres. */
  ground: number;
}

/** Turn of the camera against the sunset azimuth, distance, height over ground, aim height. */
interface Shot {
  t: number;
  turn: number;
  distance: number;
  height: number;
  aim: number;
}

const SHOTS: readonly Shot[] = [
  { t: 0, turn: 172, distance: 620, height: 330, aim: 10 },
  { t: 9, turn: 140, distance: 460, height: 215, aim: 10 },
  { t: 19, turn: 92, distance: 330, height: 130, aim: 12 },
  { t: 29, turn: 44, distance: 270, height: 82, aim: 18 },
  { t: 38, turn: 10, distance: 270, height: 66, aim: 34 },
  { t: 48, turn: 0, distance: 330, height: 92, aim: 62 },
];
export const TOUR_DURATION_S = SHOTS[SHOTS.length - 1].t;

/** Clock during the flight: minutes relative to sunset. */
const FROM_MIN = -105;
const TO_MIN = 8;

const M_PER_DEG_LAT = 111_320;

/** Monotone cubic (Fritsch-Carlson) through the shots: no stops, no overshoot. */
function curve(x: readonly number[], y: readonly number[], at: number): number {
  const n = x.length;
  if (at <= x[0]) return y[0];
  if (at >= x[n - 1]) return y[n - 1];
  const slope = Array.from({ length: n - 1 }, (_, i) => (y[i + 1] - y[i]) / (x[i + 1] - x[i]));
  const tangent = Array.from({ length: n }, (_, i) => {
    // At rest at both ends, so the flight starts and stops softly.
    if (i === 0 || i === n - 1) return 0;
    const [a, b] = [slope[i - 1], slope[i]];
    return a * b <= 0 ? 0 : (2 * a * b) / (a + b);
  });
  let i = 0;
  while (x[i + 1] < at) i++;
  const h = x[i + 1] - x[i];
  const s = (at - x[i]) / h;
  return (
    y[i] * (1 + 2 * s) * (1 - s) ** 2 +
    h * tangent[i] * s * (1 - s) ** 2 +
    y[i + 1] * s * s * (3 - 2 * s) +
    h * tangent[i + 1] * s * s * (s - 1)
  );
}

const TIMES = SHOTS.map((s) => s.t);
const at = (t: number, key: Exclude<keyof Shot, "t">) =>
  curve(
    TIMES,
    SHOTS.map((s) => s[key]),
    t,
  );

/** Camera at second ``t`` of the flight around ``place``. */
export function tourView(t: number, place: Place, sunsetAzimuth: number): Keyframe {
  const heading = (((sunsetAzimuth + at(t, "turn")) % 360) + 360) % 360;
  const rad = (heading * Math.PI) / 180;
  const distance = at(t, "distance");
  const height = at(t, "height");
  return {
    t,
    lon: place.lon - (Math.sin(rad) * distance) / (M_PER_DEG_LAT * Math.cos((place.lat * Math.PI) / 180)),
    lat: place.lat - (Math.cos(rad) * distance) / M_PER_DEG_LAT,
    height: place.ground + height,
    heading,
    pitch: (-Math.atan2(height - at(t, "aim"), distance) * 180) / Math.PI,
  };
}

/** Minutes after midnight at second ``t``; the clock slows down towards the sunset. */
export function tourMinutes(t: number, sunset: number): number {
  const f = Math.min(1, Math.max(0, t / TOUR_DURATION_S));
  return sunset + FROM_MIN + (TO_MIN - FROM_MIN) * (1 - (1 - f) ** 1.6);
}

/** What the visitor sees, in numbers from the sun position; nothing is made up. */
export function tourCaption(elevation: number, minutesToSunset: number): string {
  if (elevation < 0.6) return minutesToSunset > 0 ? "Gleich geht die Sonne unter." : "Sonnenuntergang.";
  const shadow = shadowLength(HOUSE_M, elevation);
  const rounded = shadow > 100 ? Math.round(shadow / 10) * 10 : Math.round(shadow);
  return `Die Sonne steht ${elevation.toFixed(0)}° hoch. Ein ${HOUSE_M} m hohes Haus wirft jetzt ${rounded} m Schatten.`;
}
/** Eaves height of a typical Berlin house; the city's old building code allowed 22 m. */
const HOUSE_M = 22;
