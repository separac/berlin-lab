/** Frame-time statistics for the reference flight (B-004, PERFORMANCE.md). */

export interface FrameSummary {
  count: number;
  p50: number;
  p95: number;
  p99: number;
  max: number;
  /** Frames longer than 100 ms (Gate M1, point 4). */
  over100ms: number;
  /** Median frames per second derived from p50. */
  medianFps: number;
}

/** Nearest-rank percentile on a copy of the input, p in [0, 100]. */
export function percentile(values: readonly number[], p: number): number {
  if (values.length === 0) return Number.NaN;
  const sorted = [...values].sort((a, b) => a - b);
  const rank = Math.ceil((p / 100) * sorted.length);
  return sorted[Math.min(sorted.length, Math.max(1, rank)) - 1];
}

export function summarize(frameTimesMs: readonly number[]): FrameSummary {
  const p50 = percentile(frameTimesMs, 50);
  return {
    count: frameTimesMs.length,
    p50,
    p95: percentile(frameTimesMs, 95),
    p99: percentile(frameTimesMs, 99),
    max: frameTimesMs.length ? Math.max(...frameTimesMs) : Number.NaN,
    over100ms: frameTimesMs.filter((t) => t > 100).length,
    medianFps: p50 > 0 ? 1000 / p50 : Number.NaN,
  };
}

/** Gate M1, point 4, checked against a summary. */
export function meetsFrameGate(s: FrameSummary): boolean {
  return s.p50 <= 16.7 && s.p95 <= 20 && s.over100ms === 0;
}
