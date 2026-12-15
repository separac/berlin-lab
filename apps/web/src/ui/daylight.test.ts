import { describe, expect, it } from "vitest";
import { fromWallClock, sunPosition } from "@berlin-lab/solar-core";
import { compassName, dayCurve, dayGradient, skyColour } from "./daylight";

const BERLIN = { latitude: 52.5192, longitude: 13.3989, elevation: 35 };
const at = (month: number, day: number) => (m: number) =>
  sunPosition(
    fromWallClock({ year: 2026, month, day, hour: Math.floor(m / 60) % 24, minute: m % 60 }),
    BERLIN,
  ).apparentElevation;

describe("dayCurve", () => {
  it("finds sunrise and sunset in Berlin at midsummer within a few minutes", () => {
    const c = dayCurve(at(6, 21), 5);
    // timeanddate: 4:43 and 21:33 CEST
    expect(c.sunrise).toBeGreaterThan(4 * 60 + 38);
    expect(c.sunrise).toBeLessThan(4 * 60 + 48);
    expect(c.sunset).toBeGreaterThan(21 * 60 + 28);
    expect(c.sunset).toBeLessThan(21 * 60 + 38);
    expect(c.maxElevation).toBeGreaterThan(60);
  });

  it("has a short low day at midwinter", () => {
    const c = dayCurve(at(12, 21), 5);
    expect(c.sunrise).toBeGreaterThan(8 * 60);
    expect(c.sunset).toBeLessThan(16 * 60);
    expect(c.maxElevation).toBeLessThan(15);
    expect(c.noon).toBeGreaterThan(11 * 60 + 45);
    expect(c.noon).toBeLessThan(12 * 60 + 30);
  });

  it("reports no sunrise for a day without sun", () => {
    const c = dayCurve(() => -10);
    expect(c.sunrise).toBeNull();
    expect(c.sunset).toBeNull();
  });
});

describe("colours", () => {
  it("goes from dark night to bright day", () => {
    expect(skyColour(-30)).toBe("rgb(9, 13, 26)");
    expect(skyColour(60)).toBe("rgb(252, 232, 180)");
  });

  it("builds one gradient stop per hour", () => {
    const g = dayGradient(dayCurve(at(3, 20), 10));
    expect(g.startsWith("linear-gradient(90deg,")).toBe(true);
    expect(g.match(/rgb\(/g)).toHaveLength(25);
  });

  it("names compass directions", () => {
    expect(compassName(0)).toBe("N");
    expect(compassName(225)).toBe("SW");
    expect(compassName(-90)).toBe("W");
  });
});
