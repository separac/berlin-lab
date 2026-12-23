/** Runtime configuration from URL parameters, so the same build serves dev, devices and benchmarks. */
export interface TilesetSource {
  label: string;
  url: string;
}

export type Quality = "auto" | "balanced" | "ultra";

export interface AppConfig {
  quality: Quality;
  resolutionScale: number;
  /** Sharp resting picture, lower load while moving if frames are slow (B-016). */
  adaptive: boolean;
  ultra: boolean;
  procedural: TilesetSource | null;
  preserved: TilesetSource | null;
  /** Walls rebuilt from windows and balconies measured in the photomesh (B-079). */
  facades: TilesetSource | null;
  clean: TilesetSource | null;
  photo: TilesetSource | null;
  tilesets: TilesetSource[];
  /** Run the reference flight automatically after start (devices without Playwright). */
  autorun: boolean;
  /** Free label stored in the benchmark result, e.g. "iphone16pro-safari". */
  label: string;
  /** Show the OpenStreetMap base layer (needs network). */
  basemap: boolean;
  /** Point the camera at the first tileset once it is loaded instead of the Museumsinsel default. */
  focus: boolean;
  /** Cast shadows from the sun (shadow map). */
  shadows: boolean;
  /** Shadow map cascade size in pixels; 1024 on touch devices with four cascades, else 2048. */
  shadowMapSize: number;
  /** Tile cache budget in MB (Cesium coarsens detail levels above it); smaller on touch devices. */
  tileCacheMb: number;
  /** Screen-space error of the photomesh levels; coarser on touch devices to save memory (B-066). */
  tileSse: number;
  /** Render only when something changed (Cesium requestRenderMode); off with &ondemand=0. */
  renderOnDemand: boolean;
  /** Shadow map cascades, 1 or 4; one is cheaper and enough for the short touch range (&cascades=). */
  shadowCascades: 1 | 4;
  /** Distance in metres up to which shadows are drawn (&shadowdist=). */
  shadowDistance: number;
  /** Alternative to the first tileset, e.g. AI-delit textures (B-029); loaded on first use. */
  alt: TilesetSource | null;
  /** AI-sharpened variant of the alternative (bl-texture-upscale, B-055), labelled as AI. */
  ai: TilesetSource | null;
  /** One block re-baked at 5 cm without AI (bl-detail bake, B-057): fair reference for the AI detail. */
  block: TilesetSource | null;
  /** Same block, texture re-baked from SeedVR2-enhanced views (B-057), labelled as AI. */
  seedvr2: TilesetSource | null;
  /** Same block, texture re-baked from FLUX.2-Klein-edited views (B-057), labelled as AI. */
  flux2: TilesetSource | null;
  /** Same block, FLUX.2 with the Berlin restorer LoRA trained on render/photo pairs (B-060), AI. */
  flux2berlin: TilesetSource | null;
  /** Same block as Gaussian splats trained on the restorer views (B-061), AI. */
  splatsberlin: TilesetSource | null;
  /** Hybrid block (bl-hybrid, B-058): LoD2 shell, photomesh details, tree models; texture without AI. */
  hybrid: TilesetSource | null;
  /** Hybrid block with the texture baked from FLUX.2-edited views (B-058), labelled as AI. */
  hybridflux: TilesetSource | null;
  /** Hybrid with one AI view per face instead of a blend (B-062), AI. */
  hybridselect: TilesetSource | null;
  hybridtrellis: TilesetSource | null;
  /** LoD2 buildings: shadow caster for the photomesh and analysis geometry (B-018). */
  lod2: TilesetSource | null;
  /** How far the invisible LoD2 caster is pushed away from the sun, metres (self-shadowing). */
  lod2Bias: number;
  /** Gaussian splats for a window of the mesh tile (B-053). */
  splats: TilesetSource | null;
  /** LoD2 roof height map (bl-lod2-heightmap) for shadows on the splats. */
  heights: string | null;
  /** Tolerance below the shadow height before a splat counts as shaded, metres. */
  splatBias: number;
  /** Tree crowns from the tree register (bl-trees trees.json): shadow casters and analysis. */
  trees: string | null;
  /** Tree models with detail levels (bl-tree-lod), always shown and casting shadows. */
  treeTiles: TilesetSource | null;
  /** Sun hours map JSON from bl-sunhours (B-044). */
  sunHours: string | null;
  /** LoD2 roof height map in the photomesh frame for the sun timeline of a tapped point. */
  analysis: string | null;
}

/** "label:url" or a bare url; a scheme like https: is not a label. */
function parseSource(entry: string, fallbackLabel: string): TilesetSource {
  const idx = entry.indexOf(":");
  const hasLabel = idx > 0 && !entry.slice(0, idx).includes("/") && !/^https?$/.test(entry.slice(0, idx));
  return hasLabel
    ? { label: entry.slice(0, idx), url: entry.slice(idx + 1) }
    : { label: fallbackLabel, url: entry };
}

const SHADOW_MAP_SIZES = [512, 1024, 2048, 4096];

/**
 * ?tiles=mesh:/data/mesh/tileset.json,lod2:/data/lod2/tileset.json
 * &autorun=1 &label=iphone16pro &basemap=0 &focus=1 &shadows=0 &shadowmap=1024 &tilecache=256
 * &adaptive=0 &ondemand=0 &cascades=1|4 &shadowdist=1000
 * &alt=delit:/data/mesh/tileset-delit.json &ai=ai:/data/mesh/tileset-delit-ai.json
 * &block=block:/data/detail/tileset-block.json &seedvr2=… &flux2=… &flux2berlin=… &splatsberlin=… &hybrid=… &hybridflux=… &hybridselect=… &hybridtrellis=…
 * &lod2=lod2:/data/lod2/tileset.json &lod2bias=1
 * &splats=splats:/data/splats/tileset-splats.json &heights=/data/splats/lod2-heights.json &splatbias=0.3
 * &trees=/data/trees/trees.json &analysis=/data/trees/lod2-heights-mesh.json
 */
export function readConfig(
  search: string = window.location.search,
  fallback: string = import.meta.env.VITE_DEFAULT_QUERY ?? "",
  touch: boolean = typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches,
): AppConfig {
  // Hosts that drop the query string (artifacts) get a query baked in at build time.
  const overrides = new URLSearchParams(search);
  // A new data source is a complete configuration; quality-only links keep baked data.
  const sourceKeys = [
    "tiles",
    "alt",
    "ai",
    "block",
    "seedvr2",
    "flux2",
    "flux2berlin",
    "splatsberlin",
    "hybrid",
    "hybridflux",
    "hybridselect",
    "hybridtrellis",
    "procedural",
    "preserved",
    "facades",
    "clean",
    "photo",
    "lod2",
    "splats",
    "heights",
    "trees",
    "treetiles",
    "sunhours",
    "analysis",
  ];
  const q = new URLSearchParams(sourceKeys.some((key) => overrides.has(key)) ? "" : fallback);
  overrides.forEach((value, key) => q.set(key, value));
  const quality: Quality =
    q.get("quality") === "ultra" ? "ultra" : q.get("quality") === "balanced" ? "balanced" : "auto";
  const ultra = quality === "ultra";
  const resolution = Number(q.get("resolution"));
  const tilesets = (q.get("tiles") ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean)
    .map((entry, i) => parseSource(entry, `tileset${i + 1}`));
  const alt = q.get("alt")?.trim();
  const ai = q.get("ai")?.trim();
  const block = q.get("block")?.trim();
  const seedvr2 = q.get("seedvr2")?.trim();
  const flux2 = q.get("flux2")?.trim();
  const flux2berlin = q.get("flux2berlin")?.trim();
  const splatsberlin = q.get("splatsberlin")?.trim();
  const hybrid = q.get("hybrid")?.trim();
  const hybridflux = q.get("hybridflux")?.trim();
  const hybridselect = q.get("hybridselect")?.trim();
  const hybridtrellis = q.get("hybridtrellis")?.trim();
  const lod2 = q.get("lod2")?.trim();
  const bias = Number(q.get("lod2bias"));
  const splats = q.get("splats")?.trim();
  const splatBias = Number(q.get("splatbias"));
  const tileCache = Number(q.get("tilecache"));
  const cascades: 1 | 4 = q.get("cascades") === "1" ? 1 : q.get("cascades") === "4" ? 4 : touch ? 1 : 4;
  return {
    quality,
    ultra,
    resolutionScale: resolution >= 0.5 && resolution <= 3 ? resolution : ultra ? 2 : 1,
    // A fixed resolution, Ultra and benchmark flights want the same picture in every frame.
    adaptive: q.get("adaptive") !== "0" && !ultra && !q.has("resolution") && q.get("autorun") !== "1",
    preserved: q.get("preserved") ? parseSource(q.get("preserved")!, "preserved") : null,
    facades: q.get("facades") ? parseSource(q.get("facades")!, "facades") : null,
    procedural: q.get("procedural") ? parseSource(q.get("procedural")!, "procedural") : null,
    clean: q.get("clean") ? parseSource(q.get("clean")!, "clean") : null,
    photo: q.get("photo") ? parseSource(q.get("photo")!, "photo") : null,
    tilesets,
    autorun: q.get("autorun") === "1",
    label: q.get("label") ?? "unlabelled",
    basemap: q.get("basemap") !== "0",
    focus: q.get("focus") === "1",
    shadows: q.get("shadows") !== "0",
    // Touch: one 2048 cascade uses the same GPU memory as four packed 1024 cascades, but the
    // casters are drawn once instead of four times (B-069).
    shadowMapSize: SHADOW_MAP_SIZES.includes(Number(q.get("shadowmap")))
      ? Number(q.get("shadowmap"))
      : touch && cascades === 4
        ? 1024
        : 2048,
    tileSse:
      Number(q.get("sse")) >= 1
        ? Number(q.get("sse"))
        : ultra
          ? 4
          : quality === "balanced"
            ? 12
            : touch
              ? 24
              : 16,
    renderOnDemand: q.get("ondemand") !== "0",
    shadowCascades: cascades,
    shadowDistance: Number(q.get("shadowdist")) >= 100 ? Number(q.get("shadowdist")) : touch ? 1000 : 2000,
    tileCacheMb:
      q.has("tilecache") && Number.isFinite(tileCache) && tileCache >= 32
        ? tileCache
        : ultra
          ? 1024
          : quality === "balanced"
            ? 512
            : touch
              ? 128
              : 512,
    alt: alt ? parseSource(alt, "alt") : null,
    ai: ai ? parseSource(ai, "ai") : null,
    block: block ? parseSource(block, "block") : null,
    seedvr2: seedvr2 ? parseSource(seedvr2, "seedvr2") : null,
    flux2: flux2 ? parseSource(flux2, "flux2") : null,
    flux2berlin: flux2berlin ? parseSource(flux2berlin, "flux2berlin") : null,
    splatsberlin: splatsberlin ? parseSource(splatsberlin, "splatsberlin") : null,
    hybrid: hybrid ? parseSource(hybrid, "hybrid") : null,
    hybridflux: hybridflux ? parseSource(hybridflux, "hybridflux") : null,
    hybridselect: hybridselect ? parseSource(hybridselect, "hybridselect") : null,
    hybridtrellis: hybridtrellis ? parseSource(hybridtrellis, "hybridtrellis") : null,
    lod2: lod2 ? parseSource(lod2, "lod2") : null,
    lod2Bias: q.has("lod2bias") && Number.isFinite(bias) && bias >= 0 ? bias : 1,
    splats: splats ? parseSource(splats, "splats") : null,
    heights: q.get("heights")?.trim() || null,
    splatBias: q.has("splatbias") && Number.isFinite(splatBias) && splatBias >= 0 ? splatBias : 0.3,
    trees: q.get("trees")?.trim() || null,
    sunHours: q.get("sunhours")?.trim() || null,
    treeTiles: q.get("treetiles")?.trim() ? parseSource(q.get("treetiles")!.trim(), "treetiles") : null,
    analysis: q.get("analysis")?.trim() || null,
  };
}
