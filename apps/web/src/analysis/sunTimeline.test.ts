import { describe, expect, it } from "vitest";
import type { HeightGrid } from "../viewer/splatShadow";
import {
  blockedByBuilding,
  crownOnRay,
  dayTimeline,
  decodeTrees,
  exposure,
  formatClock,
  formatDuration,
  groundUnderCrown,
  inLeafSeason,
  type Crown,
} from "./sunTimeline";

/** 100 m × 100 m, 1 m cells, a 20 m high block from x 60..70 (all y). */
function wallGrid(): HeightGrid {
  const width = 100;
  const height = 100;
  const heights = new Float32Array(width * height).fill(NaN);
  for (let j = 0; j < height; j++) for (let i = 60; i < 70; i++) heights[j * width + i] = 20;
  return { origin: [0, 0], cell: 1, width, height, heights };
}

const tree: Crown = { e: 10, n: 0, ground: 0, base: 4, top: 14, r: 3, deciduous: true };

describe("blockedByBuilding", () => {
  const g = wallGrid();
  it("blocks a low eastern sun behind the block", () => {
    // 10 m west of the block, block 20 m high: blocked below atan(20/10) = 63°.
    expect(blockedByBuilding(g, [50, 50, 0], 90, 60)).toBe(true);
    expect(blockedByBuilding(g, [50, 50, 0], 90, 65)).toBe(false);
  });
  it("does not block the sun from the other side", () => {
    expect(blockedByBuilding(g, [50, 50, 0], 270, 10)).toBe(false);
  });
  it("sees over the block from its roof", () => {
    expect(blockedByBuilding(g, [65, 50, 21], 90, 5)).toBe(false);
  });
});

describe("crownOnRay", () => {
  it("hits a crown between the point and the sun", () => {
    // Crown centre 10 m east at 9 m height: elevation atan(9/10) ≈ 42°.
    expect(crownOnRay([tree], [0, 0, 0], 90, 42)).toBe(tree);
    expect(crownOnRay([tree], [0, 0, 0], 90, 70)).toBeNull();
    expect(crownOnRay([tree], [0, 0, 0], 270, 42)).toBeNull();
  });
  it("counts a point under the crown as shaded at high sun", () => {
    expect(crownOnRay([tree], [10, 0, 1], 180, 80)).toBe(tree);
  });
});

describe("groundUnderCrown", () => {
  it("moves a tap on a crown to the ground below it", () => {
    expect(groundUnderCrown([tree], [12, 0, 12])).toEqual([12, 0, 0]);
    expect(groundUnderCrown([tree], [30, 0, 12])).toEqual([30, 0, 12]);
  });
});

describe("exposure", () => {
  it("separates night, buildings, leafy and bare crowns", () => {
    const scene = { grid: wallGrid(), crowns: [{ ...tree, e: 40, n: 50 }], leaves: true };
    expect(exposure(scene, [30, 50, 0], 90, -1)).toBe("night");
    expect(exposure(scene, [30, 50, 0], 90, 45)).toBe("tree");
    expect(exposure({ ...scene, leaves: false }, [30, 50, 0], 90, 45)).toBe("bare");
    expect(exposure(scene, [30, 50, 0], 90, 20)).toBe("building");
    expect(exposure(scene, [30, 50, 0], 270, 30)).toBe("sun");
  });
});

describe("dayTimeline", () => {
  it("adds up sunny periods and daylight", () => {
    // Sun rises at 06:00 in the east, crosses south, sets at 18:00 in the west.
    const sunAt = (m: number) => ({
      azimuth: 90 + ((m - 360) / 720) * 180,
      elevation: m < 360 || m > 1080 ? -5 : 40 * Math.sin(((m - 360) / 720) * Math.PI),
    });
    // Block west of the point: the afternoon sun is gone once it swings west and sinks.
    const g = wallGrid();
    const t = dayTimeline({ grid: g, crowns: [], leaves: true }, [50, 50, 0], (m) => {
      const s = sunAt(m);
      return { azimuth: (s.azimuth + 180) % 360, elevation: s.elevation };
    });
    expect(t.daylightMinutes).toBe(720);
    expect(t.sunrise).toBe(360);
    expect(t.sunset).toBe(1080);
    expect(t.sunMinutes).toBeGreaterThan(0);
    expect(t.sunMinutes).toBeLessThan(720);
    const total = t.sunny.reduce((s, [a, b]) => s + b - a, 0);
    expect(total).toBe(t.sunMinutes);
  });
});

describe("helpers", () => {
  it("formats durations and clock times", () => {
    expect(formatDuration(395)).toBe("6 h 35 min");
    expect(formatDuration(45)).toBe("45 min");
    expect(formatDuration(120)).toBe("2 h");
    expect(formatClock(545)).toBe("09:05");
  });
  it("knows the leaf season", () => {
    const s = { from: [4, 20] as [number, number], to: [11, 5] as [number, number] };
    expect(inLeafSeason("2026-06-21", s)).toBe(true);
    expect(inLeafSeason("2026-12-04", s)).toBe(false);
    expect(inLeafSeason("2026-04-20", s)).toBe(true);
    expect(inLeafSeason("2026-11-06", s)).toBe(false);
  });
  it("decodes bl-trees output", () => {
    const t = decodeTrees({
      schema: "berlin-lab/trees@1",
      transform: Array(16).fill(0),
      columns: ["east", "north", "ground", "crown_base", "top", "crown_radius", "deciduous"],
      leaf_season: { from: [4, 20], to: [11, 5] },
      tilesets: { deciduous: "deciduous/tileset.json" },
      trees: [[1, 2, 3, 5, 15, 4, 0]],
    });
    expect(t.crowns[0]).toEqual({ e: 1, n: 2, ground: 3, base: 5, top: 15, r: 4, deciduous: false });
  });
});
