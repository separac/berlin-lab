/**
 * Sun hours as a tile pyramid (bl-sunhours-tiles, B-044). The shader reads one texture, so the
 * viewer keeps a window of N x N tiles around the camera's target, at the level whose cells
 * suit the distance. Everything here is independent of the renderer.
 */

export interface SunHoursIndex {
  schema: "berlin-lab/sunhours-tiles@1";
  /** Cells per tile edge. */
  size: number;
  scale: number;
  /** Byte that marks a cell without data. */
  no_data: number;
  /** Template with {level}, {col} and {row}. */
  url: string;
  /** Per level: cell size and "col_row" -> affine ECEF -> (E - tile west, N - tile south, H), row by row. */
  levels: { cell: number; tiles: Record<string, number[]> }[];
}

export const BLOCKS = 4;
export const CHANNELS = 3;

export interface TileWindow {
  level: number;
  /** South-west tile of the window. */
  col: number;
  row: number;
}

/** Coarser cells further away: about one cell per 1/600 of the distance, so the window fills the view. */
export function levelFor(index: SunHoursIndex, distanceM: number): number {
  const finest = index.levels[0].cell;
  const level = Math.ceil(Math.log2(Math.max(distanceM, 1) / 600 / finest));
  return Math.min(Math.max(level, 0), index.levels.length - 1);
}

/** Map position (E, N) of an ECEF point, from the fit of the nearest known tile. */
export function mapPosition(index: SunHoursIndex, ecef: [number, number, number]): [number, number] | null {
  const { cell, tiles } = index.levels[0];
  const m = index.size * cell;
  let best: [number, number] | null = null;
  let bestD = Infinity;
  for (const [key, f] of Object.entries(tiles)) {
    const e = f[0] * ecef[0] + f[1] * ecef[1] + f[2] * ecef[2] + f[3];
    const n = f[4] * ecef[0] + f[5] * ecef[1] + f[6] * ecef[2] + f[7];
    const d = Math.hypot(e - m / 2, n - m / 2);
    if (d < bestD) {
      const [c, r] = key.split("_").map(Number);
      bestD = d;
      best = [c * m + e, r * m + n];
    }
  }
  return best;
}

/** The n x n tiles whose middle lies closest to the position. */
export function windowAt(
  index: SunHoursIndex,
  [e, n]: [number, number],
  level: number,
  count: number,
): TileWindow {
  const m = index.size * index.levels[level].cell;
  return {
    level,
    col: Math.round(e / m - count / 2),
    row: Math.round(n / m - count / 2),
  };
}

export const sameWindow = (a: TileWindow | null, b: TileWindow | null): boolean =>
  a !== null && b !== null && a.level === b.level && a.col === b.col && a.row === b.row;

/** Keys of the window's tiles that exist, with their place in it. */
export function tilesOf(
  index: SunHoursIndex,
  w: TileWindow,
  count: number,
): { key: string; dc: number; dr: number }[] {
  const have = index.levels[w.level].tiles;
  const out: { key: string; dc: number; dr: number }[] = [];
  for (let dr = 0; dr < count; dr++)
    for (let dc = 0; dc < count; dc++) {
      const key = `${w.col + dc}_${w.row + dr}`;
      if (key in have) out.push({ key, dc, dr });
    }
  return out;
}

export function tileUrl(index: SunHoursIndex, level: number, key: string): string {
  const [col, row] = key.split("_");
  return index.url.replace("{level}", String(level)).replace("{col}", col).replace("{row}", row);
}

/** Affine ECEF -> metres from the window's south-west corner; from its most central tile. */
export function windowFit(index: SunHoursIndex, w: TileWindow, count: number): number[] | null {
  const tiles = tilesOf(index, w, count);
  if (!tiles.length) return null;
  const mid = (count - 1) / 2;
  const off = (t: { dc: number; dr: number }) => Math.hypot(t.dc - mid, t.dr - mid);
  const t = tiles.reduce((a, b) => (off(b) < off(a) ? b : a));
  const m = index.size * index.levels[w.level].cell;
  const f = [...index.levels[w.level].tiles[t.key]];
  f[3] += t.dc * m;
  f[7] += t.dr * m;
  return f;
}

/**
 * Copy one decoded tile (RGBA from a canvas) into the window's texture. Both hold four blocks of
 * rows, north up, so a tile lands once per block.
 */
export function placeTile(
  target: Uint8Array,
  tile: Uint8ClampedArray | Uint8Array,
  size: number,
  count: number,
  dc: number,
  dr: number,
): void {
  const width = size * count;
  for (let b = 0; b < BLOCKS; b++) {
    const top = b * width + (count - 1 - dr) * size;
    for (let y = 0; y < size; y++) {
      const from = (b * size + y) * size * 4;
      target.set(tile.subarray(from, from + size * 4), ((top + y) * width + dc * size) * 4);
    }
  }
}
