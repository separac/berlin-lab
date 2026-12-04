import { describe, expect, it } from "vitest";
import { decodeHeightGrid, packShadowTexture, shadowHeights, type HeightGrid } from "./splatShadow";

/** 40 × 40 cells of 1 m, one 10 m high block in cells 20..24 (east) × 20..24 (north). */
function block(): HeightGrid {
  const width = 40;
  const height = 40;
  const heights = new Float32Array(width * height).fill(NaN);
  for (let j = 20; j < 25; j++) for (let i = 20; i < 25; i++) heights[j * width + i] = 10;
  return { origin: [0, 0], cell: 1, width, height, heights };
}

const at = (g: HeightGrid, v: Float32Array, i: number, j: number) => v[j * g.width + i];

describe("shadowHeights", () => {
  it("throws the shadow away from the sun with length height / tan(elevation)", () => {
    const g = block();
    // Sun in the south (azimuth 180), 45 degrees: the shadow falls north, 10 m long.
    const { values, floor } = shadowHeights(g, 180, 45);
    expect(at(g, values, 22, 25)).toBeCloseTo(9, 5); // 1 m north of the block
    expect(at(g, values, 22, 34)).toBeCloseTo(0, 5); // 10 m north: shadow ends at the ground
    expect(at(g, values, 22, 36)).toBeLessThan(0);
    expect(at(g, values, 22, 15)).toBe(floor); // south of the block: nothing upstream
    expect(at(g, values, 10, 30)).toBe(floor); // beside the shadow
  });

  it("handles diagonal sun directions", () => {
    const g = block();
    // Sun in the south-west at 45 degrees: shadow to the north-east.
    const { values } = shadowHeights(g, 225, 45);
    const d = Math.SQRT2; // one diagonal cell
    expect(at(g, values, 25, 25)).toBeCloseTo(10 - d, 4);
    expect(at(g, values, 10, 10)).toBeLessThan(0);
  });

  it("keeps the roof lit and shades the far wall", () => {
    const g = block();
    const { values } = shadowHeights(g, 180, 30);
    // Inside the block the upstream roof is as high as the point: roof stays lit.
    expect(at(g, values, 22, 22)).toBeLessThan(10);
    // The cell north of the block sees the roof: a wall point at 5 m is shaded.
    expect(at(g, values, 22, 25)).toBeGreaterThan(5);
  });

  it("puts everything in shadow when the sun is down", () => {
    const g = block();
    const { values } = shadowHeights(g, 180, -2);
    expect(Math.min(...values)).toBeGreaterThan(1000);
  });
});

describe("height map codec", () => {
  it("decodes the pipeline JSON and packs centimetres into two bytes", () => {
    // 2 × 1 grid: no roof, 12.34 m with offset -17 and 1 cm units.
    const q = [0, Math.round((12.34 + 17) / 0.01)];
    const bytes = String.fromCharCode(q[0] & 255, q[0] >> 8, q[1] & 255, q[1] >> 8);
    const g = decodeHeightGrid({
      schema: "berlin-lab/heightmap@1",
      origin: [-1, -2],
      cell: 0.5,
      width: 2,
      height: 1,
      scale: 0.01,
      offset: -17,
      data: btoa(bytes),
    });
    expect(Number.isNaN(g.heights[0])).toBe(true);
    expect(g.heights[1]).toBeCloseTo(12.34, 4);
    const tex = packShadowTexture({ values: new Float32Array([2.5]), floor: 0 });
    expect((tex[0] << 8) | tex[1]).toBe(250);
  });
});
