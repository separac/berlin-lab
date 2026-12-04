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

  it("defaults focus to off", () => {
    expect(readConfig("", "").focus).toBe(false);
  });

  it("uses the baked-in query only when the URL has none", () => {
    const baked = "?tiles=tum:tiles/tum/tileset.json&focus=1";
    expect(readConfig("", baked).tilesets[0].url).toBe("tiles/tum/tileset.json");
    expect(readConfig("?basemap=0", baked).tilesets).toEqual([]);
  });

  it("picks a smaller shadow map on touch devices unless one is given", () => {
    expect(readConfig("?x=1", "", false).shadowMapSize).toBe(2048);
    expect(readConfig("?x=1", "", true).shadowMapSize).toBe(1024);
    expect(readConfig("?shadowmap=4096", "", true).shadowMapSize).toBe(4096);
    expect(readConfig("?shadowmap=999", "", false).shadowMapSize).toBe(2048);
    expect(readConfig("?shadows=0", "").shadows).toBe(false);
  });

  it("parses an optional alternative tileset", () => {
    expect(readConfig("?x=1", "").alt).toBeNull();
    expect(readConfig("?alt=delit:tiles/t/tileset-delit.json", "").alt).toEqual({
      label: "delit",
      url: "tiles/t/tileset-delit.json",
    });
  });
});
