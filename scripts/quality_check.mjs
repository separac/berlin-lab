/* global process, console, URLSearchParams, window */
/** Repeatable screenshots at the same camera and sun; load local pilot data first. */
import { chromium } from "playwright";
import { mkdir, writeFile } from "node:fs/promises";
const out = process.env.BL_OUT ?? "data/quality/check";
await mkdir(out, { recursive: true });
const browser = await chromium.launch({
  ...(process.env.BL_CHROME ? { executablePath: process.env.BL_CHROME } : {}),
  args: ["--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
});
const result = [];
const cam = { t: 0, lon: 13.39745, lat: 52.51993, height: 155, heading: 39, pitch: -36 };
try {
  for (const quality of ["auto", "ultra"]) {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("response", (r) => {
      if (r.status() >= 400) errors.push(`${r.status()} ${r.url()}`);
    });
    const root = "/tiles/quality";
    const q = new URLSearchParams({
      tiles: `original:${root}/raw/tileset.json`,
      alt: `delit:${root}/delit/tileset.json`,
      clean: `clean:${root}/clean-v2/tileset.json`,
      photo: `photo:${root}/photo-v2/tileset.json`,
      basemap: "0",
      quality,
      label: `pilot-${quality}`,
    });
    const url = `${process.env.BL_BASE_URL ?? "http://127.0.0.1:5173"}/?${q}#a=off.mesh.delit.auto&t=2026-06-21T13:00&cam=${[cam.lon, cam.lat, cam.height, cam.heading, cam.pitch].join(",")}`;
    console.log(quality, url);
    await page.goto(url);
    await page.waitForFunction(() => window.__berlinLab?.ready === true, null, { timeout: 90000 });
    for (const variant of quality === "auto" ? ["delit"] : ["original", "delit", "clean", "photo"]) {
      await page.evaluate((v) => window.__berlinLab.setVariant(`off.mesh.${v}.auto`), variant);
      await page.waitForTimeout(1000);
      await page.waitForFunction(() => window.__berlinLab.sceneReady(), null, { timeout: 90000 });
      await page.waitForTimeout(500);
      const metrics = await page.evaluate(() => window.__berlinLab.renderMetrics());
      const canvas = page.locator("canvas.cesium-widget-canvas").first();
      await ((await canvas.count()) ? canvas : page.locator(".cesium-widget canvas").first()).screenshot({
        path: `${out}/${quality}-${variant}.png`,
        timeout: 60000,
      });
      result.push({ quality, variant, metrics, errors: [...errors] });
      console.log(JSON.stringify(result.at(-1)));
      await writeFile(`${out}/metrics.json`, JSON.stringify(result, null, 2));
    }
    if (quality === "ultra" && process.env.BL_FLIGHT === "1") {
      const flight = await page.evaluate(() => window.__berlinLab.runFlight());
      await writeFile(`${out}/flight.json`, JSON.stringify(flight, null, 2));
    }
    await page.close();
  }
} finally {
  await browser.close();
}
