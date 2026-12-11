import { describe, expect, it } from "vitest";
import { contentType, parseRange, serveTile, tileKey, type R2BucketLike } from "./r2Tiles";

const bucket = (data: Record<string, string>): R2BucketLike => ({
  async get(key, options) {
    const text = data[key];
    if (text === undefined) return null;
    let bytes = new TextEncoder().encode(text);
    const r = options?.range;
    if (r)
      bytes =
        "suffix" in r
          ? bytes.slice(-r.suffix)
          : bytes.slice(r.offset, r.length ? r.offset + r.length : undefined);
    return { body: new Blob([bytes]).stream(), size: text.length, httpEtag: '"e1"' };
  },
});

describe("r2Tiles", () => {
  it("maps extensions to content types", () => {
    expect(contentType("mitte/0/content.glb")).toBe("model/gltf-binary");
    expect(contentType("mitte/tileset.json")).toBe("application/json");
    expect(contentType("x.unknown")).toBe("application/octet-stream");
  });

  it("rejects unsafe keys", () => {
    expect(tileKey("mitte/tileset.json")).toBe("mitte/tileset.json");
    for (const bad of ["", "../secret", "a/../b", "/abs", "a//b", "dir/", "a%2F..%2Fb", "%E0%A4%A"]) {
      expect(tileKey(bad)).toBeNull();
    }
  });

  it("parses single byte ranges", () => {
    expect(parseRange("bytes=0-99")).toEqual({ offset: 0, length: 100 });
    expect(parseRange("bytes=100-")).toEqual({ offset: 100 });
    expect(parseRange("bytes=-50")).toEqual({ suffix: 50 });
    expect(parseRange("bytes=5-1")).toBeNull();
    expect(parseRange("bytes=0-1,4-5")).toBeNull();
    expect(parseRange(null)).toBeNull();
  });

  it("serves whole objects, ranges and 404", async () => {
    const b = bucket({ "mitte/tileset.json": '{"asset":{}}' });
    const ok = await serveTile(new Request("https://x/tiles/mitte/tileset.json"), b, "mitte/tileset.json");
    expect(ok.status).toBe(200);
    expect(ok.headers.get("content-type")).toBe("application/json");
    expect(await ok.text()).toBe('{"asset":{}}');

    const part = await serveTile(
      new Request("https://x/", { headers: { range: "bytes=2-6" } }),
      b,
      "mitte/tileset.json",
    );
    expect(part.status).toBe(206);
    expect(part.headers.get("content-range")).toBe("bytes 2-6/12");
    expect(await part.text()).toBe("asset");

    expect((await serveTile(new Request("https://x/"), b, "nope.json")).status).toBe(404);
    expect((await serveTile(new Request("https://x/"), b, "../x")).status).toBe(400);
  });
});
