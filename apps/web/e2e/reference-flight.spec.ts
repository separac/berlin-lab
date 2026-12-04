import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { expect, test } from "@playwright/test";

/**
 * Runs the reference flight and writes the result as JSON.
 *   BL_TILES   tileset list for ?tiles= (e.g. "mesh:/tiles/mesh/tileset.json")
 *   BL_LABEL   label in the result, e.g. "macmini-m4-chrome"
 *   BL_OUT     output file; default test-results/flight.json
 *   BL_BASEMAP set to 0 to skip OpenStreetMap (offline runs)
 *   BL_LOD2    LoD2 tileset for ?lod2= (shadows then come from LoD2, B-018)
 */
test("reference flight produces a complete benchmark result", async ({ page }) => {
  const params = new URLSearchParams({ label: process.env.BL_LABEL ?? "playwright" });
  if (process.env.BL_TILES) params.set("tiles", process.env.BL_TILES);
  if (process.env.BL_BASEMAP === "0") params.set("basemap", "0");
  if (process.env.BL_LOD2) params.set("lod2", process.env.BL_LOD2);

  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));

  await page.goto(`/?${params}`);
  await page.waitForFunction(() => window.__berlinLab?.ready === true, null, { timeout: 120_000 });
  // The flight starts only after the first view is fully loaded, so the start view counts as "first usable scene".
  await page.waitForFunction(() => window.__berlinLab?.firstUsableSceneMs != null, null, {
    timeout: 120_000,
  });

  // Lighting comes from SolarCore (E4: at most 0.1 degrees between light and SolarCore).
  await page.evaluate(() => window.__berlinLab!.setWallClock("2026-06-21T13:00"));
  const sun = await page.evaluate(() => window.__berlinLab!.sunCheck());
  expect(sun).not.toBeNull();
  expect(sun!.lightVsSolarCoreDeg).toBeLessThan(0.1);
  expect(sun!.solarCore.elevation).toBeGreaterThan(55);

  const result = await page.evaluate(() => window.__berlinLab!.runFlight());
  expect(result.schema).toBe("berlin-lab/flight@1");
  expect(result.frames.count).toBeGreaterThan(10);
  expect(result.firstUsableSceneMs).toBeGreaterThan(0);
  expect(result.flightDurationMs).toBeGreaterThan(50_000);
  expect(errors).toEqual([]);

  const out = resolve(process.env.BL_OUT ?? "test-results/flight.json");
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, JSON.stringify(result, null, 2));
  console.log(`flight result: ${out}`);
  console.log(JSON.stringify(result.frames));
});
