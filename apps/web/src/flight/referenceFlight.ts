/**
 * Reference flight (B-004): fixed, time-based keyframes around Museumsinsel.
 * Time-based means a slow device drops frames instead of flying slower, so
 * every run covers the same views and loads the same tiles.
 */
export interface Keyframe {
  /** Seconds from flight start. */
  t: number;
  lon: number;
  lat: number;
  /** Ellipsoid height of the camera in metres. */
  height: number;
  /** Degrees, 0 = north. */
  heading: number;
  /** Degrees, negative looks down. */
  pitch: number;
}

const C = { lon: 13.3989, lat: 52.5192 };
const M_PER_DEG_LAT = 111_320;
const M_PER_DEG_LON = 111_320 * Math.cos((C.lat * Math.PI) / 180);

/** Camera position at distance d (m) from the centre, looking at it from bearing b. */
function around(b: number, d: number, height: number, pitch: number, t: number): Keyframe {
  const rad = (b * Math.PI) / 180;
  return {
    t,
    lon: C.lon - (Math.sin(rad) * d) / M_PER_DEG_LON,
    lat: C.lat - (Math.cos(rad) * d) / M_PER_DEG_LAT,
    height,
    heading: b,
    pitch,
  };
}

export const REFERENCE_FLIGHT: readonly Keyframe[] = [
  // 1. Overview from the south-west at 900 m.
  around(45, 1500, 900, -30, 0),
  around(45, 900, 600, -30, 6),
  // 2. Orbit 360 degrees at 300 m height, 500 m from the centre.
  ...Array.from({ length: 9 }, (_, i) => around(45 + i * 45, 500, 300, -28, 10 + i * 3)),
  // 3. Close-up near the minimum height, then climb out.
  around(90, 180, 120, -18, 40),
  around(180, 150, 110, -15, 46),
  around(225, 1200, 800, -35, 54),
];

export const FLIGHT_DURATION_S = REFERENCE_FLIGHT[REFERENCE_FLIGHT.length - 1].t;

const lerp = (a: number, b: number, f: number) => a + (b - a) * f;
/** Interpolate headings along the shorter arc. */
function lerpAngle(a: number, b: number, f: number): number {
  const d = ((b - a + 540) % 360) - 180;
  return (a + d * f + 360) % 360;
}

/** Smoothly interpolated keyframe at time t (seconds), clamped to the flight. */
export function sampleFlight(t: number, frames: readonly Keyframe[] = REFERENCE_FLIGHT): Keyframe {
  if (t <= frames[0].t) return frames[0];
  const last = frames[frames.length - 1];
  if (t >= last.t) return last;
  let i = 0;
  while (frames[i + 1].t < t) i++;
  const a = frames[i];
  const b = frames[i + 1];
  const raw = (t - a.t) / (b.t - a.t);
  const f = raw * raw * (3 - 2 * raw); // smoothstep, avoids jerks at keyframes
  return {
    t,
    lon: lerp(a.lon, b.lon, f),
    lat: lerp(a.lat, b.lat, f),
    height: lerp(a.height, b.height, f),
    heading: lerpAngle(a.heading, b.heading, f),
    pitch: lerp(a.pitch, b.pitch, f),
  };
}
