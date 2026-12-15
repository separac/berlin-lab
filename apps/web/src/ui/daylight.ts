/**
 * The light of one day for the time slider (B-072): sun elevation every few minutes,
 * sunrise, sunset and solar noon, and a CSS gradient from night blue over the golden
 * hours to daylight. Pure, so it is tested without a renderer.
 */

export interface DayCurve {
  /** Minutes after midnight of each sample. */
  step: number;
  /** Apparent elevation in degrees per sample, from 0:00 to 24:00. */
  elevation: number[];
  /** Minutes after midnight, null when the sun does not rise or set that day. */
  sunrise: number | null;
  sunset: number | null;
  /** Minute of the highest sun. */
  noon: number;
  /** Highest elevation in degrees. */
  maxElevation: number;
}

/** Apparent elevation of the sun's upper limb at sunrise and sunset, degrees. */
export const HORIZON_DEG = -0.833;

export function dayCurve(elevationAt: (minute: number) => number, step = 10): DayCurve {
  const elevation: number[] = [];
  for (let m = 0; m <= 24 * 60; m += step) elevation.push(elevationAt(m));
  let sunrise: number | null = null;
  let sunset: number | null = null;
  let noon = 0;
  for (let i = 0; i < elevation.length; i++) {
    if (elevation[i] > elevation[noon]) noon = i;
    if (i === 0) continue;
    const a = elevation[i - 1] - HORIZON_DEG;
    const b = elevation[i] - HORIZON_DEG;
    // Linear interpolation between the two samples around the crossing.
    const at = (i - 1 + a / (a - b)) * step;
    if (a < 0 && b >= 0 && sunrise === null) sunrise = at;
    if (a >= 0 && b < 0) sunset = at;
  }
  return { step, elevation, sunrise, sunset, noon: noon * step, maxElevation: elevation[noon] };
}

/** Sky colour for a sun elevation: night, blue hour, golden hour, day. */
export function skyColour(elevation: number): string {
  const stops: [number, [number, number, number]][] = [
    [-18, [9, 13, 26]],
    [-8, [27, 36, 72]],
    [-3, [96, 72, 128]],
    [0, [222, 120, 78]],
    [6, [245, 168, 74]],
    [15, [247, 205, 120]],
    [40, [252, 232, 180]],
  ];
  if (elevation <= stops[0][0]) return rgb(stops[0][1]);
  for (let i = 1; i < stops.length; i++) {
    const [e1, c1] = stops[i];
    if (elevation <= e1) {
      const [e0, c0] = stops[i - 1];
      const t = (elevation - e0) / (e1 - e0);
      return rgb([0, 1, 2].map((k) => c0[k] + (c1[k] - c0[k]) * t) as [number, number, number]);
    }
  }
  return rgb(stops[stops.length - 1][1]);
}

function rgb([r, g, b]: [number, number, number]): string {
  return `rgb(${Math.round(r)}, ${Math.round(g)}, ${Math.round(b)})`;
}

/** Left-to-right CSS gradient over the day, one stop per hour (enough for a smooth bar). */
export function dayGradient(curve: DayCurve): string {
  const per = Math.round(60 / curve.step);
  const stops: string[] = [];
  for (let i = 0; i < curve.elevation.length; i += per) {
    const pct = ((i * curve.step) / (24 * 60)) * 100;
    stops.push(`${skyColour(curve.elevation[i])} ${pct.toFixed(2)}%`);
  }
  return `linear-gradient(90deg, ${stops.join(", ")})`;
}

/** Compass direction of an azimuth in German, e.g. 225 -> "SW". */
export function compassName(azimuth: number): string {
  const names = ["N", "NO", "O", "SO", "S", "SW", "W", "NW"];
  return names[Math.round((((azimuth % 360) + 360) % 360) / 45) % 8];
}
