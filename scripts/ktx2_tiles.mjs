/* global process, console, performance */
// Re-encode the textures of glTF/GLB tiles as KTX2 (Basis Universal, B-070, D-042).
// JPEG and PNG land on the GPU as uncompressed RGBA (4 bytes per pixel plus mipmaps);
// KTX2 is transcoded in the browser to a GPU format (BC7/ASTC/ETC) and stays compressed there.
//
// Usage (from the repo root):
//   node scripts/ktx2_tiles.mjs <in.glb|in-dir> <out.glb|out-dir> [--mode mixed|etc1s|uastc] [--quality N] [--rdo Q] [--shard I/N] [--resume]
// mixed (default): finest texture level UASTC, coarser levels ETC1S.
// A directory is walked recursively; every .glb is converted, every other file is copied,
// so a whole tileset (tileset.json plus content) can be converted into a new folder.
// Prints one JSON line per GLB and a summary; geometry (meshopt) is kept as it is.
import { mkdir, readdir, copyFile, rename, stat } from "node:fs/promises";
import { dirname, join, relative } from "node:path";
import { NodeIO } from "@gltf-transform/core";
import { ALL_EXTENSIONS } from "@gltf-transform/extensions";
import { MeshoptDecoder, MeshoptEncoder } from "meshoptimizer";
import { ktx2 } from "ktx2-encoder/gltf-transform";
import sharp from "sharp";

const args = process.argv.slice(2);
const opt = (name, fallback) => {
  const i = args.indexOf(`--${name}`);
  if (i < 0) return fallback;
  const v = args[i + 1];
  args.splice(i, 2);
  return v;
};
const mode = opt("mode", "mixed");
const qualityArg = opt("quality", null);
// UASTC only: rate-distortion optimisation trades a little quality for a much better zstd ratio (0 = off).
const rdo = Number(opt("rdo", "0"));
// Several processes share one directory: --shard 0/4 … 3/4. --resume skips finished files.
const [shard, shards] = opt("shard", "0/1").split("/").map(Number);
const resume = args.includes("--resume");
if (resume) args.splice(args.indexOf("--resume"), 1);
const [input, output] = args;
if (!input || !output || !["mixed", "etc1s", "uastc"].includes(mode)) {
  console.error(
    "usage: node scripts/ktx2_tiles.mjs <in> <out> [--mode mixed|etc1s|uastc] [--quality N] [--rdo Q] [--shard I/N] [--resume]",
  );
  process.exit(2);
}

const imageDecoder = async (buffer) => {
  const { data, info } = await sharp(buffer).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  return { data: new Uint8Array(data), width: info.width, height: info.height };
};

const encodeOptions = (codec) =>
  codec === "etc1s"
    ? { isUASTC: false, qualityLevel: Number(qualityArg ?? 200), compressionLevel: 2 }
    : {
        isUASTC: true,
        uastcLDRQualityLevel: Number(qualityArg ?? 2),
        needSupercompression: true,
        ...(rdo > 0 ? { enableRDO: true, rdoQualityLevel: rdo } : {}),
      };

/**
 * Codec for one GLB. mixed (D-042, Caspar 2026-12-13): the finest texture level of a tile
 * (highest L<k> folder next to it) gets UASTC, which looks like the JPEG up close; coarser
 * levels get ETC1S, same size as the JPEG, whose softness does not show from further away.
 */
const finestCache = new Map();
async function codecFor(file) {
  if (mode !== "mixed") return mode;
  const m = file.match(/^(.*)[\\/]L(\d+)[\\/][^\\/]+\.glb$/);
  if (!m) return "uastc"; // a tile without levels is seen up close as well
  const [, levelsDir, level] = m;
  if (!finestCache.has(levelsDir)) {
    const levels = (await readdir(levelsDir)).map((d) => d.match(/^L(\d+)$/)?.[1]).filter(Boolean);
    finestCache.set(levelsDir, Math.max(...levels.map(Number)));
  }
  return Number(level) === finestCache.get(levelsDir) ? "uastc" : "etc1s";
}

await MeshoptDecoder.ready;
await MeshoptEncoder.ready;
const io = new NodeIO()
  .registerExtensions(ALL_EXTENSIONS)
  .registerDependencies({ "meshopt.decoder": MeshoptDecoder, "meshopt.encoder": MeshoptEncoder });

/** GPU bytes of the base colour textures: RGBA8 with a full mip chain, or about 1 byte/px for KTX2 (BC7/ASTC 4x4). */
function gpuBytes(doc) {
  let sum = 0;
  for (const t of doc.getRoot().listTextures()) {
    const size = t.getSize();
    if (!size) continue;
    const px = size[0] * size[1] * (4 / 3);
    sum += t.getMimeType() === "image/ktx2" ? px : px * 4;
  }
  return sum;
}

async function convert(src, dst) {
  const t0 = performance.now();
  const codec = await codecFor(src);
  const before = (await stat(src)).size;
  const doc = await io.read(src);
  const gpuBefore = gpuBytes(doc);
  await doc.transform(
    ktx2({
      ...encodeOptions(codec),
      generateMipmap: true,
      isPerceptual: true,
      isSetKTX2SRGBTransferFunc: true,
      isKTX2File: true,
      imageDecoder,
    }),
  );
  // The WASM encoder refuses images above ~12 Mpix (4096x4096 is too big) and the transform
  // then keeps the original; report those so a run does not look complete when it is not.
  const skipped = doc
    .getRoot()
    .listTextures()
    .filter((t) => t.getMimeType() !== "image/ktx2")
    .map((t) => t.getSize()?.join("x") ?? "?");
  await mkdir(dirname(dst), { recursive: true });
  // Renamed at the end, so a stopped run leaves no half file for --resume to trust.
  const part = dst.replace(/\.glb$/, `.part${process.pid}.glb`);
  await io.write(part, doc);
  await rename(part, dst);
  const after = (await stat(dst)).size;
  return {
    file: src,
    codec,
    bytes_before: before,
    bytes_after: after,
    gpu_mb_before: +(gpuBefore / 2 ** 20).toFixed(1),
    gpu_mb_after: +(gpuBytes(doc) / 2 ** 20).toFixed(1),
    seconds: +((performance.now() - t0) / 1000).toFixed(1),
    skipped,
  };
}

async function* walk(dir) {
  for (const e of await readdir(dir, { withFileTypes: true })) {
    const p = join(dir, e.name);
    if (e.isDirectory()) yield* walk(p);
    else yield p;
  }
}

const results = [];
if ((await stat(input)).isDirectory()) {
  const files = [];
  for await (const file of walk(input)) files.push(file);
  files.sort();
  let count = 0;
  for (const file of files) {
    const dst = join(output, relative(input, file));
    if (file.endsWith(".glb")) {
      if (count++ % shards !== shard) continue;
      if (resume && (await stat(dst).catch(() => null))) continue;
      const r = await convert(file, dst);
      results.push(r);
      console.log(JSON.stringify(r));
    } else {
      await mkdir(dirname(dst), { recursive: true });
      await copyFile(file, dst);
    }
  }
} else {
  const r = await convert(input, output);
  results.push(r);
  console.log(JSON.stringify(r));
}

const total = (k) => results.reduce((s, r) => s + r[k], 0);
console.log(
  JSON.stringify({
    summary: true,
    mode,
    quality: qualityArg ?? "default (ETC1S 200, UASTC 2)",
    rdo,
    files: results.length,
    skipped_textures: results.reduce((s, r) => s + r.skipped.length, 0),
    mb_before: +(total("bytes_before") / 1e6).toFixed(1),
    mb_after: +(total("bytes_after") / 1e6).toFixed(1),
    gpu_mb_before: +total("gpu_mb_before").toFixed(1),
    gpu_mb_after: +total("gpu_mb_after").toFixed(1),
    seconds: +total("seconds").toFixed(1),
  }),
);
