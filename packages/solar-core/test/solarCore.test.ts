import { describe, expect, it } from "vitest";
import reference from "./fixtures/pvlib-reference.json";
import { fromWallClock, shadowLength, sunDirectionENU, sunPosition } from "../src/index";

const loc = {
  latitude: reference.location.lat,
  longitude: reference.location.lon,
  elevation: reference.location.elevation_m,
};
const atm = { pressure: reference.pressure_pa / 100, temperature: reference.temperature_c };

/** Smallest angle between two azimuths in degrees. */
const azDiff = (a: number, b: number) => Math.abs(((a - b + 540) % 360) - 180);

describe("SolarCore against pvlib (NREL SPA), Gate M0 point 2", () => {
  it("matches azimuth and elevation within 0.01 deg for every hour of the year", () => {
    let maxAz = 0;
    let maxEl = 0;
    let maxApp = 0;
    for (const [t, az, el, app] of reference.rows as number[][]) {
      const p = sunPosition(new Date(t * 1000), loc, atm);
      maxEl = Math.max(maxEl, Math.abs(p.elevation - el));
      maxApp = Math.max(maxApp, Math.abs(p.apparentElevation - app));
      // Azimuth is ill-defined very close to the zenith/nadir; Berlin never gets there.
      maxAz = Math.max(maxAz, azDiff(p.azimuth, az));
    }
    console.info(
      `SolarCore vs pvlib, max abs diff [deg]: azimuth ${maxAz}, elevation ${maxEl}, apparent ${maxApp}`,
    );
    expect(reference.rows.length).toBe(8760);
    expect(maxEl).toBeLessThanOrEqual(0.01);
    expect(maxApp).toBeLessThanOrEqual(0.01);
    expect(maxAz).toBeLessThanOrEqual(0.01);
  });
});

describe("plausibility (independent of pvlib)", () => {
  it("summer solstice noon: sun due south at about 90 - 52.52 + 23.44 deg", () => {
    // Solar noon in Berlin on 21 June 2026 is close to 11:08 UTC.
    let best = { el: -90, az: 0 };
    for (let m = 0; m < 120; m++) {
      const p = sunPosition(new Date(Date.UTC(2026, 5, 21, 10, m)), loc, atm);
      if (p.elevation > best.el) best = { el: p.elevation, az: p.azimuth };
    }
    expect(best.el).toBeGreaterThan(60.8);
    expect(best.el).toBeLessThan(61.1);
    expect(Math.abs(best.az - 180)).toBeLessThan(1);
  });

  it("winter solstice noon elevation is about 14 deg", () => {
    const p = sunPosition(new Date(Date.UTC(2026, 11, 21, 11, 7)), loc, atm);
    expect(p.elevation).toBeGreaterThan(13.8);
    expect(p.elevation).toBeLessThan(14.2);
  });

  it("direction vector is a unit vector pointing south-up at noon", () => {
    const v = sunDirectionENU({ azimuth: 180, elevation: 45 });
    expect(Math.hypot(...v)).toBeCloseTo(1, 12);
    expect(v[0]).toBeCloseTo(0, 12);
    expect(v[1]).toBeCloseTo(-Math.SQRT1_2, 12);
    expect(v[2]).toBeCloseTo(Math.SQRT1_2, 12);
  });

  it("analytical shadow: 10 m pole at 45 deg casts 10 m, none below horizon", () => {
    expect(shadowLength(10, 45)).toBeCloseTo(10, 9);
    expect(shadowLength(10, -1)).toBe(Number.POSITIVE_INFINITY);
  });
});

describe("Europe/Berlin wall clock", () => {
  it("winter time is UTC+1, summer time UTC+2", () => {
    expect(fromWallClock({ year: 2026, month: 1, day: 15, hour: 12 }).toISOString()).toBe(
      "2026-01-15T11:00:00.000Z",
    );
    expect(fromWallClock({ year: 2026, month: 7, day: 15, hour: 12 }).toISOString()).toBe(
      "2026-07-15T10:00:00.000Z",
    );
  });

  it("non-existent 02:30 on 29 March 2026 is shifted to 03:30 CEST", () => {
    expect(fromWallClock({ year: 2026, month: 3, day: 29, hour: 2, minute: 30 }).toISOString()).toBe(
      "2026-03-29T01:30:00.000Z",
    );
  });

  it("ambiguous 02:30 on 25 October 2026 resolves to the earlier instant (CEST)", () => {
    expect(fromWallClock({ year: 2026, month: 10, day: 25, hour: 2, minute: 30 }).toISOString()).toBe(
      "2026-10-25T00:30:00.000Z",
    );
  });
});
