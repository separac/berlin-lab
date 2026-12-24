import { describe, expect, it } from "vitest";
import { TOUR_DURATION_S, tourCaption, tourMinutes, tourView } from "./goldenHour";

const place = { lon: 13.42, lat: 52.537, ground: 90 };
const angle = (a: number, b: number) => Math.abs(((a - b + 540) % 360) - 180);

describe("golden hour flight", () => {
  it("starts with the sun behind the camera and ends looking into it", () => {
    for (const azimuth of [229, 270, 313]) {
      expect(angle(tourView(0, place, azimuth).heading, azimuth)).toBeGreaterThan(165);
      expect(angle(tourView(TOUR_DURATION_S, place, azimuth).heading, azimuth)).toBeLessThan(1);
    }
  });

  it("stays above the roofs and never jumps", () => {
    let before = tourView(0, place, 300);
    for (let t = 0.1; t <= TOUR_DURATION_S; t += 0.1) {
      const v = tourView(t, place, 300);
      expect(v.height - place.ground).toBeGreaterThan(60);
      const metres = Math.hypot(
        (v.lon - before.lon) * 111_320 * Math.cos((52.537 * Math.PI) / 180),
        (v.lat - before.lat) * 111_320,
        v.height - before.height,
      );
      expect(metres).toBeLessThan(6); // 60 m/s at most
      expect(angle(v.heading, before.heading)).toBeLessThan(1);
      before = v;
    }
  });

  it("runs the clock forward from the afternoon over the sunset", () => {
    let last = -1;
    for (let t = 0; t <= TOUR_DURATION_S; t++) {
      const m = tourMinutes(t, 1296);
      expect(m).toBeGreaterThan(last);
      last = m;
    }
    expect(tourMinutes(0, 1296)).toBe(1296 - 105);
    expect(last).toBeCloseTo(1304, 5);
  });

  it("says only what follows from the sun position", () => {
    expect(tourCaption(45, 200)).toContain("wirft jetzt 22 m Schatten");
    expect(tourCaption(10, 60)).toContain("wirft jetzt 120 m Schatten");
    expect(tourCaption(0.2, 3)).toBe("Gleich geht die Sonne unter.");
    expect(tourCaption(-0.9, -1)).toBe("Sonnenuntergang.");
  });
});
