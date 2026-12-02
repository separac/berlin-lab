/** Runs the reference flight on a ViewerAdapter and produces a benchmark result (B-004). */
import { summarize, type FrameSummary } from "../perf/frameStats";
import type { LoadedTileset, SunCheck, ViewerAdapter } from "../viewer/ViewerAdapter";
import { FLIGHT_DURATION_S, REFERENCE_FLIGHT, sampleFlight } from "./referenceFlight";

export interface FlightResult {
  schema: "berlin-lab/flight@1";
  label: string;
  timestamp: string;
  gitCommit: string;
  userAgent: string;
  devicePixelRatio: number;
  viewport: { width: number; height: number };
  canvas: { width: number; height: number; resolutionScale: number };
  /** ms from page start until globe and all tilesets reported their first view as loaded. */
  firstUsableSceneMs: number | null;
  flightDurationMs: number;
  frames: FrameSummary;
  /** Same-origin resources only; cross-origin entries report 0 without Timing-Allow-Origin. */
  bytes: { total: number; tiles: number };
  tilesets: LoadedTileset[];
  sun: SunCheck | null;
}

export interface FlightOptions {
  label: string;
  firstUsableSceneMs: number | null;
}

function transferredBytes(): { total: number; tiles: number } {
  let total = 0;
  let tiles = 0;
  for (const e of performance.getEntriesByType("resource") as PerformanceResourceTiming[]) {
    total += e.transferSize;
    if (/\.(glb|b3dm|i3dm|pnts|subtree)(\?|$)|tileset\.json/.test(e.name)) tiles += e.transferSize;
  }
  return { total, tiles };
}

export function runReferenceFlight(adapter: ViewerAdapter, opts: FlightOptions): Promise<FlightResult> {
  return new Promise((resolve) => {
    const frameTimes: number[] = [];
    let start: number | null = null;
    let last = 0;

    const tick = (now: number) => {
      if (start === null) {
        start = now;
        last = now;
      } else {
        frameTimes.push(now - last);
        last = now;
      }
      const t = (now - start) / 1000;
      adapter.setView(sampleFlight(t, REFERENCE_FLIGHT));
      if (t < FLIGHT_DURATION_S) {
        requestAnimationFrame(tick);
        return;
      }
      resolve({
        schema: "berlin-lab/flight@1",
        label: opts.label,
        timestamp: new Date().toISOString(),
        gitCommit: __GIT_COMMIT__,
        userAgent: navigator.userAgent,
        devicePixelRatio: window.devicePixelRatio,
        viewport: { width: window.innerWidth, height: window.innerHeight },
        canvas: adapter.canvasSize(),
        firstUsableSceneMs: opts.firstUsableSceneMs,
        flightDurationMs: now - start,
        frames: summarize(frameTimes),
        bytes: transferredBytes(),
        tilesets: adapter.loadedTilesets(),
        sun: adapter.sunCheck(),
      });
    };
    requestAnimationFrame(tick);
  });
}
