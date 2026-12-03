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
    expect(readConfig("").focus).toBe(false);
  });
});
