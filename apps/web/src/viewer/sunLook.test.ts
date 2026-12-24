import { describe, expect, it } from "vitest";
import { casterBias, sunLook } from "./sunLook";

describe("sunLook", () => {
  it("turns shadows off and darkens the scene at night", () => {
    const night = sunLook(-20);
    expect(night.shadows).toBe(false);
    expect(night.sun).toEqual([0, 0, 0]);
    expect(Math.max(...night.ambient)).toBeLessThan(0.3);
    expect(night.phase).toBe("Nacht");
  });

  it("has visible shadows and neutral light at midday", () => {
    const noon = sunLook(60);
    expect(noon.shadows).toBe(true);
    expect(noon.shadowDarkness).toBeCloseTo(0.5);
    expect(noon.phase).toBe("Tag");
    // Near-neutral sun colour: red and blue within 15 %.
    expect(noon.sun[0] / noon.sun[2]).toBeLessThan(1.15);
  });

  it("warms the light at golden hour", () => {
    const low = sunLook(5);
    expect(low.phase).toBe("Goldene Stunde");
    expect(low.sun[0]).toBeGreaterThan(low.sun[2] * 2);
  });

  it("changes continuously around sunrise", () => {
    for (let e = -8; e < 25; e += 0.5) {
      const a = sunLook(e).ambient[0];
      const b = sunLook(e + 0.5).ambient[0];
      expect(Math.abs(b - a)).toBeLessThan(0.05);
    }
  });

  it("fades the haze without jumps from night to day", () => {
    for (let e = -12; e < 30; e += 0.5)
      for (let i = 0; i < 3; i++)
        expect(Math.abs(sunLook(e + 0.5).haze[i] - sunLook(e).haze[i])).toBeLessThan(0.06);
    expect(sunLook(3).haze[0]).toBeGreaterThan(sunLook(3).haze[2]);
    expect(sunLook(40).haze[2]).toBeGreaterThan(sunLook(40).haze[0]);
  });

  it("scales the direct term", () => {
    expect(sunLook(40, 2).sun[1]).toBeCloseTo(sunLook(40, 1).sun[1] * 2);
  });
});

describe("casterBias", () => {
  it("is the base value with the sun overhead and grows as the sun sinks", () => {
    expect(casterBias(1, 90)).toBeCloseTo(1);
    expect(casterBias(1, 30)).toBeCloseTo(2);
    expect(casterBias(1, 5)).toBeCloseTo(4); // capped at 1 / 0.25
    expect(casterBias(0, 20)).toBe(0);
  });
});
