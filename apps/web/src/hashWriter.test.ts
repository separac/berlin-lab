import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createHashWriter } from "./hashWriter";

describe("createHashWriter", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("writes once after a slider drag instead of once per minute", () => {
    const replace = vi.fn();
    const w = createHashWriter(replace, 400);
    // A drag from noon to 23:59, one change per frame.
    for (let m = 720; m < 1440; m++) {
      w.set(`t=${m}`);
      vi.advanceTimersByTime(16);
    }
    expect(replace).not.toHaveBeenCalled();
    vi.advanceTimersByTime(400);
    expect(replace).toHaveBeenCalledTimes(1);
    expect(replace).toHaveBeenLastCalledWith("t=1439");
  });

  it("survives Safari's rate limit error", () => {
    const replace = vi.fn<(hash: string) => void>(() => {
      throw new DOMException("Attempt to use history.replaceState() more than 100 times", "SecurityError");
    });
    const w = createHashWriter(replace, 10);
    w.set("a");
    expect(() => vi.advanceTimersByTime(10)).not.toThrow();
    // The failed hash is tried again with the next change.
    replace.mockImplementation(() => undefined);
    w.set("a");
    vi.advanceTimersByTime(10);
    expect(replace).toHaveBeenCalledTimes(2);
  });

  it("skips writing the same hash twice and can flush or cancel", () => {
    const replace = vi.fn();
    const w = createHashWriter(replace, 100);
    w.set("x");
    w.flush();
    w.set("x");
    vi.advanceTimersByTime(100);
    expect(replace).toHaveBeenCalledTimes(1);
    w.set("y");
    w.cancel();
    vi.advanceTimersByTime(100);
    expect(replace).toHaveBeenCalledTimes(1);
  });
});
