/**
 * Shadows on Gaussian splats from a LoD2 roof height map (B-053, D-029).
 *
 * CesiumJS draws splats in their own pass without a shadow map. LoD2 roofs form
 * a height field (no overhangs), so for one sun direction a single sweep over the
 * grid gives, per cell, the height below which a point lies in shadow:
 *
 *   S(p) = max over t > 0 of  H(p + t·d) − t·tan(elevation)
 *
 * computed recursively from the cell one step towards the sun. The shader then
 * only compares a splat's height with S at its cell. Pure functions, no WebGL.
 */

export interface HeightGrid {
  /** South-west corner of the grid in the splat tileset's local ENU frame, metres. */
  origin: [number, number];
  cell: number;
  width: number;
  height: number;
  /** Roof heights in metres (local up), row 0 = south; NaN where no roof. */
  heights: Float32Array;
}

/** JSON written by `bl-lod2-heightmap`. */
export interface HeightGridDoc {
  schema: string;
  origin: [number, number];
  cell: number;
  width: number;
  height: number;
  scale: number;
  offset: number;
  data: string;
}

export function decodeHeightGrid(doc: HeightGridDoc): HeightGrid {
  if (doc.schema !== "berlin-lab/heightmap@1") throw new Error(`unknown height map schema ${doc.schema}`);
  const bin = atob(doc.data);
  const n = doc.width * doc.height;
  if (bin.length !== n * 2) throw new Error("height map size does not match width × height");
  const heights = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const q = bin.charCodeAt(2 * i) | (bin.charCodeAt(2 * i + 1) << 8);
    heights[i] = q === 0 ? NaN : q * doc.scale + doc.offset;
  }
  return { origin: doc.origin, cell: doc.cell, width: doc.width, height: doc.height, heights };
}

export interface ShadowHeights {
  /** Height below which a point is in shadow, metres; `floor` where nothing casts. */
  values: Float32Array;
  floor: number;
}

/**
 * One sweep against the sun. Azimuth in degrees clockwise from north,
 * elevation in degrees; at or below the horizon everything is in shadow.
 */
export function shadowHeights(grid: HeightGrid, azimuthDeg: number, elevationDeg: number): ShadowHeights {
  const { width: w, height: h, cell, heights } = grid;
  let minH = Infinity;
  for (const v of heights) if (v < minH) minH = v;
  const floor = (Number.isFinite(minH) ? minH : 0) - 50;
  const values = new Float32Array(w * h);
  if (elevationDeg <= 0) return { values: values.fill(1e4), floor };

  const az = (azimuthDeg * Math.PI) / 180;
  const dx = Math.sin(az); // towards the sun, east
  const dy = Math.cos(az); // towards the sun, north
  const tanE = Math.tan((elevationDeg * Math.PI) / 180);
  const alongX = Math.abs(dx) >= Math.abs(dy);
  // One full cell along the dominant axis, a fraction along the other.
  const major = alongX ? dx : dy;
  const minor = (alongX ? dy : dx) / Math.abs(major);
  const step = Math.sign(major);
  const drop = cell * Math.sqrt(1 + minor * minor) * tanE;

  const n = alongX ? w : h; // lines along the dominant axis
  const m = alongX ? h : w; // cells per line
  const idx = alongX ? (line: number, k: number) => k * w + line : (line: number, k: number) => line * w + k;
  const upstream = (line: number, k: number) => {
    const i = idx(line, k);
    const hv = heights[i];
    const s = values[i];
    return Number.isNaN(hv) ? s : Math.max(hv, s);
  };

  const first = step > 0 ? n - 1 : 0;
  for (let k = 0; k < m; k++) values[idx(first, k)] = floor;
  for (let t = 1; t < n; t++) {
    const line = step > 0 ? n - 1 - t : t;
    const up = line + step;
    for (let k = 0; k < m; k++) {
      const pos = k + minor;
      const k0 = Math.floor(pos);
      const f = pos - k0;
      const a = k0 >= 0 && k0 < m ? upstream(up, k0) : floor;
      const b = k0 + 1 >= 0 && k0 + 1 < m ? upstream(up, k0 + 1) : floor;
      values[idx(line, k)] = Math.max(floor, a + (b - a) * f - drop);
    }
  }
  return { values, floor };
}

/**
 * Pack shadow heights as centimetres above `floor` into the red and green bytes
 * of an RGBA8 texture: 8-bit textures read back exactly on every GPU, also
 * through a lowp sampler on iOS. Row 0 is the south edge, as WebGL expects.
 */
export function packShadowTexture(s: ShadowHeights): Uint8Array {
  const out = new Uint8Array(s.values.length * 4);
  for (let i = 0; i < s.values.length; i++) {
    const q = Math.min(65535, Math.max(0, Math.round((s.values[i] - s.floor) * 100)));
    out[4 * i] = q >> 8;
    out[4 * i + 1] = q & 255;
    out[4 * i + 3] = 255;
  }
  return out;
}
