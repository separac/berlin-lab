import { describe, expect, it } from "vitest";
import { handle, type PagesEnv } from "./pagesWorker";
import type { R2BucketLike } from "./r2Tiles";

const assets: PagesEnv["ASSETS"] = { fetch: async () => new Response("<!doctype html>") };
const tiles: R2BucketLike = {
  async get(key) {
    if (key !== "innenstadt/tileset-delit.json") return null;
    return { body: new Blob(['{"asset":{}}']).stream(), size: 12, httpEtag: '"e"' };
  },
};

describe("pagesWorker", () => {
  it("serves /tiles/ from R2 and the rest from static assets", async () => {
    const env = { ASSETS: assets, TILES: tiles };
    const tile = await handle(new Request("https://x.dev/tiles/innenstadt/tileset-delit.json"), env);
    expect(tile.status).toBe(200);
    expect(await tile.text()).toBe('{"asset":{}}');
    const page = await handle(new Request("https://x.dev/?a=1"), env);
    expect(await page.text()).toBe("<!doctype html>");
    expect((await handle(new Request("https://x.dev/tiles/nope.json"), env)).status).toBe(404);
  });

  it("names a missing R2 binding instead of falling back to HTML", async () => {
    const res = await handle(new Request("https://x.dev/tiles/a.json"), { ASSETS: assets });
    expect(res.status).toBe(503);
  });
});
