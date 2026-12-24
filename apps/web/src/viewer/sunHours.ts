/**
 * Sun hours map (bl-sunhours, B-044): hours of direct sun on roofs and ground for
 * the 21st of every month, computed offline from LoD2 and tree crowns. The viewer
 * blends the two months around the shown date and colours upward-facing surfaces.
 */

export interface SunHoursDoc {
  schema: "berlin-lab/sunhours@1";
  origin: [number, number];
  cell: number;
  size: [number, number];
  image: string;
  scale: number;
  /** Rows of a 3x4 affine map ECEF -> (E - e0, N - n0, H). */
  ecef_to_map: number[][];
  days: { date: string; steps: number }[];
}

/** Day of the year (0-based, UTC) of a date. */
function dayOfYear(d: Date): number {
  return (
    (Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()) - Date.UTC(d.getUTCFullYear(), 0, 1)) /
    864e5
  );
}

/**
 * The two computed months around a date and the blend weight of the second:
 * the maps hold the 21st of each month, so 6 May lies between 21 April (index 3)
 * and 21 May (index 4). The year wraps from December to January.
 */
export function monthMix(date: Date): [number, number, number] {
  const year = date.getUTCFullYear();
  const doy = dayOfYear(date);
  const anchors = Array.from({ length: 12 }, (_, m) => dayOfYear(new Date(Date.UTC(year, m, 21))));
  const len = dayOfYear(new Date(Date.UTC(year, 11, 31))) + 1;
  for (let m = 0; m < 12; m++) {
    const a = anchors[m];
    const b = m < 11 ? anchors[m + 1] : anchors[0] + len;
    let d = doy;
    if (m === 11 && d < anchors[0]) d += len;
    if (d >= a && d < b) return [m, (m + 1) % 12, (d - a) / (b - a)];
  }
  // Before 21 January: between December (previous year) and January.
  const a = anchors[11] - len;
  return [11, 0, (doy - a) / (anchors[0] - a)];
}

/** Hours of the legend's colour stops, shared by shader and legend. */
export const SUN_HOURS_MAX = 14;

/** Colour ramp from deep blue (no sun) over violet and orange to light yellow. */
export const SUN_HOURS_RAMP: [number, number, number][] = [
  [0.12, 0.16, 0.45],
  [0.45, 0.25, 0.6],
  [0.9, 0.4, 0.3],
  [1.0, 0.7, 0.2],
  [1.0, 0.95, 0.6],
];

export function rampCss(): string {
  const stops = SUN_HOURS_RAMP.map(
    ([r, g, b], i) =>
      `rgb(${Math.round(r * 255)} ${Math.round(g * 255)} ${Math.round(b * 255)}) ${(i / (SUN_HOURS_RAMP.length - 1)) * 100}%`,
  );
  return `linear-gradient(to right, ${stops.join(", ")})`;
}

/**
 * Fragment code appended to the sun shader. u_sunGrid: cell size, months per row block
 * (4 in one map, 3 in tiles), width and height in cells. Eye space -> map metres through
 * u_eyeToMap (camera inverse view times the ECEF fit, built in doubles on the CPU),
 * then the month blocks of the texture are read with texelFetch: image row 0 is the
 * north edge of block 0, and the texture holds the rows in that order.
 */
export const SUN_HOURS_GLSL = `
vec3 sunHoursRamp(float x) {
  x = clamp(x, 0.0, 1.0) * 4.0;
  vec3 c0 = vec3(${SUN_HOURS_RAMP[0].join(", ")});
  vec3 c1 = vec3(${SUN_HOURS_RAMP[1].join(", ")});
  vec3 c2 = vec3(${SUN_HOURS_RAMP[2].join(", ")});
  vec3 c3 = vec3(${SUN_HOURS_RAMP[3].join(", ")});
  vec3 c4 = vec3(${SUN_HOURS_RAMP[4].join(", ")});
  if (x < 1.0) return mix(c0, c1, x);
  if (x < 2.0) return mix(c1, c2, x - 1.0);
  if (x < 3.0) return mix(c2, c3, x - 2.0);
  return mix(c3, c4, x - 3.0);
}
float sunHoursAt(ivec2 cell, float month) {
  int m = int(month);
  int perBlock = int(u_sunGrid.y);
  int block = m / perBlock;
  int ch = m - block * perBlock;
  int h = int(u_sunGrid.w);
  ivec2 t = ivec2(cell.x, block * h + (h - 1 - cell.y));
  vec4 v = texelFetch(u_sunHours, t, 0);
  float b = ch == 0 ? v.r : ch == 1 ? v.g : ch == 2 ? v.b : v.a;
  // 255 marks cells without data (more than any day has).
  return b > 0.998 ? -1.0 : b * 255.0 / u_sunMonths.w;
}
void applySunHours(vec3 pEC, vec3 nEC, inout czm_modelMaterial material) {
  if (u_sunOverlay < 0.5) return;
  vec3 m = (u_eyeToMap * vec4(pEC, 1.0)).xyz;
  vec3 nMap = normalize(mat3(u_eyeToMap) * nEC);
  if (nMap.z < 0.55) return;
  vec2 c = m.xy / u_sunGrid.x;
  if (c.x < 0.0 || c.y < 0.0 || c.x >= u_sunGrid.z || c.y >= u_sunGrid.w) return;
  ivec2 cell = ivec2(c);
  float h0 = sunHoursAt(cell, u_sunMonths.x);
  if (h0 < 0.0) return;
  float hrs = mix(h0, sunHoursAt(cell, u_sunMonths.y), u_sunMonths.z);
  material.diffuse = mix(material.diffuse, sunHoursRamp(hrs / ${SUN_HOURS_MAX.toFixed(1)}), 0.7);
}
`;
