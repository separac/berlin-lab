/* global process, console, performance */
// Shared overview tiles above a batch of photomesh tiles (B-071, D-042).
//
// Seen from above, Cesium has to fetch the coarsest level of every tile one by one
// (inner city: 207 tiles, 269 MB). This step merges the coarsest level of each block of
// N x N tiles into one GLB with thinned geometry, textured from above with the TrueDOP
// orthophoto (one material, one draw call), and puts one more level over all blocks. The new root tileset refines from the overview to the blocks and
// from a block to the existing per-tile tilesets (external tilesets, left untouched).
//
// Usage (from the repo root):
//   node scripts/hlod_overview.mjs <batch-dir> [--name tileset-delit] [--group 4]
//        [--block-tris 15000] [--texture 1024] [--top-tris 2000] [--top-texture 2048] [--out tileset-overview]
// Reads <batch-dir>/<tile>/<name>.json (root content = coarsest level), writes
// <batch-dir>/overview/*.glb, <batch-dir>/<out>.json and <batch-dir>/overview-manifest.json.
import { mkdir, readdir, readFile, stat, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { Document, NodeIO } from "@gltf-transform/core";
import { ALL_EXTENSIONS } from "@gltf-transform/extensions";
import {
  clearNodeTransform,
  compactPrimitive,
  dequantize,
  flatten,
  join as joinMeshes,
  meshopt,
  mergeDocuments,
  prune,
  simplify,
  weld,
} from "@gltf-transform/functions";
import { MeshoptDecoder, MeshoptEncoder, MeshoptSimplifier } from "meshoptimizer";

const args = process.argv.slice(2);
const opt = (name, fallback) => {
  const i = args.indexOf(`--${name}`);
  if (i < 0) return fallback;
  const v = args[i + 1];
  args.splice(i, 2);
  return v;
};
const name = opt("name", "tileset-delit");
const group = Number(opt("group", "4"));
// Target triangles per input tile in a block and in the top level (independent of how fine the input is).
const blockTris = Number(opt("block-tris", "15000"));
const textureSize = Number(opt("texture", "1024"));
const topTris = Number(opt("top-tris", "2000"));
const topTexture = Number(opt("top-texture", "2048"));
const outName = opt("out", "tileset-overview");
const [dir] = args;
if (!dir) {
  console.error(
    "usage: node scripts/hlod_overview.mjs <batch-dir> [--group 4] [--block-tris 15000] [--texture 1024]",
  );
  process.exit(2);
}

await Promise.all([MeshoptDecoder.ready, MeshoptEncoder.ready, MeshoptSimplifier.ready]);
const io = new NodeIO()
  .registerExtensions(ALL_EXTENSIONS)
  .registerDependencies({ "meshopt.decoder": MeshoptDecoder, "meshopt.encoder": MeshoptEncoder });

// --- small 4x4 matrix helpers (column-major, as in glTF and 3D Tiles) ---
const mul = (a, b) => {
  const o = new Array(16).fill(0);
  for (let c = 0; c < 4; c++)
    for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k];
  return o;
};
const apply = (m, p) => [0, 1, 2].map((r) => m[r] * p[0] + m[4 + r] * p[1] + m[8 + r] * p[2] + m[12 + r]);
/** Inverse of a rigid transform (rotation plus translation). */
const invRigid = (m) => {
  const o = [m[0], m[4], m[8], 0, m[1], m[5], m[9], 0, m[2], m[6], m[10], 0, 0, 0, 0, 1];
  const t = apply(o, [m[12], m[13], m[14]]);
  o[12] = -t[0];
  o[13] = -t[1];
  o[14] = -t[2];
  return o;
};
/** East-north-up frame at an ECEF point (WGS84 sphere normal is close enough for a frame). */
const enuAt = (p) => {
  const lon = Math.atan2(p[1], p[0]);
  const lat = Math.atan2(p[2], Math.hypot(p[0], p[1]));
  const e = [-Math.sin(lon), Math.cos(lon), 0];
  const n = [-Math.sin(lat) * Math.cos(lon), -Math.sin(lat) * Math.sin(lon), Math.cos(lat)];
  const u = [Math.cos(lat) * Math.cos(lon), Math.cos(lat) * Math.sin(lon), Math.sin(lat)];
  return [...e, 0, ...n, 0, ...u, 0, p[0], p[1], p[2], 1];
};
// Cesium turns glTF content from Y-up to Z-up before applying the tile transform.
const Y_UP_TO_Z_UP = [1, 0, 0, 0, 0, 0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1];
const Z_UP_TO_Y_UP = [1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1];
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

// --- read the per-tile tilesets ---
const tiles = [];
for (const e of await readdir(dir, { withFileTypes: true })) {
  if (!e.isDirectory()) continue;
  const path = join(dir, e.name, `${name}.json`);
  let doc;
  try {
    doc = JSON.parse(await readFile(path, "utf8"));
  } catch {
    continue;
  }
  const root = doc.root;
  if (!root.content?.uri || !root.boundingVolume?.box) continue;
  const transform = root.transform ?? [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  const box = root.boundingVolume.box;
  const axes = [box.slice(3, 6), box.slice(6, 9), box.slice(9, 12)].map((v) => Math.hypot(...v));
  tiles.push({
    id: e.name,
    transform,
    centre: apply(transform, box.slice(0, 3)),
    radius: Math.hypot(...axes),
    edge: 2 * Math.max(axes[0], axes[1]),
    // Error of the tile's coarsest level: what is lost when only this tile's root shows.
    geometricError: root.geometricError ?? doc.geometricError,
    coarse: join(dir, e.name, root.content.uri),
  });
}
if (tiles.length === 0) throw new Error(`no ${name}.json with root content below ${dir}`);
tiles.sort((a, b) => a.id.localeCompare(b.id));

// Grid in a local east-north frame at the mean centre; cell = group x the median tile spacing.
const mean = [0, 1, 2].map((i) => tiles.reduce((s, t) => s + t.centre[i], 0) / tiles.length);
const frame = enuAt(mean);
const toLocal = invRigid(frame);
for (const t of tiles) t.local = apply(toLocal, t.centre);
const xs = tiles.map((t) => t.local[0]);
const ys = tiles.map((t) => t.local[1]);
const edge = tiles.map((t) => t.edge).sort((a, b) => a - b)[Math.floor(tiles.length / 2)];
const cell = group * edge;
const [x0, y0] = [Math.min(...xs) - edge / 2, Math.min(...ys) - edge / 2];
const blocks = new Map();
for (const t of tiles) {
  const key = `${Math.floor((t.local[0] - x0) / cell)}_${Math.floor((t.local[1] - y0) / cell)}`;
  if (!blocks.has(key)) blocks.set(key, []);
  blocks.get(key).push(t);
}

// --- ECEF -> ETRS89 / UTM 33N (EPSG:25833), for texture coordinates on the orthophoto ---
const A = 6378137.0;
const F = 1 / 298.257222101; // GRS80
const E2 = F * (2 - F);
function ecefToLatLon([x, y, z]) {
  const lon = Math.atan2(y, x);
  const p = Math.hypot(x, y);
  let lat = Math.atan2(z, p * (1 - E2));
  for (let i = 0; i < 5; i++) {
    const n = A / Math.sqrt(1 - E2 * Math.sin(lat) ** 2);
    const h = p / Math.cos(lat) - n;
    lat = Math.atan2(z, p * (1 - (E2 * n) / (n + h)));
  }
  return [lat, lon];
}
/** Transverse Mercator (Krüger series, mm accuracy), zone 33: central meridian 15 degrees. */
function utm33([lat, lon]) {
  const n = F / (2 - F);
  const a1 = (A / (1 + n)) * (1 + n ** 2 / 4 + n ** 4 / 64);
  const al = [
    n / 2 - (2 / 3) * n ** 2 + (5 / 16) * n ** 3,
    (13 / 48) * n ** 2 - (3 / 5) * n ** 3,
    (61 / 240) * n ** 3,
  ];
  const dl = lon - (15 * Math.PI) / 180;
  const e = Math.sqrt(E2);
  const t = Math.sinh(Math.atanh(Math.sin(lat)) - e * Math.atanh(e * Math.sin(lat)));
  const xi = Math.atan2(t, Math.cos(dl));
  const eta = Math.atanh(Math.sin(dl) / Math.sqrt(1 + t * t));
  let E = eta;
  let N = xi;
  for (let j = 1; j <= 3; j++) {
    E += al[j - 1] * Math.cos(2 * j * xi) * Math.sinh(2 * j * eta);
    N += al[j - 1] * Math.sin(2 * j * xi) * Math.cosh(2 * j * eta);
  }
  return [500000 + 0.9996 * a1 * E, 0.9996 * a1 * N];
}

/** TrueDOP 2025 (Berlin orthophoto, WMS) for a UTM box, via the pipeline's fetch_ortho. */
function fetchOrtho(bbox, w, h) {
  const py = `import io,sys; from PIL import Image; from berlin_lab_pipeline.hybrid import fetch_ortho, WMS_LAYERS
img = fetch_ortho(WMS_LAYERS["rgb"], tuple(map(float, sys.argv[1:5])), int(sys.argv[5]), int(sys.argv[6]))
b = io.BytesIO(); Image.fromarray(img).save(b, "JPEG", quality=85); sys.stdout.buffer.write(b.getvalue())`;
  const r = spawnSync("python3", ["-c", py, ...bbox.map((v) => v.toFixed(2)), String(w), String(h)], {
    maxBuffer: 256 * 2 ** 20,
  });
  if (r.status !== 0) throw new Error(`orthophoto fetch failed: ${r.stderr}`);
  return new Uint8Array(r.stdout);
}

/**
 * Second pass when the simplifier stops early (it keeps borders and odd topology):
 * the sloppy simplifier clusters vertices regardless of topology. Safe here because the
 * texture coordinates are computed afterwards from the orthophoto, not carried along.
 */
function sloppy(doc, targetTris) {
  for (const mesh of doc.getRoot().listMeshes()) {
    for (const prim of mesh.listPrimitives()) {
      const idx = prim.getIndices();
      const pos = prim.getAttribute("POSITION");
      const target = Math.max(3, Math.floor(targetTris) * 3);
      if (!idx || !pos || idx.getCount() <= target * 1.3) continue;
      const [out] = MeshoptSimplifier.simplifySloppy(
        new Uint32Array(idx.getArray()),
        new Float32Array(pos.getArray()),
        3,
        null,
        target,
        1,
      );
      idx.setArray(out);
    }
  }
}

/**
 * Merge the coarse levels of some tiles into one mesh placed in the frame `at`, thin it to
 * `trisPerTile` triangles per tile and texture it with the orthophoto from above
 * (`texturePx` pixels along the longer side). Photomesh atlases cannot be merged or thinned
 * without smearing (tiny UV islands), and from overview distance the roofs dominate.
 */
async function mergeTiles(list, at, trisPerTile, texturePx) {
  const target = new Document();
  target.createBuffer();
  const atInv = invRigid(at);
  for (const t of list) {
    const src = await io.read(t.coarse);
    await src.transform(dequantize());
    const scene = src.getRoot().listScenes()[0];
    const sceneRoots = [...scene.listChildren()];
    // world = at * R * holder * content must equal tile.transform * R * content.
    const holder = src
      .createNode(t.id)
      .setMatrix(mul(Z_UP_TO_Y_UP, mul(atInv, mul(t.transform, Y_UP_TO_Z_UP))));
    for (const n of sceneRoots) {
      scene.removeChild(n);
      holder.addChild(n);
    }
    scene.addChild(holder);
    mergeDocuments(target, src);
  }
  const root = target.getRoot();
  const scenes = root.listScenes();
  for (const s of scenes.slice(1)) {
    for (const n of s.listChildren()) scenes[0].addChild(n);
    s.dispose();
  }
  root.setDefaultScene(scenes[0]);
  const buffer = root.listBuffers()[0];
  for (const b of root.listBuffers().slice(1)) b.dispose();
  for (const a of root.listAccessors()) a.setBuffer(buffer);
  await target.transform(flatten());
  for (const node of root.listNodes()) if (node.getMesh()) clearNodeTransform(node);
  // Drop the photomesh atlases: one material, positions only, then weld across the old seams.
  const material = target.createMaterial("ortho").setRoughnessFactor(0.9).setMetallicFactor(0);
  for (const m of root.listMeshes())
    for (const p of m.listPrimitives()) {
      for (const sem of p.listSemantics()) if (sem !== "POSITION") p.setAttribute(sem, null);
      p.setMaterial(material);
    }
  await target.transform(prune(), joinMeshes({ keepNamed: false }), weld());
  await target.transform(simplify({ simplifier: MeshoptSimplifier, ratio: 1, error: 1, lockBorder: false }));
  let tris = 0;
  for (const m of root.listMeshes())
    for (const p of m.listPrimitives()) tris += (p.getIndices()?.getCount() ?? 0) / 3;
  const want = trisPerTile * list.length;
  if (tris > want) {
    await target.transform(
      simplify({ simplifier: MeshoptSimplifier, ratio: want / tris, error: 0.02, lockBorder: false }),
    );
    sloppy(target, want);
  }
  for (const m of root.listMeshes()) for (const p of m.listPrimitives()) compactPrimitive(p);

  // Texture coordinates: UTM position of every vertex inside the orthophoto box.
  const toWorld = mul(at, Y_UP_TO_Z_UP);
  const prims = root.listMeshes().flatMap((m) => m.listPrimitives());
  const utm = prims.map((p) => {
    const pos = p.getAttribute("POSITION").getArray();
    const out = new Float64Array((pos.length / 3) * 2);
    for (let i = 0; i < pos.length / 3; i++) {
      const [e, n] = utm33(ecefToLatLon(apply(toWorld, [pos[3 * i], pos[3 * i + 1], pos[3 * i + 2]])));
      out[2 * i] = e;
      out[2 * i + 1] = n;
    }
    return out;
  });
  let [e0, n0, e1, n1] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const u of utm)
    for (let i = 0; i < u.length; i += 2) {
      e0 = Math.min(e0, u[i]);
      e1 = Math.max(e1, u[i]);
      n0 = Math.min(n0, u[i + 1]);
      n1 = Math.max(n1, u[i + 1]);
    }
  const scale = texturePx / Math.max(e1 - e0, n1 - n0);
  const [w, h] = [Math.max(16, Math.round((e1 - e0) * scale)), Math.max(16, Math.round((n1 - n0) * scale))];
  prims.forEach((p, k) => {
    const u = utm[k];
    const uv = new Float32Array(u.length);
    for (let i = 0; i < u.length; i += 2) {
      uv[i] = (u[i] - e0) / (e1 - e0);
      uv[i + 1] = (n1 - u[i + 1]) / (n1 - n0);
    }
    p.setAttribute("TEXCOORD_0", target.createAccessor().setType("VEC2").setArray(uv).setBuffer(buffer));
  });
  const texture = target
    .createTexture("truedop")
    .setMimeType("image/jpeg")
    .setImage(fetchOrtho([e0, n0, e1, n1], w, h));
  material.setBaseColorTexture(texture);
  await target.transform(prune(), meshopt({ encoder: MeshoptEncoder, level: "medium" }));
  return { doc: target, texelM: (e1 - e0) / w, triangles: Math.min(tris, want) };
}

function sphereOf(list) {
  const c = [0, 1, 2].map((i) => list.reduce((s, t) => s + t.centre[i], 0) / list.length);
  const r = Math.max(...list.map((t) => dist(c, t.centre) + t.radius));
  return { centre: c, radius: r };
}

function triangles(doc) {
  let n = 0;
  for (const m of doc.getRoot().listMeshes())
    for (const p of m.listPrimitives())
      n += (p.getIndices()?.getCount() ?? p.getAttribute("POSITION").getCount()) / 3;
  return n;
}

const t0 = performance.now();
await mkdir(join(dir, "overview"), { recursive: true });
const childGe = Math.max(...tiles.map((t) => t.geometricError));
// Geometric error of a merged level: 16 texels, the ratio the texture levels use (6.4 m at 40 cm),
// and always above the level below so refinement runs top -> block -> tile.
const levelGe = (texelM, below) => Math.max(16 * texelM, below * 2);
let blockGe = childGe;
const stats = { blocks: [], top: null };
const blockTiles = [];
for (const [key, list] of [...blocks.entries()].sort()) {
  const s = sphereOf(list);
  const at = enuAt(s.centre);
  const { doc, texelM } = await mergeTiles(list, at, blockTris, textureSize);
  const ge = levelGe(texelM, childGe);
  blockGe = Math.max(blockGe, ge);
  const uri = `overview/block_${key}.glb`;
  await io.write(join(dir, uri), doc);
  const bytes = (await stat(join(dir, uri))).size;
  stats.blocks.push({ key, tiles: list.length, bytes, triangles: triangles(doc) });
  console.log(JSON.stringify(stats.blocks.at(-1)));
  blockTiles.push({
    transform: at,
    boundingVolume: { sphere: [0, 0, 0, s.radius] },
    geometricError: ge,
    refine: "REPLACE",
    content: { uri },
    children: list.map((t) => ({
      transform: invRigid(at),
      boundingVolume: { sphere: [...t.centre, t.radius] },
      geometricError: t.geometricError,
      content: { uri: `${t.id}/${name}.json` },
    })),
  });
}

let root;
const all = sphereOf(tiles);
if (blockTiles.length > 1) {
  const at = enuAt(all.centre);
  const { doc, texelM } = await mergeTiles(tiles, at, topTris, topTexture);
  const uri = "overview/top.glb";
  await io.write(join(dir, uri), doc);
  const bytes = (await stat(join(dir, uri))).size;
  stats.top = { tiles: tiles.length, bytes, triangles: triangles(doc) };
  console.log(JSON.stringify({ top: stats.top }));
  const atInv = invRigid(at);
  root = {
    transform: at,
    boundingVolume: { sphere: [0, 0, 0, all.radius] },
    geometricError: levelGe(texelM, blockGe),
    refine: "REPLACE",
    content: { uri },
    children: blockTiles.map(({ transform, ...b }) => ({
      ...b,
      // Child transforms multiply onto the parent's, so blocks are expressed relative to the top frame.
      transform: mul(atInv, transform),
    })),
  };
} else {
  const b = blockTiles[0];
  root = b;
}

// Facade tiles name their tree models in extras.companions of the batch root; the paths stay valid here.
const batchRoot = JSON.parse(await readFile(join(dir, `${name}.json`), "utf8").catch(() => "{}"));

const tileset = {
  asset: { version: "1.1", generator: "berlin-lab hlod_overview" },
  ...(batchRoot.extras ? { extras: batchRoot.extras } : {}),
  // Below this tileset error Cesium draws nothing at all, so keep the whole area visible from far away.
  geometricError: Math.max(root.geometricError * 4, all.radius * 4),
  root,
};
await writeFile(join(dir, `${outName}.json`), JSON.stringify(tileset, null, 1));
const manifest = {
  step: "hlod_overview (B-071)",
  created: new Date().toISOString(),
  inputs: tiles.map((t) => t.id),
  input_sha256: createHash("sha256")
    .update(tiles.map((t) => t.id + JSON.stringify(t.transform)).join("|"))
    .digest("hex"),
  parameters: { name, group, blockTris, textureSize, topTris, topTexture },
  tool: "gltf-transform 4.5.1 (flatten, join, weld, simplify, meshopt), meshoptimizer 1.2 simplifySloppy",
  texture: "TrueDOP 2025 Sommer RGB (gdi.berlin.de WMS), planar from above",
  stats,
  overview_bytes: (stats.top?.bytes ?? 0) + stats.blocks.reduce((s, b) => s + b.bytes, 0),
  seconds: +((performance.now() - t0) / 1000).toFixed(1),
};
await writeFile(join(dir, "overview-manifest.json"), JSON.stringify(manifest, null, 1));
console.log(JSON.stringify({ summary: true, ...manifest, inputs: tiles.length }));
