/* global process, console, URLSearchParams, window, document */
/**
 * Fixed-camera A/B screenshots of the measured-facade pilot (B-079), software rendering is fine.
 *   BL_OUT=out node scripts/facade_check.mjs [view ...]
 */
import { chromium } from "playwright";
import { mkdir } from "node:fs/promises";

const VIEWS = {
  // lon, lat, height above ellipsoid, heading, pitch
  block: [13.418936, 52.535879, 190, 30, -32],
  nordost: [13.421398, 52.538353, 190, 215, -32],
  rot: [13.418984, 52.53735, 118, 150, -20],
  blau: [13.421452, 52.537334, 108, 323, -12],
  creme: [13.419715, 52.536152, 112, 51, -14],
  strasse: [13.420264, 52.537853, 100, 152, 4],
  nord: [13.420889, 52.538084, 109, 237, -12],
};
const out = process.env.BL_OUT ?? "data/facades/check";
const time = process.env.BL_TIME ?? "2026-06-21T14:00";
const variants = (process.env.BL_VARIANTS ?? "delit,facades").split(",");
const names = process.argv.slice(2).length ? process.argv.slice(2) : Object.keys(VIEWS);
await mkdir(out, { recursive: true });
const browser = await chromium.launch({
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
});
const root = process.env.BL_ROOT ?? "/tiles/facades";
const q = new URLSearchParams({
  tiles: `original:${root}/original/tileset.json`,
  alt: `delit:${root}/delit/tileset.json`,
  facades: `facades:${root}/tile/tileset.json`,
  lod2: `lod2:${root}/lod2/tileset.json`,
  basemap: "0",
  sse: "4",
  ...Object.fromEntries(new URLSearchParams(process.env.BL_QUERY ?? "")),
});
try {
  const page = await browser.newPage({
    viewport: { width: Number(process.env.BL_WIDTH ?? 1100), height: Number(process.env.BL_HEIGHT ?? 700) },
  });
  page.on("pageerror", (e) => console.log("pageerror", e.message));
  page.on("response", (r) => r.status() >= 400 && console.log(r.status(), r.url()));
  for (const name of names) {
    for (const v of variants) {
      const hash = `a=${process.env.BL_SHADOW ?? "lod2"}.mesh.${v}.auto&t=${time}&cam=${VIEWS[name].join(",")}`;
      await page.goto("about:blank");
      await page.goto(`${process.env.BL_BASE_URL ?? "http://127.0.0.1:5173"}/?${q}#${hash}`);
      await page.waitForFunction(() => window.__berlinLab?.ready && window.__berlinLab.sceneReady(), null, {
        timeout: 120000,
      });
      // Only the city: hide every element that is neither around nor inside the canvas widget.
      await page.evaluate(() => {
        const scene = document.querySelector(".cesium-widget");
        for (const el of document.body.querySelectorAll("*"))
          if (!el.contains(scene) && !scene.contains(el)) el.style.visibility = "hidden";
      });
      await page.waitForTimeout(2500);
      await page
        .locator(".cesium-widget canvas")
        .first()
        .screenshot({ path: `${out}/${name}-${v}${process.env.BL_SUFFIX ?? ""}.png`, timeout: 90000 });
      console.log(name, v);
    }
  }
} finally {
  await browser.close();
}
