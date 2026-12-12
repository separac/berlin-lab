// Bundles src/hosting/pagesWorker.ts into dist/_worker.js for Cloudflare Pages (docs/HOSTING.md).
import { defineConfig } from "vite";

export default defineConfig({
  build: {
    outDir: "dist",
    emptyOutDir: false,
    copyPublicDir: false,
    minify: false,
    lib: {
      entry: "src/hosting/pagesWorker.ts",
      formats: ["es"],
      fileName: () => "_worker.js",
    },
  },
});
