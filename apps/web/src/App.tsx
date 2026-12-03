import { useEffect, useMemo, useRef, useState } from "react";
import { fromWallClock } from "@berlin-lab/solar-core";
import { readConfig } from "./config";
import { runReferenceFlight, type FlightResult } from "./flight/runFlight";
import { meetsFrameGate } from "./perf/frameStats";
import { ViewerAdapter } from "./viewer/ViewerAdapter";

declare global {
  interface Window {
    /** Hook for Playwright and manual runs in the device console. */
    __berlinLab?: {
      ready: boolean;
      firstUsableSceneMs: number | null;
      runFlight: () => Promise<FlightResult>;
      setWallClock: (iso: string) => void;
      sunCheck: () => ReturnType<ViewerAdapter["sunCheck"]>;
      sceneReady: () => boolean;
    };
  }
}

const config = readConfig();
const T0 = performance.now();

function todayAt(hour: number) {
  const d = new Date();
  return { year: d.getFullYear(), month: d.getMonth() + 1, day: d.getDate(), hour, minute: 0 };
}

export function App() {
  const container = useRef<HTMLDivElement>(null);
  const adapterRef = useRef<ViewerAdapter | null>(null);
  const [minutes, setMinutes] = useState(12 * 60);
  const [status, setStatus] = useState("lädt …");
  const [result, setResult] = useState<FlightResult | null>(null);

  // The viewer lives outside React state; React only owns the controls (CLAUDE.md rule 1).
  useEffect(() => {
    if (!container.current) return;
    const adapter = new ViewerAdapter(container.current, { basemap: config.basemap });
    adapterRef.current = adapter;
    adapter.setTime(fromWallClock(todayAt(12)));

    let firstUsable: number | null = null;
    const off = adapter.onPostRender(() => {
      if (firstUsable === null && adapter.sceneReady()) {
        firstUsable = performance.now() - T0;
        if (window.__berlinLab) window.__berlinLab.firstUsableSceneMs = firstUsable;
        setStatus(`erste Szene nach ${Math.round(firstUsable)} ms`);
      }
    });

    const runFlight = async () => {
      setStatus("Referenzflug läuft …");
      const r = await runReferenceFlight(adapter, { label: config.label, firstUsableSceneMs: firstUsable });
      setResult(r);
      setStatus(meetsFrameGate(r.frames) ? "Flug fertig: Gate M1 erfüllt" : "Flug fertig: Gate M1 verfehlt");
      return r;
    };

    window.__berlinLab = {
      ready: false,
      firstUsableSceneMs: null,
      runFlight,
      setWallClock: (iso) => {
        const [date, time = "12:00"] = iso.split("T");
        const [year, month, day] = date.split("-").map(Number);
        const [hour, minute] = time.split(":").map(Number);
        adapter.setTime(fromWallClock({ year, month, day, hour, minute }));
      },
      sunCheck: () => adapter.sunCheck(),
      sceneReady: () => adapter.sceneReady(),
    };

    Promise.all(config.tilesets.map((t) => adapter.addTileset(t, T0)))
      .catch((e: unknown) => setStatus(`Tileset-Fehler: ${String(e)}`))
      .finally(() => {
        if (config.focus && !config.autorun) adapter.focusFirstTileset();
        if (window.__berlinLab) window.__berlinLab.ready = true;
        if (config.autorun) void runFlight();
      });

    return () => {
      off();
      adapter.destroy();
      adapterRef.current = null;
      delete window.__berlinLab;
    };
  }, []);

  const downloadUrl = useMemo(
    () =>
      result
        ? URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], { type: "application/json" }))
        : null,
    [result],
  );
  useEffect(() => () => void (downloadUrl && URL.revokeObjectURL(downloadUrl)), [downloadUrl]);

  const onTime = (m: number) => {
    setMinutes(m);
    adapterRef.current?.setTime(fromWallClock({ ...todayAt(Math.floor(m / 60)), minute: m % 60 }));
  };

  const hh = String(Math.floor(minutes / 60)).padStart(2, "0");
  const mm = String(minutes % 60).padStart(2, "0");

  return (
    <>
      <div ref={container} className="viewer" />
      <div className="panel">
        <label>
          Uhrzeit (Berlin) {hh}:{mm}
          <input
            type="range"
            min={0}
            max={24 * 60 - 15}
            step={15}
            value={minutes}
            onChange={(e) => onTime(Number(e.target.value))}
          />
        </label>
        <button type="button" onClick={() => void window.__berlinLab?.runFlight()}>
          Referenzflug
        </button>
        <span className="status">{status}</span>
        {result && (
          <details>
            <summary>
              p50 {result.frames.p50.toFixed(1)} ms · p95 {result.frames.p95.toFixed(1)} ms · &gt;100 ms:{" "}
              {result.frames.over100ms}
            </summary>
            <textarea readOnly value={JSON.stringify(result, null, 2)} rows={12} />
            {/* A download link also works over plain http in the local network, unlike the clipboard API. */}
            <a
              download={`${result.label}-${result.timestamp.slice(0, 10)}.json`}
              href={downloadUrl ?? undefined}
            >
              JSON herunterladen
            </a>
          </details>
        )}
      </div>
    </>
  );
}
