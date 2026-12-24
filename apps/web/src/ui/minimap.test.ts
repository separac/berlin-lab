import { describe, expect, it } from "vitest";
import { frameFor, project, unproject } from "./minimapGeometry";

const F = { lon: 13.4, lat: 52.52, radius: 1000 };

describe("minimap", () => {
  it("puts the centre in the middle and north up", () => {
    expect(project(F, 200, 13.4, 52.52)).toEqual([100, 100]);
    const [, y] = project(F, 200, 13.4, 52.525);
    expect(y).toBeLessThan(100);
  });

  it("round-trips pixels and lon/lat", () => {
    const [lon, lat] = unproject(F, 200, 37, 151);
    const [x, y] = project(F, 200, lon, lat);
    expect(x).toBeCloseTo(37, 6);
    expect(y).toBeCloseTo(151, 6);
  });

  it("frames the data with a minimum size", () => {
    expect(frameFor({ lon: 1, lat: 2, radius: 100 }, F).radius).toBe(1200);
    expect(frameFor(null, F)).toBe(F);
  });
});
