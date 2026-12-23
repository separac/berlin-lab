/**
 * Variants of the scene as data (B-056, D-032): every test switch of the viewer is
 * one axis with exclusive options. Presets and comparisons are named combinations,
 * so the panel shows a few choices instead of one control per switch.
 *
 * A new variant (e.g. another texture set) is one more option on an axis plus a
 * "needs" entry; presets, the A/B comparison, the URL state and the expert panel
 * pick it up without further code.
 */

export type ShadowOption = "lod2" | "mesh" | "off";
export type GeometryOption = "mesh" | "splats" | "lod2";
export type TextureOption =
  | "original"
  | "delit"
  | "ai"
  | "block"
  | "seedvr2"
  | "flux2"
  | "flux2berlin"
  | "splatsberlin"
  | "hybrid"
  | "hybridflux"
  | "hybridselect"
  | "hybridtrellis"
  | "preserved"
  | "facades"
  | "procedural"
  | "clean"
  | "photo";
export type LeavesOption = "auto" | "on" | "off";

export interface Variant {
  shadow: ShadowOption;
  geometry: GeometryOption;
  texture: TextureOption;
  leaves: LeavesOption;
}

export type AxisKey = keyof Variant;

/** Data that is loaded for this build (from the URL configuration). */
export type Feature =
  | "lod2"
  | "splats"
  | "alt"
  | "ai"
  | "trees"
  | "block"
  | "seedvr2"
  | "flux2"
  | "flux2berlin"
  | "splatsberlin"
  | "hybrid"
  | "hybridflux"
  | "hybridselect"
  | "hybridtrellis"
  | "preserved"
  | "facades"
  | "procedural"
  | "clean"
  | "photo";
export type Features = Record<Feature, boolean>;

export interface AxisOption {
  value: string;
  /** Short label for chips. */
  label: string;
  /** Tooltip: what the option does and how far to trust it. */
  title: string;
  /** Only offered when this data is loaded. */
  needs?: Feature;
  /** Option to use instead when the data is missing; default is the first available option. */
  fallback?: string;
}

export interface Axis {
  key: AxisKey;
  label: string;
  options: AxisOption[];
  /** The whole axis only makes sense with this data. */
  needs?: Feature;
}

export const AXES: readonly Axis[] = [
  {
    key: "shadow",
    label: "Schatten aus",
    options: [
      {
        value: "lod2",
        label: "LoD2",
        title: "Amtliche LoD2-Gebäude und Baumkronen werfen die Schatten (unsichtbar, geprüfte Geometrie)",
        needs: "lod2",
      },
      {
        value: "mesh",
        label: "Fotomesh",
        title: "Das Fotomesh wirft die Schatten selbst, mit Bäumen, aber ungeprüft",
      },
      { value: "off", label: "Aus", title: "Keine Schlagschatten, nur Licht" },
    ],
  },
  {
    key: "geometry",
    label: "Darstellung",
    options: [
      { value: "mesh", label: "Fotomesh", title: "Fotorealistisches Mesh des Bildflugs" },
      {
        value: "splats",
        label: "Splats",
        title: "Gaussian Splats aus der entschatteten Textur, im Ausschnitt statt des Meshes (Technik-Test)",
        needs: "splats",
      },
      {
        value: "lod2",
        label: "LoD2-Modell",
        title: "LoD2-Gebäude und Kronen sichtbar: die Geometrie, mit der Schatten und Sonnenzeiten rechnen",
        needs: "lod2",
      },
    ],
  },
  {
    key: "texture",
    label: "Textur",
    options: [
      { value: "original", label: "Original", title: "Fotos des Bildflugs mit eingebrannten Schatten" },
      {
        value: "delit",
        label: "Entschattet",
        title: "Eingebrannte Schatten des Bildflugs aus der Geometrie berechnet und aufgehellt",
        needs: "alt",
      },
      {
        value: "ai",
        label: "KI-geschärft",
        fallback: "delit",
        title:
          "Test: Nahtexturen mit KI (Real-ESRGAN) doppelt so fein gerechnet; Details können erfunden sein",
        needs: "ai",
      },
      {
        value: "block",
        label: "Block 5 cm",
        fallback: "delit",
        title:
          "Referenz ohne KI: Block Alte Nationalgalerie/Kolonnadenhof mit neuem 5-cm-Atlas aus derselben Pipeline wie die KI-Varianten",
        needs: "block",
      },
      {
        value: "seedvr2",
        label: "KI SeedVR2",
        fallback: "block",
        title:
          "Test: Block-Textur aus 105 Ansichten zurückgebacken, die SeedVR2 (einstufige Diffusion) restauriert hat; Details können erfunden sein",
        needs: "seedvr2",
      },
      {
        value: "flux2",
        label: "KI FLUX.2",
        fallback: "block",
        title:
          "Test: Block-Textur aus 105 Ansichten zurückgebacken, die FLUX.2 Klein per Prompt geschärft hat; generativer, Details können erfunden sein",
        needs: "flux2",
      },
      {
        value: "flux2berlin",
        label: "KI FLUX.2 Berlin",
        fallback: "flux2",
        title:
          "Test: wie KI FLUX.2, aber mit einer LoRA, die auf Paaren aus Fotomesh-Render und echtem Foto dieses Ortes trainiert ist (Berlin-Restorer); Details können erfunden sein",
        needs: "flux2berlin",
      },
      {
        value: "splatsberlin",
        label: "KI-Splats Berlin",
        fallback: "flux2berlin",
        title:
          "Test: Gaussian Splats, direkt auf den 105 KI-Ansichten (FLUX.2 Berlin) mit ihren Kameras trainiert statt aufs Mesh gebacken; Details können erfunden sein",
        needs: "splatsberlin",
      },
      {
        value: "hybrid",
        label: "Hybrid",
        fallback: "block",
        title:
          "Test: Block mit LoD2-Wänden und -Dächern, Fotomesh nur bei Säulen und Vorbauten, Bäume als Modelle aus Luftbild und Mesh-Höhe; Textur ohne KI",
        needs: "hybrid",
      },
      {
        value: "hybridflux",
        label: "Hybrid + FLUX.2",
        fallback: "hybrid",
        title:
          "Test: Hybrid-Geometrie mit der FLUX.2-Textur; Äste und Blätter der Bäume sind generiert, Details können erfunden sein",
        needs: "hybridflux",
      },
      {
        value: "hybridselect",
        label: "Hybrid + KI je Fläche",
        fallback: "hybridflux",
        title:
          "Test: Hybrid-Geometrie, jede Fläche trägt genau ein KI-Bild (FLUX.2 Berlin) statt eines Mittelwerts aus allen Ansichten; schärfer, an Nähten Sprünge möglich, Details können erfunden sein",
        needs: "hybridselect",
      },
      {
        value: "preserved",
        label: "Original + neue Bäume",
        needs: "preserved",
        fallback: "original",
        title:
          "Bildflug-Gebäude samt Dachaufbauten erhalten; nur erkannte Kronen durch Baumgeometrie ersetzt.",
      },
      {
        value: "facades",
        label: "Gemessene Fassaden",
        needs: "facades",
        fallback: "delit",
        title:
          "Fenster, Balkone und Putzfarben aus dem entzerrten Fotomesh gelesen und als scharfe Geometrie gebaut; Dächer bleiben Fotomesh.",
      },
      {
        value: "procedural",
        label: "Stadtgenerator",
        needs: "procedural",
        fallback: "original",
        title:
          "Pilot Prenzlauer Berg: amtliche Gebäudehüllen, modellierte Fassaden. Details sind nicht vermessen.",
      },
      {
        value: "clean",
        label: "Gelände + Bäume",
        needs: "clean",
        fallback: "delit",
        title:
          "Test: Gebäude aus Photomesh erhalten, Baumkronen entfernt, Boden geschätzt und Baumdaten separat.",
      },
      {
        value: "photo",
        label: "Echte Fassadenfotos",
        needs: "photo",
        fallback: "clean",
        title:
          "Gleiche Geometrie, sichtbare Fassaden aus ausgerichteten Fotos; übrige Flächen aus der Referenz.",
      },
      {
        value: "hybridtrellis",
        label: "Hybrid + TRELLIS",
        fallback: "hybridselect",
        title:
          "Test: wie Hybrid + KI je Fläche, aber die Alte Nationalgalerie selbst ist ein KI-3D-Modell (TRELLIS.2 aus drei KI-Bildern), eingepasst auf LoD2 und Fotomesh; Form plausibel, nicht gemessen, Freitreppe aus dem Bestand",
        needs: "hybridtrellis",
      },
    ],
  },
  {
    key: "leaves",
    label: "Laub",
    needs: "trees",
    options: [
      {
        value: "auto",
        label: "Nach Datum",
        title: "Laubbäume tragen Laub von Ende April bis Anfang November",
      },
      { value: "on", label: "An", title: "Laubbäume immer mit Laub" },
      { value: "off", label: "Aus", title: "Laubbäume immer kahl" },
    ],
  },
];

/** Options of an axis that this build can show. */
export function availableOptions(axis: Axis, f: Features): AxisOption[] {
  if (axis.needs && !f[axis.needs]) return [];
  return axis.options.filter((o) => !o.needs || f[o.needs]);
}

/** Replace options whose data is missing with the first available one of the axis. */
export function normalize(v: Variant, f: Features): Variant {
  const out = { ...v };
  for (const axis of AXES) {
    const opts = availableOptions(axis, f);
    if (opts.length === 0) {
      (out as Record<AxisKey, string>)[axis.key] = axis.options[0].value;
    } else if (!opts.some((o) => o.value === out[axis.key])) {
      // Follow the fallback chain (e.g. KI FLUX.2 -> Block 5 cm -> Entschattet) to the first loaded option.
      let fb = axis.options.find((o) => o.value === out[axis.key])?.fallback;
      const seen = new Set<string>();
      while (fb && !opts.some((o) => o.value === fb) && !seen.has(fb)) {
        seen.add(fb);
        fb = axis.options.find((o) => o.value === fb)?.fallback;
      }
      (out as Record<AxisKey, string>)[axis.key] = opts.find((o) => o.value === fb)?.value ?? opts[0].value;
    }
  }
  return out;
}

export interface Preset {
  id: string;
  label: string;
  title: string;
  variant: Variant;
}

/** Best current combination: LoD2 shadows on the delit photomesh (D-028, D-027). */
export const BEST: Variant = { shadow: "lod2", geometry: "mesh", texture: "delit", leaves: "auto" };

export const PRESETS: readonly Preset[] = [
  { id: "best", label: "Bester Stand", title: "LoD2-Schatten auf dem entschatteten Fotomesh", variant: BEST },
  {
    id: "raw",
    label: "Rohes Fotomesh",
    title: "Original-Fotos, das Mesh wirft seine Schatten selbst",
    variant: { shadow: "mesh", geometry: "mesh", texture: "original", leaves: "auto" },
  },
  {
    id: "model",
    label: "Rechenmodell",
    title: "LoD2-Gebäude und Kronen, mit denen Schatten und Sonnenzeiten gerechnet werden",
    variant: { ...BEST, geometry: "lod2" },
  },
  {
    id: "splats",
    label: "Splats",
    title: "Technik-Test Gaussian Splats",
    variant: { ...BEST, geometry: "splats" },
  },
  {
    id: "ai",
    label: "KI-Test",
    title: "KI-geschärfte Nahtexturen (Test)",
    variant: { ...BEST, texture: "ai" },
  },
  {
    id: "detail",
    label: "KI-Detail",
    title: "Block Alte Nationalgalerie mit KI-Detail aus FLUX.2 (Test)",
    variant: { ...BEST, texture: "flux2" },
  },
  {
    id: "restorer",
    label: "KI Berlin",
    title: "Block Alte Nationalgalerie mit FLUX.2 und Berlin-Restorer-LoRA (Test)",
    variant: { ...BEST, texture: "flux2berlin" },
  },
  {
    id: "splatsberlin",
    label: "KI-Splats",
    title: "Block Alte Nationalgalerie als Splats aus den KI-Ansichten (Test)",
    variant: { ...BEST, texture: "splatsberlin" },
  },
  {
    id: "hybrid",
    label: "Hybrid",
    title: "Block Alte Nationalgalerie: LoD2-Hülle, Baummodelle und FLUX.2-Textur (Test)",
    variant: { ...BEST, texture: "hybridflux" },
  },
  {
    id: "hybridselect",
    label: "KI je Fläche",
    title: "Block Alte Nationalgalerie: Hybrid-Geometrie, je Fläche ein KI-Bild (Test)",
    variant: { ...BEST, texture: "hybridselect" },
  },
  {
    id: "hybridtrellis",
    label: "TRELLIS",
    title: "Block Alte Nationalgalerie: Gebäude als KI-3D-Modell (TRELLIS.2), je Fläche ein KI-Bild (Test)",
    variant: { ...BEST, texture: "hybridtrellis" },
  },
];

export interface Comparison {
  id: string;
  /** What is compared, for the selector. */
  label: string;
  a: Variant;
  b: Variant;
}

/** Each comparison changes one axis against the best state, so the difference has one cause. */
export const COMPARISONS: readonly Comparison[] = [
  {
    id: "preserved",
    label: "Fotomesh ↔ Originalgebäude + neue Bäume",
    a: { ...BEST, texture: "original" },
    b: { ...BEST, texture: "preserved" },
  },
  {
    id: "facades",
    label: "Fotomesh ↔ gemessene Fassaden",
    a: BEST,
    b: { ...BEST, texture: "facades" },
  },
  {
    id: "procedural",
    label: "Fotomesh ↔ Stadtgenerator",
    a: { ...BEST, texture: "original" },
    b: { ...BEST, texture: "procedural" },
  },
  { id: "quality-clean", label: "Photomesh ↔ Gelände + Bäume", a: BEST, b: { ...BEST, texture: "clean" } },
  {
    id: "quality-photo",
    label: "Gelände + Bäume ↔ echte Fassadenfotos",
    a: { ...BEST, texture: "clean" },
    b: { ...BEST, texture: "photo" },
  },
  { id: "shadow", label: "Schatten: LoD2 ↔ Fotomesh", a: BEST, b: { ...BEST, shadow: "mesh" } },
  { id: "delit", label: "Textur: entschattet ↔ Original", a: BEST, b: { ...BEST, texture: "original" } },
  { id: "ai", label: "KI-geschärft ↔ entschattet", a: { ...BEST, texture: "ai" }, b: BEST },
  {
    id: "detail-seedvr2",
    label: "KI-Detail SeedVR2 ↔ ohne KI",
    a: { ...BEST, texture: "seedvr2" },
    b: { ...BEST, texture: "block" },
  },
  {
    id: "detail-flux2",
    label: "KI-Detail FLUX.2 ↔ ohne KI",
    a: { ...BEST, texture: "flux2" },
    b: { ...BEST, texture: "block" },
  },
  {
    id: "detail-models",
    label: "KI-Detail: SeedVR2 ↔ FLUX.2",
    a: { ...BEST, texture: "seedvr2" },
    b: { ...BEST, texture: "flux2" },
  },
  {
    id: "detail-restorer",
    label: "KI-Detail: FLUX.2 Berlin ↔ FLUX.2",
    a: { ...BEST, texture: "flux2berlin" },
    b: { ...BEST, texture: "flux2" },
  },
  {
    id: "splats-restorer",
    label: "KI-Splats ↔ KI FLUX.2 Berlin gebacken",
    a: { ...BEST, texture: "splatsberlin" },
    b: { ...BEST, texture: "flux2berlin" },
  },
  {
    id: "restorer-block",
    label: "KI-Detail FLUX.2 Berlin ↔ ohne KI",
    a: { ...BEST, texture: "flux2berlin" },
    b: { ...BEST, texture: "block" },
  },
  {
    id: "hybrid-geometry",
    label: "Hybrid ↔ Fotomesh (beide FLUX.2)",
    a: { ...BEST, texture: "hybridflux" },
    b: { ...BEST, texture: "flux2" },
  },
  {
    id: "select-mix",
    label: "KI je Fläche ↔ KI gemischt (Hybrid)",
    a: { ...BEST, texture: "hybridselect" },
    b: { ...BEST, texture: "hybridflux" },
  },
  {
    id: "trellis-select",
    label: "TRELLIS ↔ KI je Fläche",
    a: { ...BEST, texture: "hybridtrellis" },
    b: { ...BEST, texture: "hybridselect" },
  },
  {
    id: "select-splats",
    label: "KI je Fläche ↔ KI-Splats",
    a: { ...BEST, texture: "hybridselect" },
    b: { ...BEST, texture: "splatsberlin" },
  },
  {
    id: "hybrid-ai",
    label: "Hybrid: FLUX.2 ↔ ohne KI",
    a: { ...BEST, texture: "hybridflux" },
    b: { ...BEST, texture: "hybrid" },
  },
  { id: "splats", label: "Splats ↔ Fotomesh", a: { ...BEST, geometry: "splats" }, b: BEST },
  { id: "model", label: "Fotomesh ↔ Rechenmodell", a: BEST, b: { ...BEST, geometry: "lod2" } },
  { id: "leaves", label: "Laub an ↔ aus", a: { ...BEST, leaves: "on" }, b: { ...BEST, leaves: "off" } },
  {
    id: "raw",
    label: "Bester Stand ↔ rohes Fotomesh",
    a: BEST,
    b: { shadow: "mesh", geometry: "mesh", texture: "original", leaves: "auto" },
  },
];

export function sameVariant(a: Variant, b: Variant): boolean {
  return AXES.every((x) => a[x.key] === b[x.key]);
}

/**
 * Comparisons for this build: both sides reduced to loaded data, dropped when the
 * sides become equal, duplicates (also swapped ones) removed (e.g. without LoD2 the shadow comparison goes).
 */
export function availableComparisons(f: Features): Comparison[] {
  const out: Comparison[] = [];
  for (const c of COMPARISONS) {
    if (c.id === "procedural" && !f.procedural) continue;
    if (c.id === "preserved" && !f.preserved) continue;
    if (c.id === "facades" && !f.facades) continue;
    if ((c.id === "quality-clean" && !f.clean) || (c.id === "quality-photo" && (!f.clean || !f.photo)))
      continue;
    const a = normalize(c.a, f);
    const b = normalize(c.b, f);
    if (sameVariant(a, b)) continue;
    // An earlier comparison with the same sides, in either order, already covers it.
    if (
      out.some(
        (x) => (sameVariant(x.a, a) && sameVariant(x.b, b)) || (sameVariant(x.a, b) && sameVariant(x.b, a)),
      )
    )
      continue;
    out.push({ ...c, a, b });
  }
  return out;
}

/** Presets for this build, reduced to loaded data; a preset that falls onto an earlier one is dropped. */
export function availablePresets(f: Features): Preset[] {
  const out: Preset[] = [];
  for (const p of PRESETS) {
    const variant = normalize(p.variant, f);
    if (!out.some((x) => sameVariant(x.variant, variant))) out.push({ ...p, variant });
  }
  return out;
}

export function optionLabel(key: AxisKey, value: string): string {
  return AXES.find((a) => a.key === key)?.options.find((o) => o.value === value)?.label ?? value;
}

/** Name of a variant: the preset it matches, otherwise its axis values. */
export function variantName(v: Variant, f: Features): string {
  const p = availablePresets(f).find((x) => sameVariant(x.variant, v));
  if (p) return p.label;
  return describe(v, f);
}

/** "Schatten aus LoD2 · Fotomesh · Entschattet" (axes without choice are left out). */
export function describe(v: Variant, f: Features, keys: AxisKey[] = AXES.map((a) => a.key)): string {
  return AXES.filter((a) => keys.includes(a.key) && availableOptions(a, f).length > 1)
    .map((a) => `${a.label} ${optionLabel(a.key, v[a.key])}`)
    .join(" · ");
}

/** Axes on which two variants differ. */
export function differingAxes(a: Variant, b: Variant): AxisKey[] {
  return AXES.filter((x) => a[x.key] !== b[x.key]).map((x) => x.key);
}

// --- URL state ------------------------------------------------------------

/** Camera for a reproducible view; same fields as a flight keyframe without time. */
export interface CameraView {
  lon: number;
  lat: number;
  height: number;
  heading: number;
  pitch: number;
}

export interface ViewState {
  a: Variant;
  /** Second variant of an A/B comparison, or null for a single variant. */
  b: Variant | null;
  show: "a" | "b";
  /** Wall clock in Berlin, "YYYY-MM-DDTHH:MM". */
  time: string | null;
  camera: CameraView | null;
}

const AXIS_ORDER = AXES.map((a) => a.key);

export function encodeVariant(v: Variant): string {
  return AXIS_ORDER.map((k) => v[k]).join(".");
}

/** Missing or unknown parts fall back to the given variant. */
export function decodeVariant(s: string, fallback: Variant): Variant {
  const parts = s.split(".");
  const out = { ...fallback };
  AXES.forEach((axis, i) => {
    const p = parts[i];
    if (p && axis.options.some((o) => o.value === p)) (out as Record<AxisKey, string>)[axis.key] = p;
  });
  return out;
}

/** Hash part of the URL, so the query keeps the data configuration: #a=…&b=…&show=b&t=…&cam=… */
export function encodeState(s: ViewState): string {
  const q = new URLSearchParams();
  q.set("a", encodeVariant(s.a));
  if (s.b) {
    q.set("b", encodeVariant(s.b));
    if (s.show === "b") q.set("show", "b");
  }
  if (s.time) q.set("t", s.time);
  if (s.camera) {
    const c = s.camera;
    q.set(
      "cam",
      [
        c.lon.toFixed(6),
        c.lat.toFixed(6),
        c.height.toFixed(1),
        c.heading.toFixed(1),
        c.pitch.toFixed(1),
      ].join(","),
    );
  }
  return q.toString();
}

export function decodeState(hash: string, fallback: Variant): ViewState {
  const q = new URLSearchParams(hash.replace(/^#/, ""));
  const a = q.has("a") ? decodeVariant(q.get("a")!, fallback) : fallback;
  const b = q.has("b") ? decodeVariant(q.get("b")!, a) : null;
  const t = q.get("t");
  const time = t && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(t) ? t : null;
  const cam = (q.get("cam") ?? "").split(",").map(Number);
  const camera =
    cam.length === 5 && cam.every(Number.isFinite)
      ? { lon: cam[0], lat: cam[1], height: cam[2], heading: cam[3], pitch: cam[4] }
      : null;
  return { a, b, show: b && q.get("show") === "b" ? "b" : "a", time, camera };
}
