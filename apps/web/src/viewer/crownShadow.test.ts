// @ts-expect-error exported, but left out of the type definitions
import { ShadowMapShader } from "cesium";
import { describe, expect, it } from "vitest";

/** ViewerAdapter hooks into private Cesium code (B-086); a Cesium update must not drop it silently. */
describe("gaps in the shadows of tree crowns", () => {
  it("runs the fragment code of clipped opaque models in the shadow pass", () => {
    expect(typeof ShadowMapShader.hasClippingForShadowCast).toBe("function");
    const cast = (clipping: boolean): string =>
      ShadowMapShader.createShadowCastFragmentShader(
        { defines: [], sources: ["void main() { discard; }"] },
        false,
        true,
        true,
        clipping,
      ).sources.join("\n");
    expect(cast(true)).toContain("czm_shadow_cast_main();");
    expect(cast(false)).not.toContain("czm_shadow_cast_main();");
  });
});
