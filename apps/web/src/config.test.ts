import { describe, expect, it } from "vitest";
import { readConfig } from "./config";

describe("readConfig", () => {
  it("parses labelled tilesets and flags", () => {
    const c = readConfig("?tiles=tum:/tiles/tum/mobile/tileset.json&focus=1&basemap=0");
    expect(c.tilesets).toEqual([{ label: "tum", url: "/tiles/tum/mobile/tileset.json" }]);
    expect(c.focus).toBe(true);
    expect(c.basemap).toBe(false);
    expect(c.autorun).toBe(false);
  });

  it("reads tree and analysis sources", () => {
    const c = readConfig("?trees=tiles/trees/trees.json&analysis=tiles/trees/h.json");
    expect(c.trees).toBe("tiles/trees/trees.json");
    expect(c.analysis).toBe("tiles/trees/h.json");
    expect(readConfig("?x=1").trees).toBeNull();
  });

  it("defaults focus to off", () => {
    expect(readConfig("", "").focus).toBe(false);
  });

  it("keeps baked sources for settings-only links, not explicit source overrides", () => {
    const baked = "?tiles=tum:tiles/tum/tileset.json&focus=1";
    expect(readConfig("", baked).tilesets[0].url).toBe("tiles/tum/tileset.json");
    expect(readConfig("?basemap=0", baked).tilesets[0].url).toBe("tiles/tum/tileset.json");
    expect(readConfig("?tiles=custom", baked).focus).toBe(false);
    expect(readConfig("?quality=ultra", baked, false)).toMatchObject({
      ultra: true,
      resolutionScale: 2,
      tileSse: 4,
      tileCacheMb: 1024,
    });
  });

  it("keeps shadow map memory on touch devices the same for one or four cascades", () => {
    expect(readConfig("?x=1", "", false).shadowMapSize).toBe(2048);
    expect(readConfig("?x=1", "", true).shadowMapSize).toBe(2048);
    expect(readConfig("?cascades=4", "", true).shadowMapSize).toBe(1024);
    expect(readConfig("?shadowmap=4096", "", true).shadowMapSize).toBe(4096);
    expect(readConfig("?shadowmap=999", "", false).shadowMapSize).toBe(2048);
    expect(readConfig("?shadows=0", "").shadows).toBe(false);
  });

  it("renders on demand and uses one short shadow cascade on touch devices", () => {
    expect(readConfig("?x=1", "", false).renderOnDemand).toBe(true);
    expect(readConfig("?ondemand=0", "", false).renderOnDemand).toBe(false);
    expect(readConfig("?x=1", "", false)).toMatchObject({ shadowCascades: 4, shadowDistance: 2000 });
    expect(readConfig("?x=1", "", true)).toMatchObject({ shadowCascades: 1, shadowDistance: 1000 });
    expect(readConfig("?cascades=4&shadowdist=1500", "", true)).toMatchObject({
      shadowCascades: 4,
      shadowDistance: 1500,
    });
    expect(readConfig("?cascades=2&shadowdist=5", "", false)).toMatchObject({
      shadowCascades: 4,
      shadowDistance: 2000,
    });
  });

  it("parses an optional alternative tileset", () => {
    expect(readConfig("?x=1", "").alt).toBeNull();
    expect(readConfig("?x=1", "").ai).toBeNull();
    expect(readConfig("?ai=ai:tiles/t/tileset-delit-ai.json", "").ai?.url).toBe(
      "tiles/t/tileset-delit-ai.json",
    );
    expect(readConfig("?alt=delit:tiles/t/tileset-delit.json", "").alt).toEqual({
      label: "delit",
      url: "tiles/t/tileset-delit.json",
    });
  });

  it("parses LoD2 and its caster bias", () => {
    expect(readConfig("?x=1", "").lod2).toBeNull();
    const c = readConfig("?lod2=lod2:tiles/l/tileset.json&lod2bias=0.5", "");
    expect(c.lod2).toEqual({ label: "lod2", url: "tiles/l/tileset.json" });
    expect(c.lod2Bias).toBe(0.5);
    expect(readConfig("?lod2bias=-2", "").lod2Bias).toBe(1);
    expect(readConfig("?x=1", "").lod2Bias).toBe(1);
  });

  it("uses a smaller tile cache on touch devices unless one is given", () => {
    expect(readConfig("?x=1", "", false).tileCacheMb).toBe(512);
    expect(readConfig("?x=1", "", true).tileCacheMb).toBe(128);
    expect(readConfig("?x=1", "", true).tileSse).toBe(24);
    expect(readConfig("?x=1", "", false).tileSse).toBe(16);
    expect(readConfig("?tilecache=128", "", true).tileCacheMb).toBe(128);
    expect(readConfig("?tilecache=5", "", false).tileCacheMb).toBe(512);
  });

  it("adapts quality unless a fixed picture is wanted", () => {
    expect(readConfig("?x=1", "").adaptive).toBe(true);
    for (const q of ["?adaptive=0", "?resolution=1", "?quality=ultra", "?autorun=1"])
      expect(readConfig(q, "").adaptive).toBe(false);
  });
});
