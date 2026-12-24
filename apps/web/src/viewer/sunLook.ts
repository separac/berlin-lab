/**
 * How the scene looks for a given sun elevation: ambient light, direct sun
 * light and shadow strength. Pure function so it can be tested without WebGL.
 *
 * The photomesh texture already contains the light of the survey flight, so the
 * shader only modulates it: ambient (sky) times texture plus a direct term for
 * faces turned towards the sun. Values are linear multipliers on the texture.
 */
export type Rgb = [number, number, number];

export interface SunLook {
  /** Sky light, applied to every surface. */
  ambient: Rgb;
  /** Direct sun light, scaled by the cosine between face normal and sun. */
  sun: Rgb;
  /** Brightness inside a cast shadow, 0 = black, 1 = no visible shadow. */
  shadowDarkness: number;
  /** Shadow maps are pointless (and cost a pass) when the sun is down. */
  shadows: boolean;
  /** Colour of the air near the horizon, for haze and the empty ground around the city. */
  haze: Rgb;
  /** Short label for the UI. */
  phase: "Nacht" | "Dämmerung" | "Goldene Stunde" | "Tag";
}

const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
const smooth = (a: number, b: number, x: number) => {
  const t = clamp01((x - a) / (b - a));
  return t * t * (3 - 2 * t);
};
const mix = (a: Rgb, b: Rgb, t: number): Rgb => [
  a[0] + (b[0] - a[0]) * t,
  a[1] + (b[1] - a[1]) * t,
  a[2] + (b[2] - a[2]) * t,
];

const NIGHT_AMBIENT: Rgb = [0.12, 0.15, 0.25];
const TWILIGHT_AMBIENT: Rgb = [0.45, 0.42, 0.55];
const DAY_AMBIENT: Rgb = [0.62, 0.66, 0.72];
const LOW_SUN: Rgb = [0.75, 0.42, 0.18];
const NIGHT_HAZE: Rgb = [0.05, 0.06, 0.1];
const TWILIGHT_HAZE: Rgb = [0.64, 0.47, 0.4];
const LOW_HAZE: Rgb = [0.8, 0.64, 0.48];
const DAY_HAZE: Rgb = [0.74, 0.81, 0.89];
const HIGH_SUN: Rgb = [0.5, 0.48, 0.44];

/**
 * @param elevation geometric sun elevation in degrees (SolarCore)
 * @param directScale extra weight for the direct term; textures without baked
 *   light (delit) need more of it than the original photo texture.
 */
export function sunLook(elevation: number, directScale = 1): SunLook {
  // Civil twilight ends at -6 degrees; below that the city is lit by street lights only.
  const dusk = smooth(-6, 2, elevation);
  const day = smooth(2, 20, elevation);
  const ambient = mix(mix(NIGHT_AMBIENT, TWILIGHT_AMBIENT, dusk), DAY_AMBIENT, day);
  const sunStrength = smooth(-1, 6, elevation) * directScale;
  const sunColor = mix(LOW_SUN, HIGH_SUN, smooth(4, 30, elevation));
  const sun: Rgb = [sunColor[0] * sunStrength, sunColor[1] * sunStrength, sunColor[2] * sunStrength];
  const shadows = elevation > 0;
  // Low sun: long, softer-looking shadows; the sky fills them more relative to the weak direct light.
  const shadowDarkness = shadows ? 0.5 + 0.15 * (1 - smooth(3, 15, elevation)) : 1;
  const phase =
    elevation < -6 ? "Nacht" : elevation < 0 ? "Dämmerung" : elevation < 10 ? "Goldene Stunde" : "Tag";
  const evening = mix(
    mix(NIGHT_HAZE, TWILIGHT_HAZE, smooth(-9, -1, elevation)),
    LOW_HAZE,
    smooth(-1, 5, elevation),
  );
  const haze = mix(evening, DAY_HAZE, smooth(6, 22, elevation));
  return { ambient, sun, shadowDarkness, shadows, haze, phase };
}

/**
 * The mesh lies up to about a metre inside the LoD2 solids (benchmarks/align-lod2-…);
 * under a low sun the path through that layer gets longer, so the push grows with 1/sin(elevation).
 */
export function casterBias(baseMetres: number, sunElevationDeg: number): number {
  const s = Math.sin((Math.max(sunElevationDeg, 0) * Math.PI) / 180);
  return baseMetres / Math.max(s, 0.25);
}
