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
import { TOUR_DURATION_S, tourCaption, tourMinutes, tourView, type Place } from "./flight/goldenHour";
import type { Keyframe } from "./flight/referenceFlight";
import { runReferenceFlight, type FlightResult } from "./flight/runFlight";
import { meetsFrameGate, summarize } from "./perf/frameStats";
import { decodeHeightGrid, type HeightGrid, type HeightGridDoc } from "./viewer/splatShadow";
import { MUSEUMSINSEL, ViewerAdapter, type CameraMode } from "./viewer/ViewerAdapter";
import { Compass } from "./ui/Compass";
import { dayCurve } from "./ui/daylight";
import { HudBus } from "./ui/hudBus";
import {
  IconClose,
  IconHome,
  IconInfo,
  IconKeyboard,
  IconLayers,
  IconLink,
  IconMap,
  IconMinus,
  IconOrbit,
  IconPlus,
  IconRound,
  IconStreet,
  IconTop,
  IconSunset,
} from "./ui/icons";
import { Joystick } from "./ui/Joystick";
import { Minimap } from "./ui/Minimap";
import { frameFor } from "./ui/minimapGeometry";
import { variantNotes } from "./ui/notes";
import { clock, TimeDock, type QuickDay } from "./ui/TimeDock";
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
      renderMetrics: () => ReturnType<ViewerAdapter["renderMetrics"]>;
      firstUsableSceneMs: number | null;
      runFlight: () => Promise<FlightResult>;
      setWallClock: (iso: string) => void;
      sunCheck: () => ReturnType<ViewerAdapter["sunCheck"]>;
      sceneReady: () => boolean;
      setView: (k: Keyframe) => void;
      tileMemory: () => ReturnType<ViewerAdapter["tileMemory"]>;
      /** Show one variant, e.g. "lod2.mesh.delit.auto" (axis order as in variants.ts). */
      setVariant: (encoded: string) => void;
      /** Camera position, heading and view outline, as compass and minimap see it. */
      camera: () => ReturnType<ViewerAdapter["cameraHud"]>;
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
  procedural: config.procedural !== null,
  preserved: config.preserved !== null,
  facades: config.facades !== null,
  clean: config.clean !== null,
  photo: config.photo !== null,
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
  procedural: null,
  preserved: null,
  // Whole tiles rebuilt by bl-facades, not a patch.
  facades: config.facades,
  clean: config.alt,
  photo: config.alt,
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
  procedural: config.procedural,
  preserved: config.preserved,
  facades: null,
  clean: config.clean,
  photo: config.photo,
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

/** Height above the tapped surface the sun timeline is computed for, metres (seated person). */
const POINT_HEIGHT_M = 1;

async function fetchJson<T>(url: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return (await r.json()) as T;
}

const YEAR = new Date().getFullYear();

/** Solstices and equinoxes: the four days that span the year's light. */
const SEASONS: QuickDay[] = [
  { label: "Heute", day: isoDay(new Date()) },
  { label: "21. März", day: `${YEAR}-03-20` },
  { label: "21. Juni", day: `${YEAR}-06-21` },
  { label: "23. Sep.", day: `${YEAR}-09-23` },
  { label: "21. Dez.", day: `${YEAR}-12-21` },
];

/**
 * Fixed test scenes: the same date and time as the comparison pictures in the project,
 * so variants are judged under the same light.
 */
const SCENES: QuickDay[] = [
  { label: "21. Juni 9:00", day: `${YEAR}-06-21`, minutes: 9 * 60 },
  { label: "21. Juni 18:30", day: `${YEAR}-06-21`, minutes: 18 * 60 + 30 },
  { label: "21. Dez. 12:00", day: `${YEAR}-12-21`, minutes: 12 * 60 },
];

/** Phones (also held sideways); keep in sync with styles.css. */
const PHONE_QUERY = "(max-width: 600px), (max-height: 500px)";
const isPhone = () => typeof matchMedia === "function" && matchMedia(PHONE_QUERY).matches;
const isTouch = () => typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches;

/** Simulated minutes per real second while the day animation runs; the button cycles through them. */
const PLAY_SPEEDS = [90, 240, 30];

/** Walking speed in the street mode, m/s (Shift: running). */
const WALK_M_S = 6;
const RUN_M_S = 18;

/** Hint for the controls is shown until closed once (stored in the browser). */
const HINT_KEY = "bl-hint-1";

const MODES: {
  mode: CameraMode;
  label: string;
  key: string;
  icon: () => React.JSX.Element;
  title: string;
}[] = [
  {
    mode: "orbit",
    label: "Orbit",
    key: "1",
    icon: IconOrbit,
    title: "Schräg von oben, frei um 360° drehen (1)",
  },
  { mode: "top", label: "Vogel", key: "2", icon: IconTop, title: "Senkrecht von oben, wie eine Karte (2)" },
  {
    mode: "street",
    label: "Straße",
    key: "3",
    icon: IconStreet,
    title: "Auf Augenhöhe durch die Straßen gehen (3)",
  },
];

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
  const hud = useMemo(() => new HudBus(), []);
  const [day, setDay] = useState(() => INITIAL.time?.slice(0, 10) ?? isoDay(new Date()));
  const [minutes, setMinutes] = useState(() => {
    if (!INITIAL.time) return 12 * 60;
    const [h, m] = INITIAL.time.slice(11).split(":").map(Number);
    return h * 60 + m;
  });
  const [failure, setFailure] = useState<{ kind: "context" | "render"; message: string } | null>(null);
  const [playing, setPlaying] = useState(false);
  const [speedIdx, setSpeedIdx] = useState(0);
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
  const [loaded, setLoaded] = useState(false);
  const [frameInfo, setFrameInfo] = useState("");
  const [result, setResult] = useState<FlightResult | null>(null);
  // HUD
  const [mode, setMode] = useState<CameraMode>("orbit");
  const [orbiting, setOrbiting] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [mapOpen, setMapOpen] = useState(() => !isPhone());
  const [help, setHelp] = useState(false);
  const [notesOpen, setNotesOpen] = useState(false);
  const [hint, setHint] = useState(() => {
    try {
      return localStorage.getItem(HINT_KEY) !== "closed";
    } catch {
      return true;
    }
  });
  const [toast, setToast] = useState<string | null>(null);
  const [extent, setExtent] = useState<{ lon: number; lat: number; radius: number } | null>(null);
  const [markerLL, setMarkerLL] = useState<[number, number] | null>(null);
  const stick = useRef({ x: 0, y: 0 });
  const keys = useRef(new Set<string>());

  const say = useCallback((text: string) => {
    setToast(text);
    setStatus(text);
  }, []);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 2200);
    return () => clearTimeout(t);
  }, [toast]);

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
      ultra: config.ultra,
      resolutionScale: config.resolutionScale,
      adaptive: config.adaptive,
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
      // Compass and minimap follow the camera without going through React.
      hud.emit(adapter.cameraHud());
      if (firstUsable === null && adapter.sceneReady()) {
        firstUsable = performance.now() - T0;
        if (window.__berlinLab) window.__berlinLab.firstUsableSceneMs = firstUsable;
        setStatus(`erste Szene nach ${Math.round(firstUsable)} ms`);
        setLoaded(true);
      }
    });

    const idleTimer = setInterval(() => {
      if (performance.now() - lastFrame > 2000) setFrameInfo("Bildzeit: ruht, kein Neuzeichnen");
    }, 2000);

    const runFlight = async () => {
      setStatus("Referenzflug läuft …");
      // Flights are compared with each other, so every frame has the same quality.
      adapter.setAdaptive(false);
      const r = await runReferenceFlight(adapter, { label: config.label, firstUsableSceneMs: firstUsable });
      adapter.setAdaptive(config.adaptive);
      setResult(r);
      setStatus(meetsFrameGate(r.frames) ? "Flug fertig: Gate M1 erfüllt" : "Flug fertig: Gate M1 verfehlt");
      return r;
    };

    window.__berlinLab = {
      ready: false,
      renderMetrics: () => adapter.renderMetrics(),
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
      camera: () => adapter.cameraHud(),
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
        .addSunHours(config.sunHours, isTouch() ? 3 : 5)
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
    // Grabbing the view ends the round flight; the hint has done its job after a while.
    const offGrab = adapter.onUserInteraction(() => setOrbiting(false));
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

    const first = normalize(INITIAL.show === "b" && INITIAL.b ? INITIAL.b : INITIAL.a, FEATURES);
    const start = TEXTURE_SOURCE[first.texture];
    if (start && start.url !== config.tilesets[0]?.url) adapter.startWithAlternative();
    Promise.all(config.tilesets.map((t) => adapter.addTileset(t, T0)))
      .catch((e: unknown) => setStatus(`Tileset-Fehler: ${String(e)}`))
      .finally(() => {
        if (adapterRef.current !== adapter) return;
        // A camera from the URL wins over the default view, so a shared link shows the same picture.
        if (INITIAL.camera && !config.autorun) adapter.setView({ t: 0, ...INITIAL.camera });
        else if (config.focus && !config.autorun) adapter.focusFirstTileset();
        if (adapterRef.current === adapter) {
          setTilesReady((n) => n + 1);
          setExtent(adapter.dataExtent());
        }
        if (window.__berlinLab) window.__berlinLab.ready = true;
        if (config.autorun) void runFlight();
      });

    return () => {
      off();
      clearInterval(idleTimer);
      offPick();
      offLost();
      offGrab();
      window.removeEventListener("error", onError);
      window.removeEventListener("unhandledrejection", onRejection);
      adapter.destroy();
      adapterRef.current = null;
      delete window.__berlinLab;
    };
  }, [hud]);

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

  // The light of the whole day for the slider track; 145 sun positions, once per date.
  const curve = useMemo(
    () =>
      dayCurve((m) => sunPosition(instant(day, Math.min(m, 24 * 60 - 1)), MUSEUMSINSEL).apparentElevation),
    [day],
  );

  // Broadleaf crowns follow the season of the chosen day unless the variant fixes them.
  const leaves =
    active.leaves === "auto" ? (trees ? inLeafSeason(day, trees.leafSeason) : true) : active.leaves === "on";
  useEffect(() => adapterRef.current?.setLeaves(leaves), [leaves]);
  // A tap on a tree means "under this tree".
  const spot = useMemo(
    () => (point && trees ? groundUnderCrown(trees.crowns, point) : point),
    [point, trees],
  );
  useEffect(() => {
    adapterRef.current?.setMarker(spot);
    setMarkerLL(adapterRef.current?.markerLonLat() ?? null);
  }, [spot]);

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
  const speed = PLAY_SPEEDS[speedIdx];
  useEffect(() => {
    if (!playing) return;
    let last = performance.now();
    let id = requestAnimationFrame(function tick(now) {
      const dt = (now - last) / 1000;
      last = now;
      setMinutes((m) => (m + dt * speed) % (24 * 60));
      id = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(id);
  }, [playing, speed]);

  // The URL hash carries variants, time and a stored camera, so a link reproduces the view.
  // Written with a delay: Safari throws after 100 URL changes in 10 s, and a slider drag makes hundreds (B-067).
  const shown = Math.round(minutes);
  const hashWriter = useMemo(() => createHashWriter(), []);
  useEffect(() => () => hashWriter.flush(), [hashWriter]);
  useEffect(() => {
    if (playing) return;
    hashWriter.set(encodeState({ ...compare, time: `${day}T${clock(shown)}`, camera }));
  }, [compare, day, shown, camera, playing, hashWriter]);

  const switchMode = useCallback((m: CameraMode) => {
    setOrbiting(false);
    setMode(m);
    adapterRef.current?.setCameraMode(m);
  }, []);
  const toggleOrbit = useCallback(() => {
    const a = adapterRef.current;
    if (!a) return;
    setOrbiting((on) => {
      if (on) a.setAutoOrbit(false);
      else {
        if (a.getCameraMode() === "street") {
          a.setCameraMode("orbit");
          setMode("orbit");
        }
        // Wait for a mode flight to end before the round flight takes the camera.
        setTimeout(() => a.setAutoOrbit(true, () => setOrbiting(false)), 50);
      }
      return !on;
    });
  }, []);
  // Guided golden-hour flight (B-027): camera and clock together, any touch ends it.
  const [touring, setTouring] = useState(false);
  const tour = useRef<{ place: Place; azimuth: number; sunset: number } | null>(null);
  const startTour = useCallback(() => {
    const a = adapterRef.current;
    if (!a || curve.sunset === null) return;
    const place = a.viewCentre();
    if (!place) return say("Erst auf die Stadt schauen, dann startet der Flug");
    tour.current = {
      place,
      azimuth: sunPosition(instant(day, Math.round(curve.sunset)), MUSEUMSINSEL).azimuth,
      sunset: curve.sunset,
    };
    setPlaying(false);
    setOrbiting(false);
    setDrawer(false);
    setNotesOpen(false);
    setMode("orbit");
    a.setCameraMode("orbit");
    setTouring(true);
  }, [curve.sunset, day, say]);
  useEffect(() => {
    const a = adapterRef.current;
    const plan = tour.current;
    if (!touring || !a || !plan) return;
    const off = a.onUserInteraction(() => setTouring(false));
    let start: number | null = null;
    let id = requestAnimationFrame(function tick(now) {
      start ??= now;
      const t = (now - start) / 1000;
      a.setView(tourView(t, plan.place, plan.azimuth));
      setMinutes(tourMinutes(t, plan.sunset));
      if (t < TOUR_DURATION_S) id = requestAnimationFrame(tick);
      else setTouring(false);
    });
    return () => {
      cancelAnimationFrame(id);
      off();
    };
  }, [touring]);

  const goHome = useCallback(() => {
    setOrbiting(false);
    setMode("orbit");
    adapterRef.current?.focusFirstTileset(true);
  }, []);
  const closeHint = useCallback(() => {
    setHint(false);
    try {
      localStorage.setItem(HINT_KEY, "closed");
    } catch {
      // private mode: the hint just comes back next time
    }
  }, []);

  // Keyboard: game-style keys. Typing in a field is left alone.
  useEffect(() => {
    const typing = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      return !!t && (t.tagName === "INPUT" || t.tagName === "SELECT" || t.tagName === "TEXTAREA");
    };
    const move = new Set(["w", "a", "s", "d", "arrowup", "arrowdown", "arrowleft", "arrowright", "shift"]);
    const onDown = (e: KeyboardEvent) => {
      if (typing(e) || e.metaKey || e.ctrlKey || e.altKey) return;
      const k = e.key.toLowerCase();
      if (move.has(k)) {
        keys.current.add(k);
        if (k.startsWith("arrow")) e.preventDefault();
        return;
      }
      if (e.repeat) return;
      if (k === "v") setCompare((c) => (c.b ? { ...c, show: c.show === "a" ? "b" : "a" } : c));
      else if (k === "q") adapterRef.current?.rotateBy(-30);
      else if (k === "e") adapterRef.current?.rotateBy(30);
      else if (k === "n") adapterRef.current?.resetNorth();
      else if (k === "r") toggleOrbit();
      else if (k === "g") startTour();
      else if (k === "h") goHome();
      else if (k === "m") setMapOpen((o) => !o);
      else if (k === "l") setDrawer((o) => !o);
      else if (k === "1") switchMode("orbit");
      else if (k === "2") switchMode("top");
      else if (k === "3") switchMode("street");
      else if (k === "+" || k === "=") adapterRef.current?.zoomBy(0.6);
      else if (k === "-") adapterRef.current?.zoomBy(1.6);
      else if (k === " ") {
        e.preventDefault();
        setPlaying((p) => !p);
      } else if (k === "?") setHelp((h) => !h);
      else if (k === "escape") {
        setTouring(false);
        setHelp(false);
        setDrawer(false);
        setNotesOpen(false);
      }
    };
    const onUp = (e: KeyboardEvent) => keys.current.delete(e.key.toLowerCase());
    const onBlur = () => keys.current.clear();
    window.addEventListener("keydown", onDown);
    window.addEventListener("keyup", onUp);
    window.addEventListener("blur", onBlur);
    return () => {
      window.removeEventListener("keydown", onDown);
      window.removeEventListener("keyup", onUp);
      window.removeEventListener("blur", onBlur);
    };
  }, [goHome, startTour, switchMode, toggleOrbit]);

  // Walking and panning with keys or the thumb stick; nothing is rendered while no key is held.
  useEffect(() => {
    let last = performance.now();
    let id = requestAnimationFrame(function tick(now) {
      const dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      const a = adapterRef.current;
      const k = keys.current;
      let fwd = stick.current.y;
      let right = stick.current.x;
      if (k.has("w") || k.has("arrowup")) fwd += 1;
      if (k.has("s") || k.has("arrowdown")) fwd -= 1;
      if (k.has("d") || k.has("arrowright")) right += 1;
      if (k.has("a") || k.has("arrowleft")) right -= 1;
      if (a && (fwd !== 0 || right !== 0)) {
        const street = a.getCameraMode() === "street";
        // Above the city the pan speed grows with the height, like in a strategy game.
        const h = hud.last?.height ?? 300;
        const v = street ? (k.has("shift") ? RUN_M_S : WALK_M_S) : Math.max(60, (h - 40) * 0.9);
        a.walk(fwd * v * dt, right * v * dt);
      }
      id = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(id);
  }, [hud]);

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
  const notes = variantNotes(active.geometry, textureShown);
  const anyAi = notes.some((n) => n.ai);
  const sunUp = (sun?.apparentElevation ?? -90) > -0.833;
  const mapFrame = useMemo(
    () => frameFor(extent, { lon: MUSEUMSINSEL.longitude, lat: MUSEUMSINSEL.latitude, radius: 1500 }),
    [extent],
  );
  const shadowsOn = active.shadow !== "off";
  const shadowOn: Variant["shadow"] = availableOptions(AXES[0], FEATURES).some((o) => o.value === "lod2")
    ? "lod2"
    : "mesh";

  const copyLink = () => {
    hashWriter.flush();
    const url = window.location.href;
    if (!navigator.clipboard) return say("Link steht in der Adresszeile");
    navigator.clipboard
      .writeText(url)
      .then(() => say("Link kopiert"))
      .catch(() => say("Link steht in der Adresszeile"));
  };

  useEffect(() => {
    adapterRef.current?.setSunHoursVisible(sunHoursOn && sunHoursReady);
  }, [sunHoursOn, sunHoursReady]);

  const abLabel = (slot: "a" | "b") => {
    const v = slot === "a" ? compare.a : compare.b!;
    return diff.length > 0 && diff.length <= 2
      ? diff.map((k) => optionLabel(k, v[k])).join(", ")
      : variantName(v, FEATURES);
  };

  return (
    <>
      <div ref={container} className="viewer" />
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

      {touring && (
        <div className="cinema">
          <p>
            <strong>{clock(minutes)}</strong>
            {sun && tourCaption(sun.apparentElevation, (curve.sunset ?? 0) - minutes)}
          </p>
          <button type="button" className="chip" onClick={() => setTouring(false)}>
            Beenden
          </button>
        </div>
      )}

      {/* ---------- top left: brand and layers ---------- */}
      <header className="hud-tl">
        <button
          type="button"
          className={`glass icon-btn${drawer ? " on" : ""}`}
          aria-label="Ebenen und Varianten"
          aria-expanded={drawer}
          title="Ebenen und Varianten (L)"
          onClick={() => setDrawer((o) => !o)}
        >
          <IconLayers />
        </button>
        <div className="brand glass">
          <span className={`brand-mark${loaded ? "" : " loading"}`} aria-hidden="true" />
          <span className="brand-text">
            <strong>Berlin Lab</strong>
            <span>{loaded ? "Sonne & Schatten" : "lädt Stadt …"}</span>
          </span>
        </div>
      </header>

      {/* ---------- top centre: A/B and labels ---------- */}
      <div className="hud-tc">
        {compare.b && (
          <div className="ab-pill glass" role="group" aria-label="Variante A oder B zeigen">
            {(["a", "b"] as const).map((slot) => (
              <button
                key={slot}
                type="button"
                className={compare.show === slot ? "on" : ""}
                aria-pressed={compare.show === slot}
                title={describe(slot === "a" ? compare.a : compare.b!, FEATURES)}
                onClick={() => setCompare((c) => ({ ...c, show: slot }))}
              >
                <b>{slot.toUpperCase()}</b>
                <span>{abLabel(slot)}</span>
              </button>
            ))}
            <kbd title="Taste V wechselt zwischen A und B">V</kbd>
          </div>
        )}
        {notes.length > 0 && (
          <button
            type="button"
            className={`note-chip glass${anyAi ? " ai" : ""}`}
            aria-expanded={notesOpen}
            onClick={() => setNotesOpen((o) => !o)}
          >
            <IconInfo />
            {textureShown === "procedural"
              ? "Modellierte Fassaden"
              : textureShown === "facades"
                ? "Gemessene Fassaden · teils ergänzt"
                : textureShown === "preserved"
                  ? "Originalgebäude · modellierte Bäume"
                  : anyAi
                    ? "KI-verändert"
                    : "Textur verändert"}
          </button>
        )}
        {notesOpen && notes.length > 0 && (
          <div className="popover notes-pop">
            {textureShown === "photo" && config.photo && (
              <p>
                <a
                  href={new URL("photo-sources.json", new URL(config.photo.url, window.location.href)).href}
                  target="_blank"
                  rel="noreferrer"
                >
                  Fotoquellen und Lizenzen
                </a>
              </p>
            )}
            {notes.map((n) => (
              <p key={n.text} className={n.ai ? "ai" : ""}>
                {n.text}
              </p>
            ))}
          </div>
        )}
        {toast && (
          <div className="toast glass" role="status">
            {toast}
          </div>
        )}
      </div>

      {/* ---------- top right: compass and camera ---------- */}
      <div className="hud-tr">
        <Compass
          bus={hud}
          sunAzimuth={sunUp && sun ? sun.azimuth : null}
          onNorth={() => adapterRef.current?.resetNorth()}
          onRotate={(d) => adapterRef.current?.rotateBy(d)}
        />
        <nav className="rail glass" aria-label="Kamera">
          {MODES.map((m) => (
            <button
              key={m.mode}
              type="button"
              className={mode === m.mode ? "on" : ""}
              aria-pressed={mode === m.mode}
              title={m.title}
              onClick={() => switchMode(m.mode)}
            >
              <m.icon />
              <span>{m.label}</span>
            </button>
          ))}
          <hr />
          <button
            type="button"
            className={orbiting ? "on" : ""}
            aria-pressed={orbiting}
            title="Langsamer Rundflug um 360° (R)"
            onClick={toggleOrbit}
          >
            <IconRound />
            <span>360°</span>
          </button>
          {mode !== "street" && (
            <>
              <button
                type="button"
                className="zoom"
                title="Näher (+)"
                aria-label="Näher"
                onClick={() => adapterRef.current?.zoomBy(0.6)}
              >
                <IconPlus />
              </button>
              <button
                type="button"
                className="zoom"
                title="Weiter weg (−)"
                aria-label="Weiter weg"
                onClick={() => adapterRef.current?.zoomBy(1.6)}
              >
                <IconMinus />
              </button>
            </>
          )}
          {curve.sunset !== null && (
            <button
              type="button"
              title="Goldene Stunde: Flug in den Sonnenuntergang (G)"
              aria-label="Goldene Stunde: Flug in den Sonnenuntergang"
              onClick={startTour}
            >
              <IconSunset />
            </button>
          )}
          <button
            type="button"
            title="Zurück zur Übersicht (H)"
            aria-label="Zurück zur Übersicht"
            onClick={goHome}
          >
            <IconHome />
          </button>
          <button
            type="button"
            className={mapOpen ? "on" : ""}
            aria-pressed={mapOpen}
            title="Übersichtskarte (M)"
            aria-label="Übersichtskarte"
            onClick={() => setMapOpen((o) => !o)}
          >
            <IconMap />
          </button>
        </nav>
      </div>

      {mapOpen && (
        <Minimap
          bus={hud}
          frame={mapFrame}
          sunAzimuth={sunUp && sun ? sun.azimuth : null}
          marker={markerLL}
          onPick={(lon, lat) => adapterRef.current?.lookAtLonLat(lon, lat)}
        />
      )}

      {mode === "street" && isTouch() && <Joystick onChange={(x, y) => (stick.current = { x, y })} />}

      {/* ---------- bottom: sun card, legend, hint, time dock ---------- */}
      <div className="hud-bottom">
        {timeline && (
          <div className="glass card-wrap">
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
          </div>
        )}
        {sunHoursOn && sunHoursReady && (
          <div
            className="legend-chip glass"
            title="Direkte Sonne pro Tag auf Dächern und Boden, aus LoD2 und Bäumen berechnet"
          >
            <span className="micro">Sonnenstunden</span>0 h{" "}
            <span className="ramp" style={{ background: rampCss() }} /> {SUN_HOURS_MAX} h
          </div>
        )}
        {hint && !timeline && (
          <div className="hint glass">
            <span>
              {mode === "street"
                ? isTouch()
                  ? "Ziehen: umschauen · Daumenstick: gehen"
                  : "Ziehen: umschauen · WASD: gehen (Shift rennt)"
                : isTouch()
                  ? "Ein Finger: schieben · Zwei Finger: drehen und neigen"
                  : "Links ziehen: schieben · Rechts ziehen: 360° drehen · WASD/QE"}
              {(grid || trees) && " · Tippen: Sonne an diesem Ort"}
            </span>
            {!isTouch() && (
              <button
                type="button"
                className="hint-keys"
                onClick={() => setHelp(true)}
                aria-label="Tastenkürzel"
              >
                <IconKeyboard />
              </button>
            )}
            <button type="button" className="hint-close" onClick={closeHint} aria-label="Hinweis schließen">
              <IconClose />
            </button>
          </div>
        )}
        <div className="glass dock-wrap">
          <TimeDock
            day={day}
            minutes={minutes}
            sun={sun}
            curve={curve}
            playing={playing}
            speed={Math.round(speed / 30)}
            days={SEASONS}
            scenes={SCENES}
            onMinutes={(m) => {
              setPlaying(false);
              setMinutes(m);
            }}
            onDay={(d, m) => {
              setDay(d);
              if (m !== undefined) {
                setPlaying(false);
                setMinutes(m);
              }
            }}
            onPlay={() => setPlaying((p) => !p)}
            onSpeed={() => setSpeedIdx((i) => (i + 1) % PLAY_SPEEDS.length)}
          />
        </div>
      </div>

      {/* ---------- layers drawer ---------- */}
      {drawer && <div className="scrim" onClick={() => setDrawer(false)} aria-hidden="true" />}
      <aside
        className={`drawer glass${drawer ? " open" : ""}`}
        aria-label="Ebenen und Varianten"
        aria-hidden={!drawer}
      >
        <div className="drawer-head">
          <strong>Ebenen</strong>
          <button
            type="button"
            className="icon-btn flat"
            aria-label="Schließen"
            onClick={() => setDrawer(false)}
          >
            <IconClose />
          </button>
        </div>

        <section>
          <div className="micro">Ebenen</div>
          <label htmlFor="quality">Bildqualität</label>
          <select
            id="quality"
            value={config.quality}
            onChange={(e) => {
              const url = new URL(window.location.href);
              url.searchParams.set("quality", e.target.value);
              url.hash = encodeState({
                ...compare,
                time: `${day}T${clock(shown)}`,
                camera: adapterRef.current?.getView() ?? null,
              });
              window.location.assign(url.href);
            }}
          >
            <option value="auto">Automatisch</option>
            <option value="balanced">Ausgewogen</option>
            <option value="ultra">Ultra (hoher GPU-Bedarf)</option>
          </select>
          <label className="switch">
            <span>
              Schatten
              <small>Gebäude und Bäume werfen Schatten zur gewählten Uhrzeit</small>
            </span>
            <input
              type="checkbox"
              checked={shadowsOn}
              onChange={(e) => setActive({ ...active, shadow: e.target.checked ? shadowOn : "off" })}
            />
          </label>
          {sunHoursReady && (
            <label className="switch">
              <span>
                Sonnenstunden
                <small>Direkte Sonne pro Tag auf Dächern und Boden, berechnet</small>
              </span>
              <input type="checkbox" checked={sunHoursOn} onChange={(e) => setSunHoursOn(e.target.checked)} />
            </label>
          )}
        </section>

        {presets.length > 1 && (
          <section>
            <div className="micro">
              {compare.b ? `Darstellung · Variante ${compare.show.toUpperCase()}` : "Darstellung"}
            </div>
            <div className="tiles">
              {presets.map((p) => {
                const on = sameVariant(p.variant, active);
                return (
                  <button
                    key={p.id}
                    type="button"
                    className={`tile${on ? " on" : ""}`}
                    aria-pressed={on}
                    title={p.title}
                    onClick={() => setActive(p.variant)}
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>
          </section>
        )}

        {comparisons.length > 0 && (
          <section>
            <label className="micro" htmlFor="compare">
              A/B-Vergleich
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
              <option value="">Kein Vergleich</option>
              {comparisons.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
              {compareId === "custom" && <option value="custom">Eigener Vergleich</option>}
            </select>
            {compare.b && (
              <p className="small muted">
                {diff.length === 0
                  ? "A und B sind gleich: unter „Einzeln einstellen“ eine Einstellung ändern."
                  : diff.length > 2
                    ? `Unterschied: ${describe(compare.a, FEATURES, diff)} ↔ ${describe(compare.b, FEATURES, diff)}`
                    : "Taste V oder die Leiste oben wechselt zwischen A und B."}
              </p>
            )}
          </section>
        )}

        {notes.length > 0 && (
          <section className="notes">
            <div className="micro">Kennzeichnung</div>
            {textureShown === "photo" && config.photo && (
              <p>
                <a
                  href={new URL("photo-sources.json", new URL(config.photo.url, window.location.href)).href}
                  target="_blank"
                  rel="noreferrer"
                >
                  Fotoquellen und Lizenzen
                </a>
              </p>
            )}
            {notes.map((n) => (
              <p key={n.text} className={n.ai ? "ai" : ""}>
                {n.text}
              </p>
            ))}
          </section>
        )}

        <details className="section-details">
          <summary>
            Einzeln einstellen
            {compare.b ? ` (Variante ${compare.show.toUpperCase()})` : ""}
          </summary>
          {axesShown.map(({ axis, options }) => (
            <div className="axis" key={axis.key}>
              <span className="micro">{axis.label}</span>
              <div className="chips">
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
            </div>
          ))}
          <div className="chips">
            {!compare.b ? (
              <button
                type="button"
                className="chip"
                title="Die aktuelle Variante als A und B übernehmen, dann B einzeln ändern"
                onClick={() => setCompare((c) => ({ a: c.a, b: c.a, show: "b" }))}
              >
                Eigenen Vergleich starten
              </button>
            ) : (
              <button
                type="button"
                className="chip"
                onClick={() =>
                  setCompare((c) => ({ a: c.show === "b" && c.b ? c.b : c.a, b: null, show: "a" }))
                }
              >
                Vergleich beenden
              </button>
            )}
          </div>
        </details>

        <section>
          <div className="micro">Ansicht teilen</div>
          <div className="chips">
            <button type="button" className="chip" onClick={copyLink}>
              <IconLink /> Link kopieren
            </button>
            <button
              type="button"
              className="chip"
              title="Kamera in den Link übernehmen, damit dieselbe Ansicht wieder geöffnet werden kann"
              onClick={() => {
                const a = adapterRef.current;
                if (a) setCamera(a.getView());
                say("Ansicht im Link gespeichert");
              }}
            >
              Ansicht merken
            </button>
            <a className="chip" href={`${import.meta.env.BASE_URL}about/`}>
              Was ist Berlin Lab?
            </a>
            {camera && (
              <button
                type="button"
                className="chip"
                onClick={() => adapterRef.current?.setView({ t: 0, ...camera })}
              >
                Zur gemerkten Ansicht
              </button>
            )}
          </div>
        </section>

        <details className="section-details">
          <summary>Diagnose</summary>
          <p className="small muted status">
            {textureLoading ? "Textur lädt … · " : ""}
            {status}
            {frameInfo && ` · ${frameInfo}`}
          </p>
          <div className="chips">
            <button type="button" className="chip" onClick={() => void window.__berlinLab?.runFlight()}>
              Referenzflug
            </button>
            {!isTouch() && (
              <button type="button" className="chip" onClick={() => setHelp(true)}>
                Tastenkürzel
              </button>
            )}
          </div>
          {result && (
            <details>
              <summary className="small">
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
        </details>
      </aside>

      {help && (
        <div className="modal-scrim" onClick={() => setHelp(false)}>
          <div
            className="modal glass"
            role="dialog"
            aria-label="Tastenkürzel"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="drawer-head">
              <strong>Steuerung</strong>
              <button
                type="button"
                className="icon-btn flat"
                aria-label="Schließen"
                onClick={() => setHelp(false)}
              >
                <IconClose />
              </button>
            </div>
            <dl className="keys">
              <dt>Linke Maustaste ziehen</dt>
              <dd>Karte schieben (Straße: umschauen)</dd>
              <dt>Rechte Maustaste ziehen</dt>
              <dd>360° drehen und neigen</dd>
              <dt>Mausrad</dt>
              <dd>Zoomen</dd>
              <dt>
                <kbd>W</kbd>
                <kbd>A</kbd>
                <kbd>S</kbd>
                <kbd>D</kbd>
              </dt>
              <dd>Bewegen (Shift: rennen)</dd>
              <dt>
                <kbd>Q</kbd>
                <kbd>E</kbd>
              </dt>
              <dd>Drehen</dd>
              <dt>
                <kbd>1</kbd>
                <kbd>2</kbd>
                <kbd>3</kbd>
              </dt>
              <dd>Orbit · Vogel · Straße</dd>
              <dt>
                <kbd>R</kbd>
              </dt>
              <dd>Rundflug 360°</dd>
              <dt>
                <kbd>G</kbd>
              </dt>
              <dd>Goldene Stunde: Flug in den Sonnenuntergang</dd>
              <dt>
                <kbd>N</kbd> <kbd>H</kbd>
              </dt>
              <dd>Norden oben · Übersicht</dd>
              <dt>
                <kbd>Leertaste</kbd>
              </dt>
              <dd>Tagesablauf abspielen</dd>
              <dt>
                <kbd>V</kbd>
              </dt>
              <dd>A/B wechseln</dd>
              <dt>
                <kbd>L</kbd> <kbd>M</kbd>
              </dt>
              <dd>Ebenen · Karte</dd>
            </dl>
          </div>
        </div>
      )}
    </>
  );
}
