import { describe, expect, it } from "vitest";
import { meetsFrameGate, percentile, summarize } from "./frameStats";

describe("frameStats", () => {
  it("nearest-rank percentiles", () => {
    const v = Array.from({ length: 100 }, (_, i) => i + 1);
    expect(percentile(v, 50)).toBe(50);
    expect(percentile(v, 95)).toBe(95);
    expect(percentile(v, 99)).toBe(99);
    expect(percentile([7], 99)).toBe(7);
    expect(Number.isNaN(percentile([], 50))).toBe(true);
  });

  it("summary and gate", () => {
    const smooth = Array(1000).fill(16.6);
    expect(meetsFrameGate(summarize(smooth))).toBe(true);
    const oneHitch = [...smooth.slice(1), 120];
    const s = summarize(oneHitch);
    expect(s.over100ms).toBe(1);
    expect(meetsFrameGate(s)).toBe(false);
  });
});
