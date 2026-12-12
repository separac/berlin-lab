/**
 * Serving tiles from an R2 bucket through a Cloudflare Pages Function (B-010, D-040).
 * Viewer and tiles share one origin and one login; /tiles/<key> maps to <key> in the bucket.
 * Kept free of Workers types so vitest and tsc can check it like the rest of the app.
 */

export interface R2ObjectLike {
  /** Missing when an onlyIf condition failed (the client already has this version). */
  body?: ReadableStream;
  size: number;
  httpEtag: string;
}

export type R2RangeLike = { offset: number; length?: number } | { suffix: number };

export interface R2BucketLike {
  get(key: string, options?: { range?: R2RangeLike; onlyIf?: Headers }): Promise<R2ObjectLike | null>;
}

const TYPES: Record<string, string> = {
  json: "application/json",
  glb: "model/gltf-binary",
  gltf: "model/gltf+json",
  bin: "application/octet-stream",
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  webp: "image/webp",
  ktx2: "image/ktx2",
  spz: "application/octet-stream",
};

/**
 * Tile content is rebuilt under new paths (a new run gets a new prefix), so browsers may keep it
 * for 30 days and a second visit loads from the cache. The tileset JSON files are the entry
 * points and stay short, so a re-pointed tileset shows up within minutes. After expiry the
 * ETag turns a re-request into a 304 without body.
 */
export const CACHE_CONTROL = "public, max-age=2592000";
export const CACHE_CONTROL_TILESET = "public, max-age=300";

export function cacheControl(key: string): string {
  return /(^|\/)tileset[^/]*\.json$/.test(key) ? CACHE_CONTROL_TILESET : CACHE_CONTROL;
}

export function contentType(key: string): string {
  const ext = key.slice(key.lastIndexOf(".") + 1).toLowerCase();
  return TYPES[ext] ?? "application/octet-stream";
}

/** Bucket key for a request path below /tiles/, or null when the path is unsafe or empty. */
export function tileKey(path: string): string | null {
  let key: string;
  try {
    key = decodeURIComponent(path);
  } catch {
    return null;
  }
  if (!key || key.startsWith("/") || key.endsWith("/") || key.includes("\\")) return null;
  if (key.split("/").some((part) => part === "" || part === "." || part === "..")) return null;
  return key;
}

/** One "bytes=" range as R2 understands it; anything else (several ranges, garbage) is ignored. */
export function parseRange(header: string | null): R2RangeLike | null {
  const m = header?.match(/^bytes=(\d*)-(\d*)$/);
  if (!m || (m[1] === "" && m[2] === "")) return null;
  if (m[1] === "") return { suffix: Number(m[2]) };
  const offset = Number(m[1]);
  if (m[2] === "") return { offset };
  const end = Number(m[2]);
  return end < offset ? null : { offset, length: end - offset + 1 };
}

function rangeBounds(range: R2RangeLike, size: number): [number, number] {
  if ("suffix" in range) return [Math.max(0, size - range.suffix), size - 1];
  const end = range.length === undefined ? size - 1 : Math.min(size - 1, range.offset + range.length - 1);
  return [range.offset, end];
}

export async function serveTile(request: Request, bucket: R2BucketLike, path: string): Promise<Response> {
  const key = tileKey(path);
  if (!key) return new Response("bad tile path", { status: 400 });
  const range = parseRange(request.headers.get("range"));
  const conditional = !range && request.headers.has("if-none-match");
  const obj = await bucket.get(
    key,
    range ? { range } : conditional ? { onlyIf: request.headers } : undefined,
  );
  if (!obj) return new Response("not found", { status: 404 });
  const headers = new Headers({
    "content-type": contentType(key),
    "cache-control": cacheControl(key),
    etag: obj.httpEtag,
    "accept-ranges": "bytes",
  });
  if (!obj.body) return new Response(null, { status: 304, headers });
  if (!range) {
    headers.set("content-length", String(obj.size));
    return new Response(obj.body, { status: 200, headers });
  }
  const [start, end] = rangeBounds(range, obj.size);
  if (start >= obj.size) {
    return new Response(null, { status: 416, headers: { "content-range": `bytes */${obj.size}` } });
  }
  headers.set("content-range", `bytes ${start}-${end}/${obj.size}`);
  headers.set("content-length", String(end - start + 1));
  return new Response(obj.body, { status: 206, headers });
}
