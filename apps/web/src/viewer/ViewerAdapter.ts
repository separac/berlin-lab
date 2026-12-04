/**
 * ViewerAdapter (B-007): the only module that talks to CesiumJS.
 * Keeping every renderer call here keeps a later switch to three.js cheap (R-006, B-030).
 */
import {
  Cartesian3,
  Cesium3DTileset,
  Color,
  CustomShader,
  DirectionalLight,
  HeadingPitchRange,
  ImageryLayer,
  JulianDate,
  LightingModel,
  Math as CesiumMath,
  Matrix3,
  Matrix4,
  OpenStreetMapImageryProvider,
  ShadowMode,
  Transforms,
  UniformType,
  Viewer,
} from "cesium";
import "cesium/Build/Cesium/Widgets/widgets.css";
import { sunDirectionENU, sunPosition, type SunPosition } from "@berlin-lab/solar-core";
import type { TilesetSource } from "../config";
import type { Keyframe } from "../flight/referenceFlight";
import { casterBias, sunLook, type SunLook } from "./sunLook";

export const MUSEUMSINSEL = { latitude: 52.5192, longitude: 13.3989, elevation: 35 };

/** Explore mode keeps the camera above roofs; aerial meshes blur close to the ground. */
const MIN_CAMERA_DISTANCE_M = 80;

export interface LoadedTileset {
  label: string;
  url: string;
  loadedAtMs: number | null;
}

export interface SunCheck {
  solarCore: SunPosition;
  /** Angle between scene.light direction and the SolarCore sun direction, degrees. */
  lightVsSolarCoreDeg: number;
}

/** Which geometry casts the shadows on the photomesh. */
export type ShadowSource = "mesh" | "lod2";

export interface ViewerOptions {
  basemap: boolean;
  /** Edge length of one shadow map cascade in pixels (Cesium packs four into one texture). */
  shadowMapSize: number;
}

/**
 * Sun shading for the photomesh. The mesh has no normals, so the face normal
 * comes from screen-space derivatives of the eye-space position (flat shading,
 * no extra vertex data). Cast shadows are added afterwards by Cesium's shadow map.
 */
const SUN_SHADER_GLSL = `
void fragmentMain(FragmentInput fsInput, inout czm_modelMaterial material) {
  vec3 p = fsInput.attributes.positionEC;
  vec3 n = normalize(cross(dFdx(p), dFdy(p)));
  float ndl = max(dot(n, czm_lightDirectionEC), 0.0);
  material.diffuse *= u_ambient + u_sun * ndl;
}
`;

/**
 * LoD2 as an invisible shadow caster for the photomesh (B-018, D-028).
 * Colour pass: every fragment is discarded. Cesium's shadow pass for opaque
 * models only writes depth and never runs this fragment code, so the buildings
 * still land in the shadow map. The vertex step pushes the caster u_bias metres
 * away from the sun: the shadow volume stays the same, but mesh surfaces that
 * lie inside the generalised LoD2 solids no longer shade themselves.
 * The offset goes through eye space without normalising, because positionMC is
 * quantised (meshopt) and one model unit is not one metre.
 */
const CASTER_VERTEX_GLSL = `
void vertexMain(VertexInput vsInput, inout czm_modelVertexOutput vsOutput) {
  vsOutput.positionMC -= (czm_inverseModelView * vec4(czm_lightDirectionEC * u_bias, 0.0)).xyz;
}
`;
const CASTER_FRAGMENT_GLSL = `
void fragmentMain(FragmentInput fsInput, inout czm_modelMaterial material) {
  discard;
}
`;

export class ViewerAdapter {
  private viewer: Viewer;
  private tilesets: { source: TilesetSource; tileset: Cesium3DTileset; loadedAtMs: number | null }[] = [];
  private sun: SunPosition | null = null;
  private alternatives = new Map<string, Promise<Cesium3DTileset>>();
  private altTilesets: Cesium3DTileset[] = [];
  private activeAlt: Cesium3DTileset | null = null;
  private lod2: Cesium3DTileset | null = null;
  private shadowSource: ShadowSource = "mesh";
  private analysisView = false;
  private lod2Bias = 1;
  private casterShader = new CustomShader({
    uniforms: { u_bias: { type: UniformType.FLOAT, value: 1 } },
    vertexShaderText: CASTER_VERTEX_GLSL,
    fragmentShaderText: CASTER_FRAGMENT_GLSL,
  });
  private look: SunLook = sunLook(45);
  private shadowsWanted = true;
  private directScale = 1;
  private light = new DirectionalLight({ direction: new Cartesian3(0, 0, -1) });
  private enuRotation: Matrix3;
  private sunShader = new CustomShader({
    lightingModel: LightingModel.UNLIT,
    uniforms: {
      u_ambient: { type: UniformType.VEC3, value: new Cartesian3(1, 1, 1) },
      u_sun: { type: UniformType.VEC3, value: new Cartesian3(0, 0, 0) },
    },
    fragmentShaderText: SUN_SHADER_GLSL,
  });

  constructor(container: HTMLElement, opts: ViewerOptions) {
    this.viewer = new Viewer(container, {
      baseLayer: opts.basemap
        ? new ImageryLayer(new OpenStreetMapImageryProvider({ url: "https://tile.openstreetmap.org/" }))
        : false,
      // No Cesium ion: no geocoder, no layer picker, no default terrain.
      geocoder: false,
      baseLayerPicker: false,
      timeline: false,
      animation: false,
      homeButton: false,
      sceneModePicker: false,
      navigationHelpButton: false,
      fullscreenButton: false,
      infoBox: false,
      selectionIndicator: false,
      shadows: false,
    });
    const scene = this.viewer.scene;
    scene.screenSpaceCameraController.minimumZoomDistance = MIN_CAMERA_DISTANCE_M;
    scene.globe.enableLighting = true;
    // The base map lies on the ellipsoid, metres below the mesh ground; shadows there would look detached.
    scene.globe.shadows = ShadowMode.DISABLED;
    // Without a base map (offline, artifact) a dark neutral ground reads better than Cesium's default blue.
    if (!opts.basemap) scene.globe.baseColor = Color.fromCssColorString("#30343a");
    scene.light = this.light;
    const m4 = Transforms.eastNorthUpToFixedFrame(
      Cartesian3.fromDegrees(MUSEUMSINSEL.longitude, MUSEUMSINSEL.latitude, MUSEUMSINSEL.elevation),
    );
    this.enuRotation = Matrix4.getMatrix3(m4, new Matrix3());
    // One test tile is about 400 m across; a short shadow range keeps the cascades sharp.
    const sm = scene.shadowMap;
    sm.size = opts.shadowMapSize;
    sm.maximumDistance = 2000;
    sm.softShadows = false;
    sm.normalOffset = true;
    this.viewer.clock.shouldAnimate = false;
    this.setView({
      t: 0,
      lon: MUSEUMSINSEL.longitude,
      lat: MUSEUMSINSEL.latitude - 0.012,
      height: 900,
      heading: 0,
      pitch: -35,
    });
  }

  /** Load a 3D Tiles tileset; resolves when the tileset JSON is parsed, not when tiles are loaded. */
  async addTileset(source: TilesetSource, t0: number): Promise<void> {
    const tileset = await this.loadTileset(source);
    const entry = { source, tileset, loadedAtMs: null as number | null };
    tileset.initialTilesLoaded.addEventListener(() => {
      entry.loadedAtMs = performance.now() - t0;
    });
    this.tilesets.push(entry);
    this.applyGeometry();
  }

  /**
   * Show an alternative in place of the first tileset (null = back to the first).
   * The alternative is loaded on first use and then kept, so switching back is instant.
   */
  async showAlternative(source: TilesetSource | null): Promise<void> {
    const first = this.tilesets[0];
    if (!first) return;
    let alt: Cesium3DTileset | undefined;
    if (source) {
      let pending = this.alternatives.get(source.url);
      if (!pending) {
        pending = this.loadTileset(source).then((t) => {
          this.altTilesets.push(t);
          return t;
        });
        this.alternatives.set(source.url, pending);
      }
      alt = await pending;
    }
    this.activeAlt = alt ?? null;
    this.applyGeometry();
  }

  /** Load the LoD2 tileset (analysis geometry); hidden until a mode needs it. */
  async addLod2(source: TilesetSource, bias: number): Promise<void> {
    this.lod2Bias = bias;
    this.applyLook();
    const tileset = await this.loadTileset(source);
    this.lod2 = tileset;
    this.applyGeometry();
  }

  /** Photomesh shadows from the mesh itself or from the (invisible) LoD2 buildings. */
  setShadowSource(source: ShadowSource): void {
    this.shadowSource = source;
    this.applyGeometry();
  }

  /** Show LoD2 instead of the photomesh: the geometry that shadows and analysis rely on. */
  setAnalysisView(on: boolean): void {
    this.analysisView = on;
    this.applyGeometry();
  }

  /** One place decides visibility, shaders and shadow roles of all tilesets. */
  private applyGeometry(): void {
    const meshes = [this.tilesets[0]?.tileset, ...this.altTilesets].filter(
      (t): t is Cesium3DTileset => t !== undefined,
    );
    const shownMesh = this.activeAlt ?? this.tilesets[0]?.tileset;
    const lod2 = this.lod2;
    const lod2Casts = lod2 !== null && this.shadowSource === "lod2";
    for (const t of meshes) {
      t.show = !this.analysisView && t === shownMesh;
      t.shadows = lod2Casts ? ShadowMode.RECEIVE_ONLY : ShadowMode.ENABLED;
    }
    if (lod2) {
      if (this.analysisView) {
        lod2.show = true;
        lod2.customShader = this.sunShader;
        lod2.shadows = ShadowMode.ENABLED;
      } else {
        lod2.show = lod2Casts;
        lod2.customShader = this.casterShader;
        lod2.shadows = ShadowMode.CAST_ONLY;
      }
    }
    this.viewer.scene.requestRender();
  }

  private async loadTileset(source: TilesetSource): Promise<Cesium3DTileset> {
    const tileset = await Cesium3DTileset.fromUrl(source.url, { maximumScreenSpaceError: 16 });
    tileset.customShader = this.sunShader;
    this.viewer.scene.primitives.add(tileset);
    return tileset;
  }

  /** Look at the first tileset from the south-west, 30 degrees down, framing its bounding sphere. */
  focusFirstTileset(): void {
    const first = this.tilesets[0];
    if (!first) return;
    const r = first.tileset.boundingSphere.radius;
    void this.viewer.zoomTo(
      first.tileset,
      new HeadingPitchRange(
        CesiumMath.toRadians(45),
        CesiumMath.toRadians(-30),
        Math.max(r * 2.2, MIN_CAMERA_DISTANCE_M),
      ),
    );
  }

  loadedTilesets(): LoadedTileset[] {
    return this.tilesets.map((e) => ({ label: e.source.label, url: e.source.url, loadedAtMs: e.loadedAtMs }));
  }

  /** True once the globe and every tileset finished their initial load for the current view. */
  sceneReady(): boolean {
    return (
      this.viewer.scene.globe.tilesLoaded &&
      this.tilesets.every((e) => !e.tileset.show || e.tileset.tilesLoaded)
    );
  }

  /**
   * Set the instant for lighting. The light direction comes from SolarCore, not
   * from Cesium's own sun model, so analysis and rendering use one source (E4).
   * Cheap enough to call every frame while the day animation runs.
   */
  setTime(date: Date): SunPosition {
    const sun = sunPosition(date, MUSEUMSINSEL);
    this.sun = sun;
    this.viewer.clock.currentTime = JulianDate.fromDate(date);
    const toSun = this.enuToFixed(sunDirectionENU(sun));
    // A DirectionalLight's direction points from the light into the scene.
    Cartesian3.negate(toSun, this.light.direction);
    this.applyLook();
    return sun;
  }

  /** Cast shadows on or off (the shading still follows the sun). */
  setShadows(enabled: boolean): void {
    this.shadowsWanted = enabled;
    this.applyLook();
  }

  /** Weight of the direct sun term; delit textures carry no baked light and need more. */
  setDirectScale(scale: number): void {
    this.directScale = scale;
    this.applyLook();
  }

  currentLook(): SunLook {
    return this.look;
  }

  private applyLook(): void {
    const look = sunLook(this.sun?.elevation ?? 45, this.directScale);
    this.look = look;
    this.sunShader.setUniform("u_ambient", new Cartesian3(...look.ambient));
    this.sunShader.setUniform("u_sun", new Cartesian3(...look.sun));
    this.viewer.shadows = this.shadowsWanted && look.shadows;
    this.viewer.scene.shadowMap.darkness = look.shadowDarkness;
    this.casterShader.setUniform("u_bias", casterBias(this.lod2Bias, this.sun?.elevation ?? 45));
    this.viewer.scene.requestRender();
  }

  /** Compare the active light with SolarCore (E4: at most 0.1 degrees). */
  sunCheck(): SunCheck | null {
    if (!this.sun) return null;
    const light = this.viewer.scene.light as DirectionalLight;
    const expected = this.enuToFixed(sunDirectionENU(this.sun));
    const actual = Cartesian3.negate(light.direction, new Cartesian3());
    const angle = Cartesian3.angleBetween(expected, actual);
    return { solarCore: this.sun, lightVsSolarCoreDeg: CesiumMath.toDegrees(angle) };
  }

  setView(k: Keyframe): void {
    this.viewer.camera.setView({
      destination: Cartesian3.fromDegrees(k.lon, k.lat, k.height),
      orientation: {
        heading: CesiumMath.toRadians(k.heading),
        pitch: CesiumMath.toRadians(k.pitch),
        roll: 0,
      },
    });
  }

  /** Register a callback for every rendered frame; returns an unsubscribe function. */
  onPostRender(cb: () => void): () => void {
    return this.viewer.scene.postRender.addEventListener(cb);
  }

  canvasSize(): { width: number; height: number; resolutionScale: number } {
    const c = this.viewer.canvas;
    return { width: c.width, height: c.height, resolutionScale: this.viewer.resolutionScale };
  }

  destroy(): void {
    this.viewer.destroy();
  }

  private enuToFixed(v: [number, number, number]): Cartesian3 {
    const out = Matrix3.multiplyByVector(
      this.enuRotation,
      new Cartesian3(v[0], v[1], v[2]),
      new Cartesian3(),
    );
    return Cartesian3.normalize(out, out);
  }
}
