/* global process, console */
// Decode a meshopt-compressed, quantised glTF/GLB into a plain GLB that Python
// (trimesh) can read. Used by the splat and height-map steps of the pipeline.
// Usage (from the repo root): node scripts/gltf-decode.mjs in.glb|in.gltf out.glb
import { NodeIO } from "@gltf-transform/core";
import { ALL_EXTENSIONS } from "@gltf-transform/extensions";
import { dequantize } from "@gltf-transform/functions";
import { MeshoptDecoder } from "meshoptimizer";

const [input, output] = process.argv.slice(2);
if (!input || !output) {
  console.error("usage: node scripts/gltf-decode.mjs <in> <out.glb>");
  process.exit(2);
}
await MeshoptDecoder.ready;
const io = new NodeIO()
  .registerExtensions(ALL_EXTENSIONS)
  .registerDependencies({ "meshopt.decoder": MeshoptDecoder });
const doc = await io.read(input);
await doc.transform(dequantize());
for (const ext of doc.getRoot().listExtensionsUsed()) {
  if (["EXT_meshopt_compression", "KHR_mesh_quantization"].includes(ext.extensionName)) ext.dispose();
}
await io.write(output, doc);
