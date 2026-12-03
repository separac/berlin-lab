import { execSync } from "node:child_process";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { viteStaticCopy } from "vite-plugin-static-copy";

const cesiumSource = "../../node_modules/cesium/Build/Cesium";
const cesiumBaseUrl = "cesium";
// BL_BASE=./ builds a relocatable bundle (e.g. a claude.ai artifact) where every path is relative.
const base = process.env.BL_BASE ?? "/";

function gitCommit(): string {
  try {
    return execSync("git rev-parse --short HEAD").toString().trim();
  } catch {
    return "unknown";
  }
}

export default defineConfig({
  base,
  define: {
    // Cesium loads workers and assets at runtime from this path.
    CESIUM_BASE_URL: JSON.stringify(`${base}${cesiumBaseUrl}`),
    __GIT_COMMIT__: JSON.stringify(gitCommit()),
  },
  plugins: [
    react(),
    viteStaticCopy({
      targets: ["ThirdParty", "Workers", "Assets", "Widgets"].map((dir) => ({
        src: `${cesiumSource}/${dir}`,
        dest: cesiumBaseUrl,
        // Keep "<dir>/..." but drop "node_modules/cesium/Build/Cesium/".
        rename: { stripBase: 4 },
      })),
    }),
  ],
  // Cesium alone is several MB; the real budget comes from B-031, not from this warning.
  build: { chunkSizeWarningLimit: 5000 },
  server: { port: 5173 },
  preview: { port: 4173 },
});
