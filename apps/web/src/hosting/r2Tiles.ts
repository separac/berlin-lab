/**
 * Serving tiles from an R2 bucket through a Cloudflare Pages Function (B-010, D-040).
 * Viewer and tiles share one origin and one login; /tiles/<key> maps to <key> in the bucket.
 * Kept free of Workers types so vitest and tsc can check it like the rest of the app.
 */

export interface R2ObjectLike {
  body: ReadableStream;
  size: number;
  httpEtag: string;
}

export type R2RangeLike = { offset: number; length?: number } | { suffix: number };

export interface R2BucketLike {
  get(key: string, options?: { range?: R2RangeLike }): Promise<R2ObjectLike | null>;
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

/** Tiles are rebuilt under new paths, so a day of browser caching is safe. */
export const CACHE_CONTROL = "public, max-age=86400";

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
  const obj = await bucket.get(key, range ? { range } : undefined);
  if (!obj) return new Response("not found", { status: 404 });
  const headers = new Headers({
    "content-type": contentType(key),
    "cache-control": CACHE_CONTROL,
    etag: obj.httpEtag,
    "accept-ranges": "bytes",
  });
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
