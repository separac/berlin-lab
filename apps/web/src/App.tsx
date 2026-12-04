import { useEffect, useMemo, useRef, useState } from "react";
import { fromWallClock, type SunPosition } from "@berlin-lab/solar-core";
import { readConfig } from "./config";
import type { Keyframe } from "./flight/referenceFlight";
import { runReferenceFlight, type FlightResult } from "./flight/runFlight";
import { meetsFrameGate, summarize } from "./perf/frameStats";
import { ViewerAdapter, type ShadowSource } from "./viewer/ViewerAdapter";
import { sunLook } from "./viewer/sunLook";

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
      setView: (k: Keyframe) => void;
      tileMemory: () => ReturnType<ViewerAdapter["tileMemory"]>;
    };
  }
}

const config = readConfig();
const T0 = performance.now();

/** Date as YYYY-MM-DD in local time (the browser is assumed to be in or near Berlin). */
function isoDay(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function instant(day: string, minutes: number): Date {
  const [year, month, d] = day.split("-").map(Number);
  const m = Math.round(minutes);
  return fromWallClock({ year, month, day: d, hour: Math.floor(m / 60) % 24, minute: m % 60 });
}

const DAY_PRESETS: { label: string; day: () => string }[] = [
  { label: "Heute", day: () => isoDay(new Date()) },
  { label: "21. Juni", day: () => `${new Date().getFullYear()}-06-21` },
  { label: "21. Dez.", day: () => `${new Date().getFullYear()}-12-21` },
];

/** Simulated minutes per real second while the day animation runs. */
const PLAY_SPEED = 90;

/**
 * Weight of the direct sun term for delit textures: they carry no light of the
 * survey flight, so the sun in the shader has to supply the contrast.
 */
const DELIT_DIRECT_SCALE = 1.8;

export function App() {
  const container = useRef<HTMLDivElement>(null);
  const adapterRef = useRef<ViewerAdapter | null>(null);
  const [day, setDay] = useState(() => isoDay(new Date()));
  const [minutes, setMinutes] = useState(12 * 60);
  const [playing, setPlaying] = useState(false);
  const [shadows, setShadows] = useState(config.shadows);
  const [delit, setDelit] = useState(false);
  const [aiSharp, setAiSharp] = useState(false);
  const [altLoading, setAltLoading] = useState(false);
  const [shadowSource, setShadowSource] = useState<ShadowSource>(config.lod2 ? "lod2" : "mesh");
  const [analysisView, setAnalysisView] = useState(false);
  const [lod2Ready, setLod2Ready] = useState(false);
  const [splatView, setSplatView] = useState(false);
  const [splatsReady, setSplatsReady] = useState(false);
  const [sun, setSun] = useState<SunPosition | null>(null);
  const [status, setStatus] = useState("lädt …");
  const [frameInfo, setFrameInfo] = useState("");
  const [result, setResult] = useState<FlightResult | null>(null);

  // The viewer lives outside React state; React only owns the controls (CLAUDE.md rule 1).
  useEffect(() => {
    if (!container.current) return;
    const adapter = new ViewerAdapter(container.current, {
      basemap: config.basemap,
      shadowMapSize: config.shadowMapSize,
      tileCacheMb: config.tileCacheMb,
    });
    adapterRef.current = adapter;
    adapter.setShadows(config.shadows);

    let firstUsable: number | null = null;
    // Live frame time (median of the last two seconds) to compare mesh and splats on a device.
    let lastFrame = performance.now();
    let frameTimes: number[] = [];
    let lastReport = lastFrame;
    const off = adapter.onPostRender(() => {
      const now = performance.now();
      frameTimes.push(now - lastFrame);
      lastFrame = now;
      if (now - lastReport > 2000 && frameTimes.length > 0) {
        const s = summarize(frameTimes);
        setFrameInfo(`Bildzeit ${s.p50.toFixed(0)} ms (p95 ${s.p95.toFixed(0)})`);
        frameTimes = [];
        lastReport = now;
      }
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
      // Goes through React state so the panel shows the same time as the scene.
      setWallClock: (iso) => {
        const [date, time = "12:00"] = iso.split("T");
        const [hour, minute] = time.split(":").map(Number);
        setPlaying(false);
        setDay(date);
        setMinutes(hour * 60 + minute);
        adapter.setTime(instant(date, hour * 60 + minute));
      },
      sunCheck: () => adapter.sunCheck(),
      sceneReady: () => adapter.sceneReady(),
      setView: (k) => adapter.setView(k),
      tileMemory: () => adapter.tileMemory(),
    };

    if (config.lod2) {
      adapter.setShadowSource("lod2");
      adapter
        .addLod2(config.lod2, config.lod2Bias)
        .then(() => setLod2Ready(true))
        .catch((e: unknown) => setStatus(`LoD2 nicht geladen: ${String(e)}`));
    }

    if (config.splats) {
      adapter
        .addSplats(config.splats, config.heights, config.splatBias)
        .then(() => setSplatsReady(true))
        .catch((e: unknown) => setStatus(`Splats nicht geladen: ${String(e)}`));
    }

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

  // Sun follows date and time; the renderer is updated directly, React only shows the numbers.
  useEffect(() => {
    const adapter = adapterRef.current;
    if (!adapter) return;
    setSun(adapter.setTime(instant(day, minutes)));
  }, [day, minutes]);

  useEffect(() => adapterRef.current?.setShadows(shadows), [shadows]);
  useEffect(() => adapterRef.current?.setShadowSource(shadowSource), [shadowSource]);
  useEffect(() => adapterRef.current?.setAnalysisView(analysisView), [analysisView]);
  useEffect(() => adapterRef.current?.setSplatView(splatView), [splatView, splatsReady]);

  // The AI-sharpened variant (B-055) is built from the delit textures, so it implies "Entschattet".
  const showVariant = (nextDelit: boolean, nextAi: boolean) => {
    const adapter = adapterRef.current;
    if (!adapter) return;
    const source = nextAi ? config.ai : nextDelit ? config.alt : null;
    setDelit(nextDelit || nextAi);
    setAiSharp(nextAi);
    setAltLoading(true);
    adapter
      .showAlternative(source)
      .then(() => adapter.setDirectScale(source ? DELIT_DIRECT_SCALE : 1))
      .catch((e: unknown) => {
        setStatus(`Variante nicht geladen: ${String(e)}`);
        setDelit(false);
        setAiSharp(false);
      })
      .finally(() => setAltLoading(false));
  };

  // Day animation: advance the clock with requestAnimationFrame, wrap at midnight.
  useEffect(() => {
    if (!playing) return;
    let last = performance.now();
    let id = requestAnimationFrame(function tick(now) {
      const dt = (now - last) / 1000;
      last = now;
      setMinutes((m) => (m + dt * PLAY_SPEED) % (24 * 60));
      id = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(id);
  }, [playing]);

  const shown = Math.round(minutes);
  const hh = String(Math.floor(shown / 60) % 24).padStart(2, "0");
  const mm = String(shown % 60).padStart(2, "0");

  return (
    <>
      <div ref={container} className="viewer" />
      <div className="panel">
        <div className="row">
          <button
            type="button"
            className="play"
            aria-label={playing ? "Tagesablauf anhalten" : "Tagesablauf abspielen"}
            onClick={() => setPlaying((p) => !p)}
          >
            {playing ? "❚❚" : "▶"}
          </button>
          <label className="time">
            <span>
              <strong>
                {hh}:{mm}
              </strong>{" "}
              Uhr
              {sun && (
                <span className="sun">
                  {" "}
                  · Sonne {sun.elevation.toFixed(1)}° hoch, Azimut {sun.azimuth.toFixed(0)}°
                  {` · ${sunLook(sun.elevation).phase}`}
                </span>
              )}
            </span>
            <input
              type="range"
              min={0}
              max={24 * 60 - 1}
              step={1}
              value={shown}
              onChange={(e) => {
                setPlaying(false);
                setMinutes(Number(e.target.value));
              }}
            />
          </label>
        </div>
        <div className="row">
          <input type="date" value={day} onChange={(e) => e.target.value && setDay(e.target.value)} />
          {DAY_PRESETS.map((p) => (
            <button key={p.label} type="button" className="chip" onClick={() => setDay(p.day())}>
              {p.label}
            </button>
          ))}
          <label className="toggle">
            <input type="checkbox" checked={shadows} onChange={(e) => setShadows(e.target.checked)} />
            Schatten
          </label>
          {config.alt && (
            <label
              className="toggle"
              title="Eingebrannte Schatten des Bildflugs aus der Geometrie berechnet und aufgehellt"
            >
              <input
                type="checkbox"
                checked={delit}
                disabled={altLoading || aiSharp}
                onChange={(e) => showVariant(e.target.checked, false)}
              />
              Entschattet{altLoading ? " …" : ""}
            </label>
          )}
          {config.ai && (
            <label
              className="toggle"
              title="Test: Fototexturen der Nahstufe mit KI (Real-ESRGAN) doppelt so fein gerechnet; Details können erfunden sein"
            >
              <input
                type="checkbox"
                checked={aiSharp}
                disabled={altLoading}
                onChange={(e) => showVariant(delit, e.target.checked)}
              />
              KI-geschärft (Test)
            </label>
          )}
        </div>
        {config.lod2 && (
          <div className="row">
            <span className="label">Schatten aus</span>
            <button
              type="button"
              className={`chip${shadowSource === "lod2" ? " on" : ""}`}
              aria-pressed={shadowSource === "lod2"}
              disabled={!lod2Ready}
              title="Amtliche LoD2-Gebäude werfen die Schatten (unsichtbar, geprüfte Geometrie)"
              onClick={() => setShadowSource("lod2")}
            >
              LoD2-Gebäuden
            </button>
            <button
              type="button"
              className={`chip${shadowSource === "mesh" ? " on" : ""}`}
              aria-pressed={shadowSource === "mesh"}
              title="Das Fotomesh wirft die Schatten selbst, mit Bäumen, aber ungeprüft"
              onClick={() => setShadowSource("mesh")}
            >
              Fotomesh
            </button>
            <label className="toggle" title="LoD2-Gebäude statt Fotomesh zeigen">
              <input
                type="checkbox"
                checked={analysisView}
                disabled={!lod2Ready}
                onChange={(e) => setAnalysisView(e.target.checked)}
              />
              LoD2 zeigen
            </label>
          </div>
        )}
        {config.splats && (
          <div className="row">
            <span className="label">Darstellung</span>
            <button
              type="button"
              className={`chip${!splatView ? " on" : ""}`}
              aria-pressed={!splatView}
              onClick={() => setSplatView(false)}
            >
              Mesh
            </button>
            <button
              type="button"
              className={`chip${splatView ? " on" : ""}`}
              aria-pressed={splatView}
              disabled={!splatsReady}
              title="Gaussian Splats aus der entschatteten Textur, im Ausschnitt statt des Meshes"
              onClick={() => setSplatView(true)}
            >
              Splats{splatsReady ? "" : " …"}
            </button>
          </div>
        )}
        {splatView && (
          <div className="row small badge">
            Splats im Ausschnitt aus dem Fotomesh abgeleitet (ein Fleck pro Texturstück, entschattete Textur);
            Schatten aus LoD2-Dächern per Höhenkarte. Technik-Test, kein Mehr an Fotorealismus.
          </div>
        )}
        {delit && (
          <div className="row small badge">
            Textur verändert: Schatten des Bildflugs (Mitte Juni bis Anfang Juli, ca. 15:40) per Raycast aus
            der Geometrie erkannt und aufgehellt. Darstellung, keine Messung.
          </div>
        )}
        {aiSharp && (
          <div className="row small badge">
            KI-verändert: In der Nahstufe hat Real-ESRGAN die Fotos doppelt so fein gerechnet. Feine Muster
            können erfunden sein. Test, keine Messung.
          </div>
        )}
        <div className="row small">
          <button type="button" onClick={() => void window.__berlinLab?.runFlight()}>
            Referenzflug
          </button>
          <span className="status">
            {status}
            {frameInfo && ` · ${frameInfo}`}
          </span>
        </div>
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
