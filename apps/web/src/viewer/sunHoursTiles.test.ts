import { describe, expect, it } from "vitest";
import {
  levelFor,
  mapPosition,
  placeTile,
  sameWindow,
  type SunHoursIndex,
  tilesOf,
  tileUrl,
  windowAt,
  windowFit,
} from "./sunHoursTiles";

// "ECEF" here is the map itself: E = x, N = y; a tile of 4 cells.
const fit = (c: number, r: number, m: number) => [1, 0, 0, -c * m, 0, 1, 0, -r * m, 0, 0, 1, 0];
const level = (cell: number, keys: [number, number][]) => ({
  cell,
  tiles: Object.fromEntries(keys.map(([c, r]) => [`${c}_${r}`, fit(c, r, 4 * cell)])),
});
const index: SunHoursIndex = {
  schema: "berlin-lab/sunhours-tiles@1",
  size: 4,
  scale: 15,
  no_data: 255,
  url: "L{level}/{col}_{row}.png",
  levels: [
    level(1, [
      [10, 20],
      [11, 20],
      [10, 21],
    ]),
    level(2, [[5, 10]]),
  ],
};

describe("sun hours tiles", () => {
  it("takes coarser cells further away, within the pyramid", () => {
    expect(levelFor(index, 100)).toBe(0);
    expect(levelFor(index, 1000)).toBe(1);
    expect(levelFor(index, 50000)).toBe(1);
  });

  it("finds the map position through the nearest tile", () => {
    const p = mapPosition(index, [45.5, 81, 0]);
    expect(p?.[0]).toBeCloseTo(45.5);
    expect(p?.[1]).toBeCloseTo(81);
  });

  it("centres the window on the target and lists only existing tiles", () => {
    const w = windowAt(index, [42, 82], 0, 3);
    expect(w).toEqual({ level: 0, col: 9, row: 19 });
    expect(tilesOf(index, w, 3).map((t) => t.key)).toEqual(["10_20", "11_20", "10_21"]);
    expect(sameWindow(w, windowAt(index, [42.4, 82.3], 0, 3))).toBe(true);
    expect(tileUrl(index, 0, "10_20")).toBe("L0/10_20.png");
  });

  it("measures from the window's south-west corner", () => {
    const w = windowAt(index, [42, 82], 0, 3);
    const f = windowFit(index, w, 3);
    // Window starts at E 36, N 76.
    expect(f && f[0] * 42 + f[3]).toBeCloseTo(6);
    expect(f && f[5] * 82 + f[7]).toBeCloseTo(6);
    expect(windowFit(index, { level: 0, col: 100, row: 100 }, 3)).toBeNull();
  });

  it("puts a tile into every block, north up", () => {
    const size = 2;
    const count = 2;
    const tile = new Uint8Array(size * size * 4 * 4).map((_, i) => 1 + Math.floor(i / (size * size * 4)));
    const target = new Uint8Array((size * count) ** 2 * 4 * 4);
    placeTile(target, tile, size, count, 1, 0);
    const at = (x: number, y: number) => target[(y * size * count + x) * 4];
    // South row of tiles is the lower half of each block.
    expect(at(2, 0)).toBe(0);
    expect(at(2, 2)).toBe(1);
    expect(at(1, 2)).toBe(0);
    expect(at(3, 4 + 3)).toBe(2);
    expect(at(2, 12 + 2)).toBe(4);
  });
});
