/**
 * SolarCore: sun position from time and place (B-009, E4).
 * Pure TypeScript, no UI or network dependencies.
 */
import { deltaT as deltaTFor } from "./deltaT";
import { spa } from "./spa";

export { deltaT } from "./deltaT";
export { fromWallClock, type WallClock } from "./timezone";

export interface Location {
  latitude: number;
  longitude: number;
  /** Height above sea level in metres (affects parallax only marginally). */
  elevation?: number;
}

export interface Atmosphere {
  /** hPa, default 1013.25. */
  pressure?: number;
  /** degrees Celsius, default 12. */
  temperature?: number;
}

export interface SunPosition {
  /** Degrees clockwise from north (0 = N, 90 = E, 180 = S, 270 = W). */
  azimuth: number;
  /** Geometric elevation above the horizon in degrees (use this for shadows). */
  elevation: number;
  /** Elevation including atmospheric refraction (what the eye sees). */
  apparentElevation: number;
}

/**
 * Sun position for an instant. Date objects are absolute instants, so time
 * zones and daylight saving time do not matter here; the UI converts
 * Europe/Berlin wall-clock time to an instant before calling this.
 */
export function sunPosition(date: Date, loc: Location, atm: Atmosphere = {}): SunPosition {
  const unixSeconds = date.getTime() / 1000;
  const r = spa({
    unixSeconds,
    latitude: loc.latitude,
    longitude: loc.longitude,
    elevation: loc.elevation ?? 0,
    pressure: atm.pressure ?? 1013.25,
    temperature: atm.temperature ?? 12,
    deltaT: deltaTFor(date.getUTCFullYear(), 6),
    atmosRefract: 0.5667,
  });
  return { azimuth: r.azimuth, elevation: r.elevation, apparentElevation: r.apparentElevation };
}

/**
 * Unit vector pointing from the observer towards the sun in a local
 * East-North-Up frame. Renderers convert it to their own frame.
 */
export function sunDirectionENU(pos: Pick<SunPosition, "azimuth" | "elevation">): [number, number, number] {
  const az = (pos.azimuth * Math.PI) / 180;
  const el = (pos.elevation * Math.PI) / 180;
  return [Math.sin(az) * Math.cos(el), Math.cos(az) * Math.cos(el), Math.sin(el)];
}

/**
 * Length of the shadow of a vertical object of the given height on flat
 * ground. Infinity when the sun is at or below the horizon. Used by the
 * analytical shadow test in E4.
 */
export function shadowLength(height: number, elevationDeg: number): number {
  if (elevationDeg <= 0) return Number.POSITIVE_INFINITY;
  return height / Math.tan((elevationDeg * Math.PI) / 180);
}
