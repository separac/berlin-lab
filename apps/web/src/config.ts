/** Runtime configuration from URL parameters, so the same build serves dev, devices and benchmarks. */
export interface TilesetSource {
  label: string;
  url: string;
}

export interface AppConfig {
  tilesets: TilesetSource[];
  /** Run the reference flight automatically after start (devices without Playwright). */
  autorun: boolean;
  /** Free label stored in the benchmark result, e.g. "iphone16pro-safari". */
  label: string;
  /** Show the OpenStreetMap base layer (needs network). */
  basemap: boolean;
  /** Point the camera at the first tileset once it is loaded instead of the Museumsinsel default. */
  focus: boolean;
}

/**
 * ?tiles=mesh:/data/mesh/tileset.json,lod2:/data/lod2/tileset.json
 * &autorun=1 &label=iphone16pro &basemap=0 &focus=1
 */
export function readConfig(
  search: string = window.location.search,
  fallback: string = import.meta.env.VITE_DEFAULT_QUERY ?? "",
): AppConfig {
  // Hosts that drop the query string (artifacts) get a query baked in at build time.
  const q = new URLSearchParams(search || fallback);
  const tilesets = (q.get("tiles") ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean)
    .map((entry, i) => {
      const idx = entry.indexOf(":");
      const hasLabel = idx > 0 && !entry.slice(0, idx).includes("/") && !/^https?$/.test(entry.slice(0, idx));
      return hasLabel
        ? { label: entry.slice(0, idx), url: entry.slice(idx + 1) }
        : { label: `tileset${i + 1}`, url: entry };
    });
  return {
    tilesets,
    autorun: q.get("autorun") === "1",
    label: q.get("label") ?? "unlabelled",
    basemap: q.get("basemap") !== "0",
    focus: q.get("focus") === "1",
  };
}
