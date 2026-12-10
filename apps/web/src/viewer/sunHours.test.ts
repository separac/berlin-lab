import { describe, expect, it } from "vitest";
import { monthMix } from "./sunHours";

describe("monthMix", () => {
  it("is exactly one month on the 21st", () => {
    expect(monthMix(new Date(Date.UTC(2026, 5, 21)))).toEqual([5, 6, 0]);
  });
  it("blends between the 21st of two months", () => {
    const [a, b, t] = monthMix(new Date(Date.UTC(2026, 4, 6)));
    expect([a, b]).toEqual([3, 4]);
    expect(t).toBeCloseTo(15 / 30, 2);
  });
  it("wraps around the turn of the year", () => {
    const [a, b, t] = monthMix(new Date(Date.UTC(2026, 0, 5)));
    expect([a, b]).toEqual([11, 0]);
    expect(t).toBeGreaterThan(0.4);
    expect(t).toBeLessThan(0.6);
    const [c, d] = monthMix(new Date(Date.UTC(2026, 11, 28)));
    expect([c, d]).toEqual([11, 0]);
  });
});
