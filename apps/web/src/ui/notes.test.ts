import { describe, expect, it } from "vitest";
import { variantNotes } from "./notes";

describe("variantNotes", () => {
  it("has nothing to label for the original texture or the LoD2 view", () => {
    expect(variantNotes("mesh", "original")).toEqual([]);
    expect(variantNotes("lod2", "flux2")).toEqual([]);
  });

  it("labels delit textures as changed and AI textures as AI", () => {
    expect(variantNotes("mesh", "delit").map((n) => n.ai)).toEqual([false]);
    const flux = variantNotes("mesh", "flux2berlin");
    expect(flux.some((n) => n.ai && n.text.includes("Berlin-LoRA"))).toBe(true);
  });
});
