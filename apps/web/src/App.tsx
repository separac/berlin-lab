import { rampCss, SUN_HOURS_MAX } from "./viewer/sunHours";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fromWallClock, sunPosition, type SunPosition } from "@berlin-lab/solar-core";
import { SunCard } from "./analysis/SunCard";
import { Fault } from "./ErrorBoundary";
import { createHashWriter } from "./hashWriter";
import {
  dayTimeline,
  decodeTrees,
  groundUnderCrown,
  inLeafSeason,
  isSunny,
  type Trees,
  type TreesDoc,
} from "./analysis/sunTimeline";
import { readConfig, type TilesetSource } from "./config";
import type { Keyframe } from "./flight/referenceFlight";
import { runReferenceFlight, type FlightResult } from "./flight/runFlight";
import { meetsFrameGate, summarize } from "./perf/frameStats";
import { decodeHeightGrid, type HeightGrid, type HeightGridDoc } from "./viewer/splatShadow";
import { MUSEUMSINSEL, ViewerAdapter } from "./viewer/ViewerAdapter";
import { sunLook } from "./viewer/sunLook";
import {
  AXES,
  BEST,
  availableComparisons,
  availableOptions,
  availablePresets,
  decodeState,
  decodeVariant,
  describe,
  differingAxes,
  encodeState,
  normalize,
  optionLabel,
  sameVariant,
  variantName,
  type CameraView,
  type Features,
  type TextureOption,
  type Variant,
} from "./variants";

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
      /** Show one variant, e.g. "lod2.mesh.delit.auto" (axis order as in variants.ts). */
      setVariant: (encoded: string) => void;
    };
  }
}

const config = readConfig();
const T0 = performance.now();
/** Gap between two rendered frames above which the scene was resting (render on demand). */
const IDLE_GAP_MS = 250;

const FEATURES: Features = {
  lod2: config.lod2 !== null,
  splats: config.splats !== null,
  alt: config.alt !== null,
  ai: config.ai !== null,
  trees: config.trees !== null,
  block: config.block !== null,
  seedvr2: config.seedvr2 !== null,
  flux2: config.flux2 !== null,
  flux2berlin: config.flux2berlin !== null,
  splatsberlin: config.splatsberlin !== null,
  hybrid: config.hybrid !== null,
  hybridflux: config.hybridflux !== null,
  hybridselect: config.hybridselect !== null,
  hybridtrellis: config.hybridtrellis !== null,
};

/** Tileset behind each texture option; null is the first tileset itself. */
const TEXTURE_SOURCE: Record<TextureOption, TilesetSource | null> = {
  original: null,
  delit: config.alt,
  ai: config.ai,
  // Block patches lie over the delit tile (bl-detail bake --patch-only).
  block: config.alt,
  seedvr2: config.alt,
  flux2: config.alt,
  flux2berlin: config.alt,
  splatsberlin: config.alt,
  hybrid: config.alt,
  hybridflux: config.alt,
  hybridselect: config.alt,
  hybridtrellis: config.alt,
};

/** Patch over the mesh for each texture option (bl-detail), null for none. */
const PATCH_SOURCE: Record<TextureOption, TilesetSource | null> = {
  original: null,
  delit: null,
  ai: null,
  block: config.block,
  seedvr2: config.seedvr2,
  flux2: config.flux2,
  flux2berlin: config.flux2berlin,
  splatsberlin: config.splatsberlin,
  hybrid: config.hybrid,
  hybridflux: config.hybridflux,
  hybridselect: config.hybridselect,
  hybridtrellis: config.hybridtrellis,
};

const DEFAULT_VARIANT = normalize(config.shadows ? BEST : { ...BEST, shadow: "off" }, FEATURES);
const INITIAL = decodeState(window.location.hash, DEFAULT_VARIANT);

/** Date as YYYY-MM-DD in local time (the browser is assumed to be in or near Berlin). */
function isoDay(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function instant(day: string, minutes: number): Date {
  const [year, month, d] = day.split("-").map(Number);
  const m = Math.round(minutes);
  return fromWallClock({ year, month, day: d, hour: Math.floor(m / 60) % 24, minute: m % 60 });
}

/** "21. Juni" */
function dayLabel(day: string): string {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("de-DE", { day: "numeric", month: "long" });
}

/** Compass direction of an azimuth in German, e.g. 225 -> "SW". */
function compass(azimuth: number): string {
  const names = ["N", "NO", "O", "SO", "S", "SW", "W", "NW"];
  return names[Math.round((((azimuth % 360) + 360) % 360) / 45) % 8];
}

function clock(minutes: number): string {
  const m = Math.round(minutes);
  return `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

/** Height above the tapped surface the sun timeline is computed for, metres (seated person). */
const POINT_HEIGHT_M = 1;

async function fetchJson<T>(url: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return (await r.json()) as T;
}

/**
 * Fixed test scenes: the same date and time as the comparison pictures in the project,
 * so variants are judged under the same light. "Heute" keeps the time.
 */
const SCENES: { label: string; day: () => string; minutes?: number }[] = [
  { label: "Heute", day: () => isoDay(new Date()) },
  { label: "21. Juni 9:00", day: () => `${new Date().getFullYear()}-06-21`, minutes: 9 * 60 },
  { label: "21. Juni 18:30", day: () => `${new Date().getFullYear()}-06-21`, minutes: 18 * 60 + 30 },
  { label: "21. Dez. 12:00", day: () => `${new Date().getFullYear()}-12-21`, minutes: 12 * 60 },
];

/** Screens that start with the compact panel; keep in sync with styles.css. */
const COMPACT_QUERY = "(max-width: 600px), (max-height: 500px)";

/** Simulated minutes per real second while the day animation runs. */
const PLAY_SPEED = 90;

/**
 * Weight of the direct sun term for delit textures: they carry no light of the
 * survey flight, so the sun in the shader has to supply the contrast.
 */
const DELIT_DIRECT_SCALE = 1.8;

interface Compare {
  a: Variant;
  b: Variant | null;
  show: "a" | "b";
}

export function App() {
  const container = useRef<HTMLDivElement>(null);
  const adapterRef = useRef<ViewerAdapter | null>(null);
  const [day, setDay] = useState(() => INITIAL.time?.slice(0, 10) ?? isoDay(new Date()));
  const [minutes, setMinutes] = useState(() => {
    if (!INITIAL.time) return 12 * 60;
    const [h, m] = INITIAL.time.slice(11).split(":").map(Number);
    return h * 60 + m;
  });
  // Small screens (also phones held sideways) start with only the time row, so the city stays visible (B-066).
  const [more, setMore] = useState(
    () => typeof matchMedia !== "function" || !matchMedia(COMPACT_QUERY).matches,
  );
  const [failure, setFailure] = useState<{ kind: "context" | "render"; message: string } | null>(null);
  const [playing, setPlaying] = useState(false);
  const [compare, setCompare] = useState<Compare>(() => ({
    a: normalize(INITIAL.a, FEATURES),
    b: INITIAL.b ? normalize(INITIAL.b, FEATURES) : null,
    show: INITIAL.show,
  }));
  const [camera, setCamera] = useState<CameraView | null>(INITIAL.camera);
  const [textureShown, setTextureShown] = useState<TextureOption>("original");
  const [textureLoading, setTextureLoading] = useState(false);
  // Counts tileset loads, so the texture variant is applied again once the viewer has its tilesets.
  const [tilesReady, setTilesReady] = useState(0);
  const [lod2Ready, setLod2Ready] = useState(false);
  const [sunHoursReady, setSunHoursReady] = useState(false);
  const [sunHoursOn, setSunHoursOn] = useState(false);
  const [splatsReady, setSplatsReady] = useState(false);
  const [sun, setSun] = useState<SunPosition | null>(null);
  const [trees, setTrees] = useState<Trees | null>(null);
  const [grid, setGrid] = useState<HeightGrid | null>(null);
  const [point, setPoint] = useState<[number, number, number] | null>(null);
  const [status, setStatus] = useState("lädt …");
  const [frameInfo, setFrameInfo] = useState("");
  const [result, setResult] = useState<FlightResult | null>(null);

  const active = compare.show === "b" && compare.b ? compare.b : compare.a;
  const setActive = useCallback(
    (v: Variant) => setCompare((c) => (c.show === "b" && c.b ? { ...c, b: v } : { ...c, a: v })),
    [],
  );

  // The viewer lives outside React state; React only owns the controls (CLAUDE.md rule 1).
  useEffect(() => {
    if (!container.current) return;
    const adapter = new ViewerAdapter(container.current, {
      basemap: config.basemap,
      shadowMapSize: config.shadowMapSize,
      tileCacheMb: config.tileCacheMb,
      tileSse: config.tileSse,
      renderOnDemand: config.renderOnDemand,
      shadowCascades: config.shadowCascades,
      shadowDistance: config.shadowDistance,
    });
    adapterRef.current = adapter;
    adapter.setShadows(config.shadows);

    let firstUsable: number | null = null;
    // Live frame time (median of the last two seconds) to compare variants on a device.
    let lastFrame = performance.now();
    let frameTimes: number[] = [];
    let lastReport = lastFrame;
    const off = adapter.onPostRender(() => {
      const now = performance.now();
      // With render on demand the scene rests between changes; a gap is idle time, not a slow frame.
      if (now - lastFrame < IDLE_GAP_MS) frameTimes.push(now - lastFrame);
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

    const idleTimer = setInterval(() => {
      if (performance.now() - lastFrame > 2000) setFrameInfo("Bildzeit: ruht, kein Neuzeichnen");
    }, 2000);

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
      setVariant: (encoded) =>
        setCompare({ a: normalize(decodeVariant(encoded, DEFAULT_VARIANT), FEATURES), b: null, show: "a" }),
    };

    if (config.lod2) {
      adapter
        .addLod2(config.lod2, config.lod2Bias)
        .then(() => setLod2Ready(true))
        .catch((e: unknown) => setStatus(`LoD2 nicht geladen: ${String(e)}`));
    }

    if (config.trees) {
      const base = new URL(config.trees, window.location.href);
      fetchJson<TreesDoc>(config.trees)
        .then((doc) => {
          const t = decodeTrees(doc);
          adapter.setAnalysisFrame(t.transform);
          setTrees(t);
          const abs = (rel?: string) => (rel ? new URL(rel, base).href : undefined);
          return adapter.addTrees({
            deciduous: abs(t.tilesets.deciduous),
            evergreen: abs(t.tilesets.evergreen),
          });
        })
        .catch((e: unknown) => setStatus(`Bäume nicht geladen: ${String(e)}`));
    }
    if (config.sunHours) {
      adapter
        .addSunHours(config.sunHours)
        .then(() => setSunHoursReady(true))
        .catch((e: unknown) => setStatus(`Sonnenstunden nicht geladen: ${String(e)}`));
    }
    if (config.treeTiles) {
      adapter
        .addTreeModels(config.treeTiles)
        .catch((e: unknown) => setStatus(`Baummodelle nicht geladen: ${String(e)}`));
    }
    if (config.analysis) {
      fetchJson<HeightGridDoc>(config.analysis)
        .then((doc) => setGrid(decodeHeightGrid(doc)))
        .catch((e: unknown) => setStatus(`Höhenkarte nicht geladen: ${String(e)}`));
    }
    const offPick = adapter.onPick((local) => setPoint(local));
    // On a phone the GPU memory can run out; the canvas then stays black without this note.
    const offLost = adapter.onGraphicsFailure((kind, message) =>
      setFailure((f) => (f?.kind === "context" ? f : { kind, message })),
    );
    // Errors outside React (tile loading, workers) go to the status line instead of vanishing.
    const onError = (e: ErrorEvent) => setStatus(`Fehler: ${e.message}`);
    const onRejection = (e: PromiseRejectionEvent) => setStatus(`Fehler: ${String(e.reason)}`);
    window.addEventListener("error", onError);
    window.addEventListener("unhandledrejection", onRejection);

    if (config.splats) {
      adapter
        .addSplats(config.splats, config.heights, config.splatBias)
        .then(() => setSplatsReady(true))
        .catch((e: unknown) => setStatus(`Splats nicht geladen: ${String(e)}`));
    }

    Promise.all(config.tilesets.map((t) => adapter.addTileset(t, T0)))
      .catch((e: unknown) => setStatus(`Tileset-Fehler: ${String(e)}`))
      .finally(() => {
        // A camera from the URL wins over the default view, so a shared link shows the same picture.
        if (INITIAL.camera && !config.autorun) adapter.setView({ t: 0, ...INITIAL.camera });
        else if (config.focus && !config.autorun) adapter.focusFirstTileset();
        if (adapterRef.current === adapter) setTilesReady((n) => n + 1);
        if (window.__berlinLab) window.__berlinLab.ready = true;
        if (config.autorun) void runFlight();
      });

    return () => {
      off();
      clearInterval(idleTimer);
      offPick();
      offLost();
      window.removeEventListener("error", onError);
      window.removeEventListener("unhandledrejection", onRejection);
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

  // Broadleaf crowns follow the season of the chosen day unless the variant fixes them.
  const leaves =
    active.leaves === "auto" ? (trees ? inLeafSeason(day, trees.leafSeason) : true) : active.leaves === "on";
  useEffect(() => adapterRef.current?.setLeaves(leaves), [leaves]);
  // A tap on a tree means "under this tree".
  const spot = useMemo(
    () => (point && trees ? groundUnderCrown(trees.crowns, point) : point),
    [point, trees],
  );
  useEffect(() => adapterRef.current?.setMarker(spot), [spot]);

  // Sun timeline of the tapped point: a few hundred rays, milliseconds, so it runs on tap.
  const timeline = useMemo(() => {
    if (!spot || (!grid && !trees)) return null;
    const p: [number, number, number] = [spot[0], spot[1], spot[2] + POINT_HEIGHT_M];
    // Apparent elevation: refraction lifts the low sun, and sunrise and sunset match the usual tables.
    return dayTimeline({ grid, crowns: trees?.crowns ?? [], leaves }, p, (m) => {
      const s = sunPosition(instant(day, m), MUSEUMSINSEL);
      return { azimuth: s.azimuth, elevation: s.apparentElevation };
    });
  }, [spot, grid, trees, leaves, day]);
  const nowSunny = timeline
    ? isSunny(
        timeline.samples[Math.min(timeline.samples.length - 1, Math.floor(minutes / timeline.stepMin))]
          .exposure,
      )
    : true;
  useEffect(() => adapterRef.current?.setMarkerSunny(nowSunny), [nowSunny]);

  // The active variant drives the renderer; one effect per axis.
  useEffect(() => {
    const adapter = adapterRef.current;
    if (!adapter) return;
    adapter.setShadows(active.shadow !== "off");
    adapter.setShadowSource(active.shadow === "mesh" ? "mesh" : "lod2");
  }, [active.shadow]);
  useEffect(() => {
    adapterRef.current?.setAnalysisView(active.geometry === "lod2");
    adapterRef.current?.setSplatView(active.geometry === "splats");
  }, [active.geometry, splatsReady, lod2Ready]);

  // Texture sets are loaded on first use and then kept, so flipping A/B is instant afterwards.
  const textureRequest = useRef(0);
  useEffect(() => {
    const adapter = adapterRef.current;
    if (!adapter || !tilesReady) return;
    const wanted = active.texture;
    const source = TEXTURE_SOURCE[wanted];
    const id = ++textureRequest.current;
    setTextureLoading(true);
    Promise.all([adapter.showAlternative(source), adapter.showPatch(PATCH_SOURCE[wanted])])
      .then(() => {
        if (id !== textureRequest.current) return;
        adapter.setDirectScale(source ? DELIT_DIRECT_SCALE : 1);
        setTextureShown(wanted);
      })
      .catch((e: unknown) => {
        if (id === textureRequest.current) setStatus(`Textur nicht geladen: ${String(e)}`);
      })
      .finally(() => {
        if (id === textureRequest.current) setTextureLoading(false);
      });
  }, [active.texture, tilesReady]);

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

  // The URL hash carries variants, time and a stored camera, so a link reproduces the view.
  // Written with a delay: Safari throws after 100 URL changes in 10 s, and a slider drag makes hundreds (B-067).
  const shown = Math.round(minutes);
  const hashWriter = useMemo(() => createHashWriter(), []);
  useEffect(() => () => hashWriter.flush(), [hashWriter]);
  useEffect(() => {
    if (playing) return;
    hashWriter.set(encodeState({ ...compare, time: `${day}T${clock(shown)}`, camera }));
  }, [compare, day, shown, camera, playing, hashWriter]);

  // Key V flips between A and B (keys while typing in a field are left alone).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === "INPUT" || t.tagName === "SELECT" || t.tagName === "TEXTAREA")) return;
      if (e.key === "v" || e.key === "V") {
        setCompare((c) => (c.b ? { ...c, show: c.show === "a" ? "b" : "a" } : c));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const presets = availablePresets(FEATURES);
  const comparisons = availableComparisons(FEATURES);
  const compareId = compare.b
    ? (comparisons.find((c) => sameVariant(c.a, compare.a) && sameVariant(c.b, compare.b!))?.id ?? "custom")
    : "";
  const diff = compare.b ? differingAxes(compare.a, compare.b) : [];
  const axesShown = AXES.map((axis) => ({ axis, options: availableOptions(axis, FEATURES) })).filter(
    (x) => x.options.length > 1,
  );
  const notReady = (value: string) =>
    (value === "lod2" && !lod2Ready) || (value === "splats" && !splatsReady);

  const copyLink = () => {
    const url = window.location.href;
    navigator.clipboard
      ?.writeText(url)
      .then(() => setStatus("Link kopiert"))
      .catch(() => setStatus("Link steht in der Adresszeile"));
    if (!navigator.clipboard) setStatus("Link steht in der Adresszeile");
  };

  useEffect(() => {
    adapterRef.current?.setSunHoursVisible(sunHoursOn && sunHoursReady);
  }, [sunHoursOn, sunHoursReady]);

  return (
    <>
      <div ref={container} className="viewer" />
      <button
        type="button"
        className="home"
        aria-label="Zurück zur Übersicht"
        title="Zurück zur Übersicht"
        onClick={() => adapterRef.current?.focusFirstTileset(true)}
      >
        ⌂
      </button>
      {failure && (
        <Fault
          title="Die 3D-Ansicht ist stehen geblieben."
          message={
            failure.kind === "context"
              ? "Das Gerät hat den Grafikspeicher freigegeben, meist weil er voll war. Neu laden hilft."
              : `Fehler beim Zeichnen: ${failure.message}`
          }
        />
      )}
      <div className={`panel${more ? "" : " compact"}`}>
        {timeline && (
          <SunCard
            timeline={timeline}
            dayLabel={dayLabel(day)}
            minutes={minutes}
            leaves={leaves}
            onSeek={(m) => {
              setPlaying(false);
              setMinutes(Math.max(0, Math.min(24 * 60 - 1, m)));
            }}
            onClose={() => setPoint(null)}
          />
        )}
        <div className="row keep">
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
              <strong>{clock(shown)}</strong> Uhr
              {sun && (
                <span className="sun">
                  {" "}
                  · {sunLook(sun.elevation).phase} · Sonne {sun.elevation.toFixed(0)}°
                  <span className="az">
                    {" "}
                    hoch, Azimut {sun.azimuth.toFixed(0)}° ({compass(sun.azimuth)})
                  </span>
                </span>
              )}
            </span>
            <input
              type="range"
              min={0}
              max={24 * 60 - 1}
              step={1}
              value={shown}
              aria-label="Uhrzeit"
              aria-valuetext={`${clock(shown)} Uhr`}
              onChange={(e) => {
                setPlaying(false);
                setMinutes(Number(e.target.value));
              }}
            />
          </label>
          <button
            type="button"
            className="more"
            aria-expanded={more}
            aria-label={more ? "Einstellungen ausblenden" : "Einstellungen zeigen"}
            onClick={() => setMore((m) => !m)}
          >
            {more ? "▾" : "▴"}
          </button>
        </div>
        <div className="row">
          <input type="date" value={day} onChange={(e) => e.target.value && setDay(e.target.value)} />
          {SCENES.map((s) => {
            const on = day === s.day() && (s.minutes === undefined || s.minutes === shown);
            return (
              <button
                key={s.label}
                type="button"
                className={`chip${on ? " on" : ""}`}
                aria-pressed={on}
                onClick={() => {
                  setDay(s.day());
                  if (s.minutes !== undefined) {
                    setPlaying(false);
                    setMinutes(s.minutes);
                  }
                }}
              >
                {s.label}
              </button>
            );
          })}
        </div>
        {sunHoursReady && (
          <div className="row">
            <button
              type="button"
              className={`chip${sunHoursOn ? " on" : ""}`}
              aria-pressed={sunHoursOn}
              onClick={() => setSunHoursOn((v) => !v)}
            >
              Sonnenstunden
            </button>
            {sunHoursOn && (
              <span
                className="legend"
                title="Direkte Sonne pro Tag auf Dächern und Boden, aus LoD2 und Bäumen berechnet"
              >
                0 h <span className="ramp" style={{ background: rampCss() }} /> {SUN_HOURS_MAX} h
              </span>
            )}
          </div>
        )}
        {presets.length > 1 && (
          <div className="row">
            <span className="label">{compare.b ? `Variante ${compare.show.toUpperCase()}` : "Variante"}</span>
            {presets.map((p) => {
              const on = sameVariant(p.variant, active);
              return (
                <button
                  key={p.id}
                  type="button"
                  className={`chip${on ? " on" : ""}`}
                  aria-pressed={on}
                  title={p.title}
                  onClick={() => setActive(p.variant)}
                >
                  {p.label}
                </button>
              );
            })}
          </div>
        )}
        {comparisons.length > 0 && (
          <div className="row">
            <label className="label" htmlFor="compare">
              Vergleich
            </label>
            <select
              id="compare"
              value={compareId}
              onChange={(e) => {
                const id = e.target.value;
                if (id === "")
                  setCompare((c) => ({ a: c.show === "b" && c.b ? c.b : c.a, b: null, show: "a" }));
                const c = comparisons.find((x) => x.id === id);
                if (c) setCompare({ a: c.a, b: c.b, show: "a" });
              }}
            >
              <option value="">Keiner</option>
              {comparisons.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
              {compareId === "custom" && <option value="custom">Eigener Vergleich</option>}
            </select>
            {compare.b && (
              <div
                className="ab"
                role="group"
                aria-label="Variante A oder B zeigen"
                title="Taste V wechselt zwischen A und B"
              >
                {(["a", "b"] as const).map((slot) => {
                  const v = slot === "a" ? compare.a : compare.b!;
                  return (
                    <button
                      key={slot}
                      type="button"
                      className={`chip${compare.show === slot ? " on" : ""}`}
                      aria-pressed={compare.show === slot}
                      title={describe(v, FEATURES)}
                      onClick={() => setCompare((c) => ({ ...c, show: slot }))}
                    >
                      <strong>{slot.toUpperCase()}</strong>{" "}
                      {diff.length > 0 && diff.length <= 2
                        ? diff.map((k) => optionLabel(k, v[k])).join(", ")
                        : variantName(v, FEATURES)}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        )}
        {compare.b && (diff.length === 0 || diff.length > 2) && (
          <div className="row small hint">
            {diff.length === 0
              ? "A und B sind gleich: unter „Einzeln einstellen“ eine Einstellung ändern."
              : `Unterschied: ${describe(compare.a, FEATURES, diff)} ↔ ${describe(compare.b, FEATURES, diff)}`}
          </div>
        )}
        {!timeline && (grid || trees) && (
          <div className="row small hint">
            Tipp: Auf einen Ort tippen zeigt, wann dort an diesem Tag Sonne ist.
          </div>
        )}
        {active.geometry === "splats" && (
          <div className="row small badge">
            Splats im Ausschnitt aus dem Fotomesh abgeleitet (ein Fleck pro Texturstück, entschattete Textur);
            Schatten aus LoD2-Dächern per Höhenkarte. Technik-Test, kein Mehr an Fotorealismus.
          </div>
        )}
        {active.geometry !== "lod2" && textureShown !== "original" && (
          <div className="row small badge">
            Textur verändert: Schatten des Bildflugs (Mitte Juni bis Anfang Juli, ca. 15:40) per Raycast aus
            der Geometrie erkannt und aufgehellt. Darstellung, keine Messung.
          </div>
        )}
        {active.geometry !== "lod2" && textureShown === "ai" && (
          <div className="row small badge">
            KI-verändert: In der Nahstufe hat Real-ESRGAN die Fotos doppelt so fein gerechnet. Feine Muster
            können erfunden sein. Test, keine Messung.
          </div>
        )}
        {active.geometry !== "lod2" &&
          ["block", "seedvr2", "flux2", "flux2berlin"].includes(textureShown) && (
            <div className="row small badge">
              {textureShown === "block"
                ? "Block Alte Nationalgalerie/Kolonnadenhof: Textur ohne KI neu in 5 cm gebacken, als fairer Vergleich zu den KI-Varianten."
                : `KI-verändert: Im Block Alte Nationalgalerie/Kolonnadenhof hat ${
                    textureShown === "seedvr2"
                      ? "SeedVR2"
                      : textureShown === "flux2berlin"
                        ? "FLUX.2 Klein mit Berlin-LoRA (gelernt aus 18 Paaren Render/Foto dieses Ortes)"
                        : "FLUX.2 Klein"
                  } 105 gerenderte Ansichten geschärft, das Ergebnis ist in die Textur zurückgebacken. Details sind plausibel, nicht gemessen. Test.`}
            </div>
          )}
        {active.geometry !== "lod2" && textureShown === "splatsberlin" && (
          <div className="row small badge">
            KI-verändert: Im Block Alte Nationalgalerie/Kolonnadenhof ersetzen Gaussian Splats das Mesh. Sie
            sind direkt auf 105 Ansichten trainiert, die FLUX.2 Klein mit Berlin-LoRA geschärft hat. Details
            sind plausibel, nicht gemessen; abseits der Trainingsblickwinkel können Schlieren auftreten. Test.
          </div>
        )}
        {active.geometry !== "lod2" && textureShown === "hybridselect" && (
          <div className="row small badge">
            KI-verändert: Hybrid-Geometrie (LoD2, Laserscan 2025, Fotomesh bei Säulen und Vorbauten), jede
            Fläche trägt genau eines der 105 Bilder, die FLUX.2 Klein mit Berlin-LoRA geschärft hat, statt
            eines Mittelwerts. Details plausibel, nicht gemessen; an Nähten zwischen zwei Bildern sind Sprünge
            möglich. Test.
          </div>
        )}
        {active.geometry !== "lod2" && textureShown === "hybridtrellis" && (
          <div className="row small badge">
            KI-verändert: Die Alte Nationalgalerie ist ein KI-3D-Modell (TRELLIS.2 aus drei FLUX.2-Ansichten),
            auf LoD2 und Fotomesh eingepasst; die Freitreppe stammt aus dem Bestand. Jede Fläche trägt eines
            der 105 KI-Bilder. Form und Details plausibel, nicht gemessen. Test.
          </div>
        )}
        {active.geometry !== "lod2" && ["hybrid", "hybridflux"].includes(textureShown) && (
          <div className="row small badge">
            {textureShown === "hybrid"
              ? "Hybrid-Test: Wände und Dächer aus LoD2, Dachaufbauten und Gelände aus dem Laserscan 2025, Fotomesh nur bei Säulen und Vorbauten. Bäume als Modelle: Stamm, Kronenansatz und Astverteilung aus dem unbelaubten Laserscan, Kronenumriss aus dem Luftbild, Zweige und Blätter generiert. Textur ohne KI."
              : "Hybrid-Test mit KI-Textur: FLUX.2 Klein hat 105 Ansichten geschärft, zurückgebacken auf LoD2-Wände und -Dächer. Bäume und Dachaufbauten aus dem Laserscan 2025, Zweige und Blätter generiert. Texturdetails plausibel, nicht gemessen."}
          </div>
        )}
        <details className="expert">
          <summary>
            Einzeln einstellen
            {compare.b ? ` (Variante ${compare.show.toUpperCase()})` : ""}
          </summary>
          {axesShown.map(({ axis, options }) => (
            <div className="row" key={axis.key}>
              <span className="label axis">{axis.label}</span>
              {options.map((o) => {
                const on = active[axis.key] === o.value;
                const loading = axis.key === "texture" && on && textureLoading;
                return (
                  <button
                    key={o.value}
                    type="button"
                    className={`chip${on ? " on" : ""}`}
                    aria-pressed={on}
                    title={o.title}
                    disabled={axis.key === "geometry" && notReady(o.value)}
                    onClick={() => setActive({ ...active, [axis.key]: o.value })}
                  >
                    {o.label}
                    {loading ? " …" : ""}
                  </button>
                );
              })}
            </div>
          ))}
          <div className="row small">
            {!compare.b ? (
              <button
                type="button"
                title="Die aktuelle Variante als A und B übernehmen, dann B einzeln ändern"
                onClick={() => setCompare((c) => ({ a: c.a, b: c.a, show: "b" }))}
              >
                Eigenen Vergleich starten
              </button>
            ) : (
              <button
                type="button"
                onClick={() =>
                  setCompare((c) => ({ a: c.show === "b" && c.b ? c.b : c.a, b: null, show: "a" }))
                }
              >
                Vergleich beenden
              </button>
            )}
            <button
              type="button"
              title="Kamera in den Link übernehmen, damit dieselbe Ansicht wieder geöffnet werden kann"
              onClick={() => {
                const a = adapterRef.current;
                if (a) setCamera(a.getView());
                setStatus("Ansicht im Link gespeichert");
              }}
            >
              Ansicht merken
            </button>
            {camera && (
              <button type="button" onClick={() => adapterRef.current?.setView({ t: 0, ...camera })}>
                Zur gemerkten Ansicht
              </button>
            )}
            <button type="button" onClick={copyLink}>
              Link kopieren
            </button>
            <button type="button" onClick={() => void window.__berlinLab?.runFlight()}>
              Referenzflug
            </button>
          </div>
        </details>
        <div className="row small">
          <span className="status">
            {textureLoading ? "Textur lädt … · " : ""}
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
