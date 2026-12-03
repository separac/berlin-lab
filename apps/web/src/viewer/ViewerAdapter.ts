/**
 * ViewerAdapter (B-007): the only module that talks to CesiumJS.
 * Keeping every renderer call here keeps a later switch to three.js cheap (R-006, B-030).
 */
import {
  Cartesian3,
  Cesium3DTileset,
  DirectionalLight,
  HeadingPitchRange,
  ImageryLayer,
  JulianDate,
  Math as CesiumMath,
  Matrix3,
  Matrix4,
  OpenStreetMapImageryProvider,
  Transforms,
  Viewer,
} from "cesium";
import "cesium/Build/Cesium/Widgets/widgets.css";
import { sunDirectionENU, sunPosition, type SunPosition } from "@berlin-lab/solar-core";
import type { TilesetSource } from "../config";
import type { Keyframe } from "../flight/referenceFlight";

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

export class ViewerAdapter {
  private viewer: Viewer;
  private tilesets: { source: TilesetSource; tileset: Cesium3DTileset; loadedAtMs: number | null }[] = [];
  private sun: SunPosition | null = null;

  constructor(container: HTMLElement, opts: { basemap: boolean }) {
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
    const tileset = await Cesium3DTileset.fromUrl(source.url, { maximumScreenSpaceError: 16 });
    this.viewer.scene.primitives.add(tileset);
    const entry = { source, tileset, loadedAtMs: null as number | null };
    tileset.initialTilesLoaded.addEventListener(() => {
      entry.loadedAtMs = performance.now() - t0;
    });
    this.tilesets.push(entry);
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
    return this.viewer.scene.globe.tilesLoaded && this.tilesets.every((e) => e.tileset.tilesLoaded);
  }

  /**
   * Set the instant for lighting. The light direction comes from SolarCore, not
   * from Cesium's own sun model, so analysis and rendering use one source (E4).
   */
  setTime(date: Date): SunPosition {
    const sun = sunPosition(date, MUSEUMSINSEL);
    this.sun = sun;
    this.viewer.clock.currentTime = JulianDate.fromDate(date);
    const toSun = this.enuToFixed(sunDirectionENU(sun));
    // A DirectionalLight's direction points from the light into the scene.
    this.viewer.scene.light = new DirectionalLight({ direction: Cartesian3.negate(toSun, new Cartesian3()) });
    this.viewer.scene.requestRender();
    return sun;
  }

  setShadows(enabled: boolean): void {
    this.viewer.shadows = enabled;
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
    const origin = Cartesian3.fromDegrees(
      MUSEUMSINSEL.longitude,
      MUSEUMSINSEL.latitude,
      MUSEUMSINSEL.elevation,
    );
    const m4 = Transforms.eastNorthUpToFixedFrame(origin);
    const rot = Matrix4.getMatrix3(m4, new Matrix3());
    const out = Matrix3.multiplyByVector(rot, new Cartesian3(v[0], v[1], v[2]), new Cartesian3());
    return Cartesian3.normalize(out, out);
  }
}
