import { describe, expect, it } from "vitest";
import { FLIGHT_DURATION_S, REFERENCE_FLIGHT, sampleFlight } from "./referenceFlight";

describe("reference flight", () => {
  it("keyframes are strictly increasing in time and stay above 100 m", () => {
    for (let i = 1; i < REFERENCE_FLIGHT.length; i++) {
      expect(REFERENCE_FLIGHT[i].t).toBeGreaterThan(REFERENCE_FLIGHT[i - 1].t);
    }
    expect(Math.min(...REFERENCE_FLIGHT.map((k) => k.height))).toBeGreaterThanOrEqual(100);
  });

  it("sampling hits keyframes exactly and interpolates headings across north", () => {
    const k = REFERENCE_FLIGHT[3];
    expect(sampleFlight(k.t)).toMatchObject({ lon: k.lon, lat: k.lat, height: k.height });
    const h = sampleFlight(0.5, [
      { t: 0, lon: 0, lat: 0, height: 100, heading: 350, pitch: 0 },
      { t: 1, lon: 0, lat: 0, height: 100, heading: 10, pitch: 0 },
    ]).heading;
    expect(h === 0 || h === 360).toBe(true);
    expect(sampleFlight(FLIGHT_DURATION_S + 5)).toEqual(REFERENCE_FLIGHT[REFERENCE_FLIGHT.length - 1]);
  });
});
