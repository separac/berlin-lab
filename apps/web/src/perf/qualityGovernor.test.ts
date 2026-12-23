import { describe, expect, it } from "vitest";
import { QualityGovernor, restScale, type QualityState } from "./qualityGovernor";

/** Drives the governor with a simulated renderer whose frame time depends on the state. */
function drive(g: QualityGovernor, cost: (s: QualityState) => number, frames: number, t = 0): number {
  for (let i = 0; i < frames; i++) {
    t += cost(g.state);
    g.frame(t, true);
  }
  return t;
}
const make = () => new QualityGovernor({ baseScale: 1, restScale: () => 2 });

describe("quality governor", () => {
  it("draws the resting picture in device pixels and drops to base while moving", () => {
    const g = make();
    expect(g.state).toEqual({ scale: 2, detail: 1 });
    const t = drive(g, () => 10, 10);
    expect(g.state.scale).toBe(1);
    g.rest();
    expect(g.state.scale).toBe(2);
    // The one sharp frame itself is not motion.
    g.frame(t + 300, false);
    expect(g.isMoving).toBe(false);
  });

  it("ignores single frames from loading tiles", () => {
    const g = make();
    for (let i = 1; i <= 20; i++) g.frame(i * 16, false);
    expect(g.isMoving).toBe(false);
  });

  it("recognises motion on a very slow device and waits longer for rest", () => {
    const g = make();
    drive(g, () => 450, 5);
    expect(g.isMoving).toBe(true);
    expect(g.restAfterMs).toBe(900);
  });

  it("lowers the resolution when pixels are the limit", () => {
    const g = make();
    drive(g, (s) => 40 * s.scale ** 2, 300);
    expect(g.state.scale).toBeLessThan(0.85);
    expect(g.state.detail).toBe(1);
  });

  it("keeps full resolution when fewer pixels do not help, and tries coarser tiles", () => {
    const g = make();
    drive(g, (s) => 40 / s.detail, 600);
    expect(g.state.scale).toBe(1);
    expect(g.state.detail).toBeGreaterThan(1);
  });

  it("leaves everything as it is when nothing helps", () => {
    const g = make();
    drive(g, () => 45, 1000);
    expect(g.state).toEqual({ scale: 1, detail: 1 });
  });

  it("does not touch a fast renderer", () => {
    const g = make();
    drive(g, () => 8, 1000);
    expect(g.state).toEqual({ scale: 1, detail: 1 });
  });

  it("goes back up when the load is gone", () => {
    const g = make();
    const t = drive(g, (s) => 40 * s.scale ** 2, 300);
    drive(g, () => 8, 2000, t);
    expect(g.state.scale).toBe(1);
  });

  it("does not oscillate for ever between two levels", () => {
    const g = make();
    // Full quality is slow, one step down is very fast: the worst case for a hysteresis.
    let t = 0;
    let changes = 0;
    let before = g.state.scale;
    for (let i = 0; i < 6000; i++) {
      t += g.state.scale < 1 ? 8 : 30;
      g.frame(t, true);
      if (g.state.scale !== before) changes++;
      before = g.state.scale;
    }
    expect(changes).toBeLessThan(24);
  });

  it("caps the resting picture by device pixels and by area", () => {
    expect(restScale({ width: 390, height: 844 }, 3, 4)).toBe(2);
    expect(restScale({ width: 1800, height: 1300 }, 2, 6)).toBeCloseTo(1.6, 1);
    expect(restScale({ width: 1800, height: 1300 }, 1, 6)).toBe(1);
    expect(restScale({ width: 5000, height: 3000 }, 2, 6)).toBe(1);
  });
});
