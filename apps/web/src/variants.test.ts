import { describe, expect, it } from "vitest";
import {
  AXES,
  BEST,
  COMPARISONS,
  availableComparisons,
  availablePresets,
  decodeState,
  differingAxes,
  encodeState,
  normalize,
  type Features,
} from "./variants";

const ALL: Features = {
  lod2: true,
  splats: true,
  alt: true,
  ai: true,
  trees: true,
  block: true,
  seedvr2: true,
  flux2: true,
  flux2berlin: true,
  splatsberlin: true,
  hybrid: true,
  hybridflux: true,
  hybridselect: true,
  hybridtrellis: true,
  procedural: true,
  preserved: true,
  facades: true,
  clean: true,
  photo: true,
};
const MESH_ONLY: Features = {
  lod2: false,
  splats: false,
  alt: false,
  ai: false,
  trees: false,
  block: false,
  seedvr2: false,
  flux2: false,
  flux2berlin: false,
  splatsberlin: false,
  hybrid: false,
  hybridflux: false,
  hybridselect: false,
  hybridtrellis: false,
  procedural: false,
  preserved: false,
  facades: false,
  clean: false,
  photo: false,
};

describe("variants", () => {
  it("every comparison changes exactly one axis or is the named full contrast", () => {
    for (const c of COMPARISONS) {
      const n = differingAxes(c.a, c.b).length;
      expect(n, c.id).toBeGreaterThan(0);
      if (c.id !== "raw") expect(n, c.id).toBe(1);
    }
  });

  it("falls back to loaded data", () => {
    expect(normalize(BEST, MESH_ONLY)).toEqual({
      shadow: "mesh",
      geometry: "mesh",
      texture: "original",
      leaves: "auto",
    });
    expect(normalize(BEST, ALL)).toEqual(BEST);
    // The AI texture is built from the delit one, so that is its stand-in.
    expect(normalize({ ...BEST, texture: "ai" }, { ...ALL, ai: false }).texture).toBe("delit");
    // AI detail falls back to the same block without AI, then to the delit tile.
    expect(normalize({ ...BEST, texture: "flux2" }, { ...ALL, flux2: false }).texture).toBe("block");
    expect(normalize({ ...BEST, texture: "flux2" }, { ...ALL, flux2: false, block: false }).texture).toBe(
      "delit",
    );
  });

  it("offers only presets and comparisons the build can show", () => {
    expect(availableComparisons(ALL)).toHaveLength(COMPARISONS.length);
    expect(availableComparisons(MESH_ONLY)).toHaveLength(0);
    expect(availablePresets(MESH_ONLY).map((p) => p.id)).toEqual(["best"]);
    const noAi = availableComparisons({ ...ALL, ai: false }).map((c) => c.id);
    expect(noAi).not.toContain("ai");
    expect(noAi).toContain("shadow");
    // Mesh plus delit texture only: the texture comparison stays, shadow and LoD2 ones go.
    const delitOnly = availableComparisons({ ...MESH_ONLY, alt: true });
    expect(delitOnly.map((c) => c.id)).toEqual(["delit"]);
    expect(delitOnly[0].a.shadow).toBe("mesh");
    // The block detail comparisons need their own data, not just the delit stand-in.
    const noFlux = availableComparisons({ ...ALL, flux2: false }).map((c) => c.id);
    expect(noFlux).toContain("detail-seedvr2");
    expect(noFlux).not.toContain("detail-flux2");
    expect(noFlux).not.toContain("detail-models");
  });

  it("falls back from the hybrid to the block patches and the delit tile", () => {
    expect(normalize({ ...BEST, texture: "hybridflux" }, { ...ALL, hybridflux: false }).texture).toBe(
      "hybrid",
    );
    expect(
      normalize(
        { ...BEST, texture: "hybridflux" },
        { ...ALL, hybridflux: false, hybrid: false, block: false },
      ).texture,
    ).toBe("delit");
    // The artifact ships FLUX.2 and the hybrids, not the SeedVR2 and block patches.
    const art = { ...ALL, seedvr2: false, block: false };
    const ids = availableComparisons(art).map((c) => c.id);
    expect(ids).toContain("hybrid-geometry");
    expect(ids).toContain("hybrid-ai");
    expect(ids).not.toContain("detail-models");
    const flux = availableComparisons(art).find((c) => c.id === "detail-flux2");
    expect(flux?.b.texture).toBe("delit");
    expect(availablePresets(art).find((p) => p.id === "hybrid")?.variant.texture).toBe("hybridflux");
  });

  it("round-trips the view state through the URL hash", () => {
    const s = {
      a: BEST,
      b: { ...BEST, shadow: "mesh" as const },
      show: "b" as const,
      time: "2026-06-21T18:30",
      camera: { lon: 13.39812, lat: 52.51934, height: 120.5, heading: 45, pitch: -30 },
    };
    const back = decodeState(`#${encodeState(s)}`, BEST);
    expect(back).toEqual(s);
  });

  it("ignores broken hash values", () => {
    const back = decodeState("#a=lod2.nonsense&b=&show=b&t=morgen&cam=1,2", BEST);
    expect(back.a).toEqual(BEST);
    expect(back.time).toBeNull();
    expect(back.camera).toBeNull();
    expect(decodeState("", BEST)).toEqual({ a: BEST, b: null, show: "a", time: null, camera: null });
  });

  it("keeps axis keys unique", () => {
    expect(new Set(AXES.map((a) => a.key)).size).toBe(AXES.length);
  });

  it("falls back from FLUX.2 Berlin to FLUX.2 and offers its comparisons", () => {
    expect(normalize({ ...BEST, texture: "flux2berlin" }, { ...ALL, flux2berlin: false }).texture).toBe(
      "flux2",
    );
    expect(availableComparisons(ALL).map((c) => c.id)).toContain("detail-restorer");
    expect(availableComparisons({ ...ALL, flux2berlin: false }).map((c) => c.id)).not.toContain(
      "detail-restorer",
    );
  });
});
