/**
 * ViewerAdapter (B-007): the only module that talks to CesiumJS.
 * Keeping every renderer call here keeps a later switch to three.js cheap (R-006, B-030).
 */
import { monthMix, SUN_HOURS_GLSL, type SunHoursDoc } from "./sunHours";
import {
  BLOCKS,
  CHANNELS,
  levelFor,
  mapPosition,
  placeTile,
  sameWindow,
  type SunHoursIndex,
  tilesOf,
  tileUrl,
  type TileWindow,
  windowAt,
  windowFit,
} from "./sunHoursTiles";
import {
  BoundingSphere,
  CameraEventType,
  Cartesian2,
  Cartesian3,
  Cartesian4,
  Cesium3DTileset,
  ClippingPlane,
  ClippingPlaneCollection,
  ClippingPolygon,
  ClippingPolygonCollection,
  Cartographic,
  Color,
  CustomShader,
  CylinderGeometry,
  DirectionalLight,
  Entity,
  GeometryInstance,
  HeadingPitchRange,
  ImageryLayer,
  JulianDate,
  KeyboardEventModifier,
  LightingModel,
  Material,
  MaterialAppearance,
  Math as CesiumMath,
  Matrix3,
  Matrix4,
  OpenStreetMapImageryProvider,
  PixelDatatype,
  PixelFormat,
  Primitive,
  ScreenSpaceEventHandler,
  ScreenSpaceEventType,
  ShadowMap,
  ShadowMode,
  TextureMagnificationFilter,
  TextureMinificationFilter,
  TextureUniform,
  Transforms,
  UniformType,
  Viewer,
} from "cesium";
// @ts-expect-error exported, but left out of the type definitions
import { ShadowMapShader } from "cesium";
import "cesium/Build/Cesium/Widgets/widgets.css";
import { sunDirectionENU, sunPosition, type SunPosition } from "@berlin-lab/solar-core";
import type { TilesetSource } from "../config";
import type { Keyframe } from "../flight/referenceFlight";
import { QualityGovernor, restScale, type QualityState } from "../perf/qualityGovernor";
import { casterBias, sunLook, type SunLook } from "./sunLook";
import {
  decodeHeightGrid,
  packShadowTexture,
  shadowHeights,
  type HeightGrid,
  type HeightGridDoc,
} from "./splatShadow";

export const MUSEUMSINSEL = { latitude: 52.5192, longitude: 13.3989, elevation: 35 };

/** Explore mode keeps the camera above roofs; aerial meshes blur close to the ground. */
const MIN_CAMERA_DISTANCE_M = 80;
/** Farther out the city is a speck; on a phone a pinch too many used to lose it in space. */
const MAX_CAMERA_DISTANCE_M = 12_000;

/** How the camera moves (B-072): orbit around a point, straight down, or at eye height in the street. */
export type CameraMode = "orbit" | "top" | "street";

/** Camera state for the HUD (compass, minimap), read once per rendered frame. */
export interface CameraHud {
  lon: number;
  lat: number;
  /** Degrees, 0 = north, clockwise. */
  heading: number;
  /** Degrees, negative looks down. */
  pitch: number;
  /** Ellipsoid height in metres. */
  height: number;
  /** Ground outline of the view as [lon, lat] (screen corners, cut off at the horizon). */
  footprint: [number, number][];
}

/** Eye height above the ground in the street mode, metres. */
const EYE_HEIGHT_M = 1.7;
/** Orbit speed of the slow round flight, degrees per second. */
const AUTO_ORBIT_DEG_S = 8;
/** The view outline in the minimap ends this far from the camera, metres. */
const FOOTPRINT_MAX_M = 4000;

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
  resolutionScale?: number;
  /** Adaptive quality (perf/qualityGovernor.ts, B-016). */
  adaptive?: boolean;
  ultra?: boolean;
  /** Edge length of one shadow map cascade in pixels (Cesium packs four into one texture). */
  shadowMapSize: number;
  /** Tile cache budget in MB; above it Cesium coarsens the detail levels on its own (B-054). */
  tileCacheMb: number;
  /** maximumScreenSpaceError of the photomesh levels (16 desktop, 24 touch). */
  tileSse?: number;
  /** Render only when the scene changed (default true): no GPU work while nothing moves. */
  renderOnDemand?: boolean;
  /** Shadow map cascades, 1 or 4 (default 4). One cascade renders the casters once instead of four times. */
  shadowCascades?: 1 | 4;
  /** Distance in metres up to which shadows are drawn (default 2000). */
  shadowDistance?: number;
}

/**
 * Sun shading for the photomesh. The mesh has no normals, so the face normal
 * comes from screen-space derivatives of the eye-space position (flat shading,
 * no extra vertex data). Cast shadows are added afterwards by Cesium's shadow map.
 */
/**
 * Air between camera and surface (u_haze: colour, 1/range); nothing within 500 m.
 * No one-line block comments inside GLSL: Cesium's comment stripper throws on them.
 */
const HAZE_GLSL = `
void applyHaze(vec3 pEC, inout czm_modelMaterial material) {
  float f = 1.0 - exp(-max(length(pEC) - 500.0, 0.0) * u_haze.w);
  material.diffuse = mix(material.diffuse, u_haze.rgb, f);
}
`;
/**
 * Above its cache budget Cesium raises a tileset's screen-space error by 2 % per frame without
 * any limit. On a phone it reached 1e35 while tiles were decoded: not even the coarsest level was
 * drawn, and the way back took thousands of frames. Capped, the city gets coarser, never empty.
 */
const MAX_COARSENING = 6;
/** Push of the invisible crown bodies away from the sun: outer leaves lit, the far side in shade. */
const CROWN_BIAS_M = 3;

interface RuntimeTile {
  geometricError: number;
  children: RuntimeTile[];
  _header: { content?: unknown };
}

function capCoarsening(tileset: Cesium3DTileset): void {
  const t = tileset as unknown as { _memoryAdjustedScreenSpaceError?: number };
  const cap = tileset.maximumScreenSpaceError * MAX_COARSENING;
  if ((t._memoryAdjustedScreenSpaceError ?? 0) > cap) t._memoryAdjustedScreenSpaceError = cap;
}

/** Rows of a 3x4 affine map as a Matrix4. */
function affineRows(f: number[]): Matrix4 {
  const [a, b, c, d, e, g, h, i, j, k, l, m] = f;
  // Cesium's Matrix4 constructor takes rows.
  return new Matrix4(a, b, c, d, e, g, h, i, j, k, l, m, 0, 0, 0, 1);
}

/** RGBA bytes of an image, decoded through a canvas so that row 0 is the image's top row. */
async function decodePixels(
  url: string,
): Promise<{ pixels: Uint8ClampedArray; width: number; height: number }> {
  const img = new Image();
  img.src = url;
  await img.decode();
  const canvas = document.createElement("canvas");
  canvas.width = img.width;
  canvas.height = img.height;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) throw new Error("kein Canvas-Kontext");
  ctx.drawImage(img, 0, 0);
  const { data } = ctx.getImageData(0, 0, img.width, img.height);
  return { pixels: data, width: img.width, height: img.height };
}

/** Half of the haze's full strength is reached about 0.7 times this far away, metres. */
const HAZE_RANGE_M = 9000;
/** The empty ground melts into the horizon sooner, so its edge does not cut the sky. */
const GROUND_HAZE_RANGE_M = 1800;

/** Distance of the haze band, metres: beyond every tile, but in front of the horizon (36 km at 100 m). */
const HAZE_BAND_RADIUS_M = 25_000;

/**
 * Ground without a base map: a matt plane in the light of the hour that dissolves into the
 * haze, instead of a black disc under the city.
 */
const GROUND_GLSL = `
czm_material czm_getMaterial(czm_materialInput materialInput) {
  czm_material material = czm_getDefaultMaterial(materialInput);
  float f = 1.0 - exp(-length(materialInput.positionToEyeEC) * haze.w);
  material.diffuse = mix(ground.rgb, haze.rgb, f);
  material.alpha = 1.0;
  return material;
}
`;

/**
 * The same haze in front of the sky: opaque at the horizon, thinning out above it. Without it
 * a hard line separates the ground from Cesium's sky, which turns nearly black at the horizon
 * opposite a low sun. The sun itself shines through.
 */
const HAZE_BAND_GLSL = `
czm_material czm_getMaterial(czm_materialInput materialInput) {
  czm_material material = czm_getDefaultMaterial(materialInput);
  vec3 dir = normalize(czm_inverseViewRotation * -materialInput.positionToEyeEC);
  float elevation = asin(clamp(dot(dir, normalize(czm_viewerPositionWC)), -1.0, 1.0));
  float dip = sqrt(2.0 * max(czm_eyeHeight, 0.0) / czm_ellipsoidRadii.x);
  float above = max(elevation + dip, 0.0);
  material.diffuse = haze.rgb;
  material.alpha = exp(-above * above / (0.07 * 0.07)) * 0.6 + exp(-above / 0.06) * 0.4;
  float glow = pow(max(dot(dir, czm_lightDirectionWC), 0.0), 250.0);
  material.alpha *= 1.0 - 0.9 * glow * smoothstep(0.0, 0.03, above);
  return material;
}
`;

const SUN_SHADER_GLSL = `${SUN_HOURS_GLSL}${HAZE_GLSL}
/**
 * Rebuilt surfaces (bl-facades, bl-water) are marked in the alpha of COLOR_0:
 * 0 = window glass, 0.25 = water, 0.5 = reveal, 1 = everything else and the default.
 * Glass mirrors a simple world: sky above, the sunlit houses opposite, the street, and the sun.
 */
void shadeGlass(vec3 p, vec3 n, inout czm_modelMaterial material) {
  vec3 view = normalize(p);
  if (dot(n, view) > 0.0) n = -n;
  vec3 r = reflect(view, n);
  vec3 up = normalize((czm_view * vec4(normalize(czm_viewerPositionWC), 0.0)).xyz);
  float height = dot(r, up);
  vec3 sky = u_ambient * mix(vec3(1.25, 1.2, 1.15), vec3(0.62, 0.85, 1.2), smoothstep(0.1, 0.8, height));
  vec3 houses = (u_ambient + u_sun * 0.3) * vec3(0.5, 0.47, 0.42);
  vec3 street = u_ambient * vec3(0.3, 0.3, 0.32);
  vec3 seen = mix(street, mix(houses, sky, smoothstep(0.3, 0.55, height)), smoothstep(-0.15, 0.05, height));
  float facing = clamp(-dot(view, n), 0.0, 1.0);
  float mirror = 0.16 + 0.84 * pow(1.0 - facing, 5.0);
  float glint = max(dot(r, czm_lightDirectionEC), 0.0);
  vec3 sun = u_sun * (6.0 * pow(glint, 900.0) + 0.5 * pow(glint, 40.0));
  material.diffuse = material.diffuse * u_ambient * (1.0 - mirror) + seen * mirror + sun;
}

/**
 * River: a level mirror with small waves. The slope of the waves comes from drifting noise in
 * metres; waves finer than a pixel fade into a wider glint instead of flickering.
 */
vec2 waveSlope(vec2 q) {
  vec2 i = floor(q);
  vec2 f = fract(q);
  vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  vec4 h = fract(sin(vec4(dot(i, vec2(127.1, 311.7)), dot(i + vec2(1, 0), vec2(127.1, 311.7)),
    dot(i + vec2(0, 1), vec2(127.1, 311.7)), dot(i + vec2(1, 1), vec2(127.1, 311.7)))) * 43758.5453);
  vec2 d = 30.0 * f * f * (f - 1.0) * (f - 1.0);
  float k = h.x - h.y - h.z + h.w;
  return d * (vec2(h.y - h.x, h.z - h.x) + k * u.yx);
}

void shadeWater(vec3 p, vec3 pMC, inout czm_modelMaterial material) {
  vec3 view = normalize(p);
  // The model unit is not a metre (meshopt quantises): scale by the model matrix, z is up there.
  vec2 q = vec2(pMC.x, -pMC.z) * length(czm_model[0].xyz);
  float px = length(fwidth(q));
  // Each layer is turned against the others, or the grid of the noise shows as lines.
  vec2 slope = 0.03 * waveSlope(mat2(0.80, 0.60, -0.60, 0.80) * q * 0.4) * clamp(1.5 - px * 0.3, 0.0, 1.0)
    + 0.035 * waveSlope(mat2(0.28, 0.96, -0.96, 0.28) * q * 1.4 + 17.0) * clamp(1.3 - px, 0.0, 1.0)
    + 0.03 * waveSlope(mat2(-0.55, 0.835, -0.835, -0.55) * q * 3.7 + 5.0) * clamp(1.2 - px * 3.0, 0.0, 1.0);
  vec3 up = normalize((czm_view * vec4(normalize(czm_viewerPositionWC), 0.0)).xyz);
  vec3 side = normalize(cross(up, vec3(0.31, 0.17, 0.93)));
  vec3 n = normalize(up + slope.x * side + slope.y * cross(up, side));
  vec3 r = reflect(view, n);
  float height = max(dot(r, up), 0.0);
  vec3 sky = mix(u_haze.rgb, u_ambient * vec3(0.62, 0.85, 1.2), smoothstep(0.02, 0.7, height));
  float facing = clamp(-dot(view, n), 0.0, 1.0);
  float mirror = 0.03 + 0.97 * pow(1.0 - facing, 5.0);
  float glint = max(dot(r, czm_lightDirectionEC), 0.0);
  vec3 sun = u_sun * (5.0 * pow(glint, 700.0) + 0.6 * pow(glint, 60.0)) * (0.25 + mirror);
  float ndl = max(dot(up, czm_lightDirectionEC), 0.0);
  material.diffuse = material.diffuse * (u_ambient + u_sun * ndl) * (1.0 - mirror) + sky * mirror + sun;
}

void fragmentMain(FragmentInput fsInput, inout czm_modelMaterial material) {
  vec3 p = fsInput.attributes.positionEC;
  vec3 n = normalize(cross(dFdx(p), dFdy(p)));
  float ndl = max(dot(n, czm_lightDirectionEC), 0.0);
  float surface = fsInput.attributes.color_0.a;
  if (surface < 0.12) {
    shadeGlass(p, n, material);
  } else if (surface < 0.37) {
    shadeWater(p, fsInput.attributes.positionMC, material);
  } else {
    // Reveals are shaded by their own window; the shadow map is too coarse to know.
    material.diffuse *= u_ambient + u_sun * ndl * (surface < 0.75 ? 0.15 : 1.0);
  }
  applySunHours(p, n, material);
  applyHaze(p, material);
}
`;

const LEAF_NOISE_GLSL = `
float hash31(vec3 p) {
  p = fract(p * 0.3183099 + vec3(0.1, 0.27, 0.43));
  p *= 17.0;
  return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}
float leafNoise(vec3 p) {
  vec3 i = floor(p);
  vec3 f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(mix(hash31(i), hash31(i + vec3(1, 0, 0)), f.x),
        mix(hash31(i + vec3(0, 1, 0)), hash31(i + vec3(1, 1, 0)), f.x), f.y),
    mix(mix(hash31(i + vec3(0, 0, 1)), hash31(i + vec3(1, 0, 1)), f.x),
        mix(hash31(i + vec3(0, 1, 1)), hash31(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
`;

/**
 * Modelled trees (bl-tree-models, B-058): leaf cards carry normals that point away
 * from the crown centre, so the crown shades like a volume instead of by the
 * random orientation of each card. Wrapped lighting keeps the shaded side green.
 */
const TREE_SHADER_GLSL = `${HAZE_GLSL}
${LEAF_NOISE_GLSL}
void fragmentMain(FragmentInput fsInput, inout czm_modelMaterial material) {
  vec3 n = normalize(fsInput.attributes.normalEC);
  float clump = 0.5;
#ifndef HAS_BASE_COLOR_TEXTURE
  // Closed crown bodies: clumps of leaves instead of a smooth balloon. The model unit is not a
  // metre (meshopt quantises), so the scale comes from the model matrix. Clumps finer than a
  // pixel fade out, otherwise distant crowns would flicker.
  vec3 pM = fsInput.attributes.positionMC * length(czm_model[0].xyz);
  float px = length(fwidth(pM));
  float big = leafNoise(pM * 0.6);
  float fine = mix(leafNoise(pM * 1.9), 0.5, clamp(px * 2.0, 0.0, 1.0));
  clump = mix(0.6 * big + 0.4 * fine, 0.5, clamp(px * 0.3, 0.0, 1.0));
  float facing = abs(dot(n, normalize(-fsInput.attributes.positionEC)));
  if (facing < 0.9 * (clump - 0.3)) discard;
  vec3 bump = vec3(leafNoise(pM * 0.6 + 11.0), leafNoise(pM * 0.6 + 23.0), big) - 0.5;
  n = normalize(n + 1.9 * bump * clamp(1.0 - px * 0.3, 0.0, 1.0));
#endif
  float ndl = dot(n, czm_lightDirectionEC);
  float wrap = clamp((ndl + 0.45) / 1.45, 0.0, 1.0);
  material.diffuse *= (0.3 + 1.4 * clump) * (u_ambient + u_sun * wrap);
  applyHaze(fsInput.attributes.positionEC, material);
}
`;

/**
 * LoD2 as an invisible shadow caster for the photomesh (B-018, D-028).
 * Colour pass: every triangle collapses to a point. Cesium's shadow pass for opaque
 * models only writes depth and never runs this fragment code, so the buildings
 * still land in the shadow map. The vertex step pushes the caster u_bias metres
 * away from the sun: the shadow volume stays the same, but mesh surfaces that
 * lie inside the generalised LoD2 solids no longer shade themselves.
 * The offset goes through world space without normalising, because positionMC is
 * quantised (meshopt) and one model unit is not one metre. Not through eye space:
 * in the shadow pass czm_view belongs to the light camera, while czm_lightDirectionEC
 * still belongs to the viewer's, so the push pointed anywhere and sunlit walls went
 * dark depending on where one stood (B-080).
 */
const CASTER_VERTEX_GLSL = `
void vertexMain(VertexInput vsInput, inout czm_modelVertexOutput vsOutput) {
#ifdef SHADOW_MAP
  vsOutput.positionMC -= (czm_inverseModel * vec4(czm_lightDirectionWC * u_bias, 0.0)).xyz;
#else
  // Colour pass: fold every triangle into a point, so that nothing is rasterised just to be
  // discarded (B-089).
  vsOutput.positionMC = vec3(0.0);
#endif
}
`;
const CASTER_FRAGMENT_GLSL = `
void fragmentMain(FragmentInput fsInput, inout czm_modelMaterial material) {
  discard;
}
`;

/**
 * Tree crowns as casters (B-086). A closed body throws a solid blot with straight edges; light
 * falls through real crowns in patches. Gaps follow the direction of the sun, so a gap in the
 * sunny side meets the one in the shady side, and widen towards the rim. The colour pass still
 * discards everything.
 */
const CROWN_CASTER_FRAGMENT_GLSL = `${LEAF_NOISE_GLSL}
// LEAF_GAPS marks this shader for the shadow pass, see below.
void fragmentMain(FragmentInput fsInput, inout czm_modelMaterial material) {
#ifndef SHADOW_MAP
  discard;
#else
  vec3 q = fsInput.attributes.positionMC * length(czm_model[0].xyz);
  vec3 sun = normalize((czm_inverseModel * vec4(czm_lightDirectionWC, 0.0)).xyz);
  q -= dot(q, sun) * sun;
  vec3 p = fsInput.attributes.positionEC;
  // The light looks along its own z axis here.
  float facing = abs(normalize(cross(dFdx(p), dFdy(p))).z);
  float leaves = 0.55 * leafNoise(q * 0.8) + 0.45 * leafNoise(q * 2.3 + 7.0);
  if (leaves < mix(0.56, 0.37, smoothstep(0.1, 0.7, facing))) discard;
#endif
}
`;

/**
 * Cesium's shadow pass runs the fragment code of opaque models only when they are clipped.
 * Crowns need it for their gaps. If a later version drops this hook, they cast solid again.
 */
const clipsInShadowPass = ShadowMapShader.hasClippingForShadowCast;
ShadowMapShader.hasClippingForShadowCast = (fs: { sources: string[] }) =>
  clipsInShadowPass(fs) || fs.sources.some((text) => text.includes("LEAF_GAPS"));

/**
 * Gaussian splats (B-053, D-029): Cesium draws them without a shadow map, so the
 * shader looks up the LoD2 shadow height of the splat's cell (see splatShadow.ts)
 * and darkens what lies below it. positionEC goes through a CPU-side
 * eye-to-local matrix: world coordinates in float32 would be off by decimetres.
 * The splat shader has no normal; the pipeline stores it as feature ID 0
 * (16-bit octahedral, local ENU), so the shading matches the mesh shader:
 * ambient plus direct sun times N·L, the normal turned towards the camera.
 */
const SPLAT_SHADER_GLSL = `
vec3 octDecode(int code) {
  vec2 f = vec2(float(code & 255), float((code >> 8) & 255)) / 255.0 * 2.0 - 1.0;
  vec3 n = vec3(f, 1.0 - abs(f.x) - abs(f.y));
  float t = max(-n.z, 0.0);
  n.xy += vec2(n.x >= 0.0 ? -t : t, n.y >= 0.0 ? -t : t);
  return normalize(n);
}

void fragmentMain(FragmentInput fsInput, inout czm_modelMaterial material) {
  vec3 pEC = fsInput.attributes.positionEC;
  vec3 p = (u_eyeToLocal * vec4(pEC, 1.0)).xyz;
  vec3 n = transpose(mat3(u_eyeToLocal)) * octDecode(fsInput.attributes.featureId_0);
  if (dot(n, pEC) > 0.0) n = -n;
  float ndl = max(dot(n, czm_lightDirectionEC), 0.0);
  vec2 c = (p.xy - u_grid.xy) / u_grid.z;
  float lit = 1.0;
  if (u_shadowOn > 0.5 && c.x >= 0.0 && c.y >= 0.0 && c.x < u_grid.w && c.y < u_gridHeight) {
    vec4 t = texelFetch(u_shadowTex, ivec2(c), 0);
    float s = (t.r * 65280.0 + t.g * 255.0) * 0.01 + u_floor;
    lit = smoothstep(s - u_bias - 0.25, s - u_bias + 0.25, p.z);
  }
  material.diffuse *= (u_ambient + u_sun * ndl) * mix(u_darkness, 1.0, lit);
}
`;

/** Minimum time between two splat shadow sweeps while the sun moves, ms. */
const SHADOW_UPDATE_MS = 150;

/** Splats come from delit textures; same direct weight as the delit mesh (App.tsx). */
const SPLAT_DIRECT_SCALE = 1.8;

interface SplatLayer {
  tileset: Cesium3DTileset;
  worldToLocal: Matrix4;
  /** Window of the splats in the local ENU frame: east min, north min, east max, north max. */
  crop: [number, number, number, number];
  grid: HeightGrid | null;
  /** Sun direction the shadow texture was computed for. */
  shadowFor: string;
}

function placeholderTexture(): TextureUniform {
  return new TextureUniform({
    typedArray: new Uint8Array([0, 0, 0, 255]),
    width: 1,
    height: 1,
    repeat: false,
    minificationFilter: TextureMinificationFilter.NEAREST,
    magnificationFilter: TextureMagnificationFilter.NEAREST,
  });
}

/** Planes that cut the crop window out of the mesh so it does not hide the splats. */
function cropHole(crop: [number, number, number, number]): ClippingPlaneCollection {
  const [e0, n0, e1, n1] = crop;
  return new ClippingPlaneCollection({
    // A point is clipped only when it is outside every plane, i.e. inside the window.
    unionClippingRegions: false,
    edgeWidth: 0,
    planes: [
      new ClippingPlane(new Cartesian3(-1, 0, 0), e0),
      new ClippingPlane(new Cartesian3(1, 0, 0), -e1),
      new ClippingPlane(new Cartesian3(0, -1, 0), n0),
      new ClippingPlane(new Cartesian3(0, 1, 0), -n1),
    ],
  });
}

export class ViewerAdapter {
  private viewer: Viewer;
  private tilesets: { source: TilesetSource; tileset: Cesium3DTileset; loadedAtMs: number | null }[] = [];
  private sun: SunPosition | null = null;
  private alternatives = new Map<string, Promise<Cesium3DTileset>>();
  private altTilesets: Cesium3DTileset[] = [];
  private activeAlt: Cesium3DTileset | null = null;
  /** Patches (bl-detail): one re-textured block over the mesh, cut out of it by its outline. */
  private patches = new Map<string, Promise<Cesium3DTileset>>();
  private patchTilesets: Cesium3DTileset[] = [];
  private activePatch: Cesium3DTileset | null = null;
  private lod2: Cesium3DTileset | null = null;
  private readonly tileCacheBytes: number;
  private readonly tileSse: number;
  private readonly baseScale: number;
  private shadowSource: ShadowSource = "mesh";
  private analysisView = false;
  private lod2Bias = 1;
  private casterShader = new CustomShader({
    uniforms: { u_bias: { type: UniformType.FLOAT, value: 1 } },
    vertexShaderText: CASTER_VERTEX_GLSL,
    fragmentShaderText: CASTER_FRAGMENT_GLSL,
  });

  /** Crown bodies as casters for the tree models; the longer push leaves the sunny side lit. */
  private crownCasterShader = new CustomShader({
    uniforms: { u_bias: { type: UniformType.FLOAT, value: 1 } },
    vertexShaderText: CASTER_VERTEX_GLSL,
    fragmentShaderText: CROWN_CASTER_FRAGMENT_GLSL,
  });
  private look: SunLook = sunLook(45);
  private shadowsWanted = true;
  private directScale = 1;
  private pbrTilesets = new Set<Cesium3DTileset>();
  private light = new DirectionalLight({ direction: new Cartesian3(0, 0, -1) });
  private enuRotation: Matrix3;
  private sunShader = new CustomShader({
    lightingModel: LightingModel.UNLIT,
    uniforms: {
      u_haze: { type: UniformType.VEC4, value: new Cartesian4(0, 0, 0, 0) },
      u_ambient: { type: UniformType.VEC3, value: new Cartesian3(1, 1, 1) },
      u_sun: { type: UniformType.VEC3, value: new Cartesian3(0, 0, 0) },
      u_sunOverlay: { type: UniformType.FLOAT, value: 0 },
      u_eyeToMap: { type: UniformType.MAT4, value: Matrix4.IDENTITY.clone() },
      // cell size (m), unused, width and height in cells
      u_sunGrid: { type: UniformType.VEC4, value: new Cartesian4(1, 0, 1, 1) },
      // month a, month b, weight of b, byte scale (value = hours * scale)
      u_sunMonths: { type: UniformType.VEC4, value: new Cartesian4(0, 0, 0, 15) },
      u_sunHours: { type: UniformType.SAMPLER_2D, value: placeholderTexture() },
    },
    fragmentShaderText: SUN_SHADER_GLSL,
  });

  private ground = new Material({
    fabric: {
      uniforms: { ground: new Color(), haze: new Color() },
      source: GROUND_GLSL,
    },
  });

  private hazeBand = new Material({
    translucent: true,
    fabric: { uniforms: { haze: new Color() }, source: HAZE_BAND_GLSL },
  });

  private treeShader = new CustomShader({
    lightingModel: LightingModel.UNLIT,
    uniforms: {
      u_haze: { type: UniformType.VEC4, value: new Cartesian4(0, 0, 0, 0) },
      u_ambient: { type: UniformType.VEC3, value: new Cartesian3(1, 1, 1) },
      u_sun: { type: UniformType.VEC3, value: new Cartesian3(0, 0, 0) },
    },
    fragmentShaderText: TREE_SHADER_GLSL,
  });
  /** Tilesets a patch or an alternative brings along (extras.companions), e.g. tree models with their leaves. */
  private companions = new Map<Cesium3DTileset, { tileset: Cesium3DTileset; role: string }[]>();

  private splats: SplatLayer | null = null;
  private splatView = false;
  private splatBias = 0.3;
  private splatShader = new CustomShader({
    lightingModel: LightingModel.UNLIT,
    uniforms: {
      u_eyeToLocal: { type: UniformType.MAT4, value: Matrix4.IDENTITY.clone() },
      u_grid: { type: UniformType.VEC4, value: new Cartesian4(0, 0, 1, 0) },
      u_gridHeight: { type: UniformType.FLOAT, value: 0 },
      u_floor: { type: UniformType.FLOAT, value: 0 },
      u_bias: { type: UniformType.FLOAT, value: 0.3 },
      u_shadowOn: { type: UniformType.FLOAT, value: 0 },
      u_darkness: { type: UniformType.FLOAT, value: 0.5 },
      u_ambient: { type: UniformType.VEC3, value: new Cartesian3(1, 1, 1) },
      u_sun: { type: UniformType.VEC3, value: new Cartesian3(0, 0, 0) },
      u_shadowTex: { type: UniformType.SAMPLER_2D, value: placeholderTexture() },
    },
    fragmentShaderText: SPLAT_SHADER_GLSL,
  });
  private eyeToLocal = new Matrix4();
  private trees: { deciduous: Cesium3DTileset | null; evergreen: Cesium3DTileset | null } | null = null;
  private leaves = true;
  /** Local ENU frame of the point analysis (the photomesh tileset), local-to-ECEF. */
  private analysisFrame: Matrix4 | null = null;
  private pickHandler: ScreenSpaceEventHandler | null = null;
  private marker: { local: [number, number, number]; point: Entity; ray: Entity } | null = null;
  private markerSunny = true;
  private lastShadowUpdate = -Infinity;
  private shadowTimer: ReturnType<typeof setTimeout> | null = null;

  private ultra = false;
  private tileLabels = new Map<Cesium3DTileset, string>();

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
      // Explicit rendering: a frame only when the camera, a tile, the sun or a variant changed.
      // Every setter below ends in applyLook/applyGeometry, which call scene.requestRender().
      requestRenderMode: opts.renderOnDemand ?? true,
      maximumRenderTimeChange: Infinity,
      // Render errors are shown by the app (onGraphicsFailure), in German and with a reload button.
      showRenderLoopErrors: false,
    });
    this.ultra = opts.ultra ?? false;
    this.baseScale = opts.resolutionScale ?? 1;
    this.viewer.resolutionScale = this.baseScale;
    const scene = this.viewer.scene;
    if (this.ultra) scene.msaaSamples = 4;
    const ctrl = scene.screenSpaceCameraController;
    ctrl.minimumZoomDistance = MIN_CAMERA_DISTANCE_M;
    ctrl.maximumZoomDistance = MAX_CAMERA_DISTANCE_M;
    scene.globe.enableLighting = true;
    // The base map lies on the ellipsoid, metres below the mesh ground; shadows there would look detached.
    scene.globe.shadows = ShadowMode.DISABLED;
    // Without a base map (offline, artifact) a dark neutral ground reads better than Cesium's default blue.
    if (!opts.basemap) {
      scene.globe.baseColor = Color.fromCssColorString("#30343a");
      scene.globe.showGroundAtmosphere = false;
      scene.globe.material = this.ground;
      // Our own haze and horizon replace Cesium's fog, which turns dark green at a low sun.
      scene.fog.renderable = false;
    }
    scene.light = this.light;
    const m4 = Transforms.eastNorthUpToFixedFrame(
      Cartesian3.fromDegrees(MUSEUMSINSEL.longitude, MUSEUMSINSEL.latitude, MUSEUMSINSEL.elevation),
    );
    this.enuRotation = Matrix4.getMatrix3(m4, new Matrix3());
    if (!opts.basemap) this.addHazeBand(m4);
    this.tileCacheBytes = opts.tileCacheMb * 1024 * 1024;
    this.tileSse = opts.tileSse ?? 16;
    this.setAdaptive(opts.adaptive ?? false);
    scene.postRender.addEventListener(() => this.adaptAfterFrame());
    this.configureShadowMap(opts);
    this.applyControls();
    this.watchInteraction();
    this.viewer.clock.shouldAnimate = false;
    scene.preRender.addEventListener(() => this.updateSplatFrame());
    scene.preRender.addEventListener(() => this.updateSunHoursFrame());
    this.viewer.camera.moveEnd.addEventListener(() => {
      if (!this.sunTiles || !this.sunHoursOn) return;
      this.sunTiles.checked = 0;
      scene.requestRender();
    });
    this.setView({
      t: 0,
      lon: MUSEUMSINSEL.longitude,
      lat: MUSEUMSINSEL.latitude - 0.012,
      height: 900,
      heading: 0,
      pitch: -35,
    });
  }

  private addHazeBand(modelMatrix: Matrix4): void {
    this.viewer.scene.primitives.add(
      new Primitive({
        geometryInstances: new GeometryInstance({
          geometry: new CylinderGeometry({
            length: HAZE_BAND_RADIUS_M,
            topRadius: HAZE_BAND_RADIUS_M,
            bottomRadius: HAZE_BAND_RADIUS_M,
            vertexFormat: MaterialAppearance.MaterialSupport.BASIC.vertexFormat,
          }),
          modelMatrix,
        }),
        appearance: new MaterialAppearance({
          material: this.hazeBand,
          flat: true,
          translucent: true,
          materialSupport: MaterialAppearance.MaterialSupport.BASIC,
        }),
        asynchronous: false,
        allowPicking: false,
        shadows: ShadowMode.DISABLED,
      }),
    );
  }

  /** The view starts with an alternative: the base stays hidden, so its tiles are not fetched too. */
  private holdBase = false;

  startWithAlternative(): void {
    this.holdBase = true;
  }

  /** Load a 3D Tiles tileset; resolves when the tileset JSON is parsed, not when tiles are loaded. */
  async addTileset(source: TilesetSource, t0: number): Promise<void> {
    const tileset = await this.loadTileset(source, !this.holdBase);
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
  private alternativeRequest = 0;
  private patchRequest = 0;
  private pendingGeometry = 0;

  async showAlternative(source: TilesetSource | null): Promise<void> {
    const first = this.tilesets[0];
    if (!first) return;
    const request = ++this.alternativeRequest;
    // An alternative with the base URL is the base itself: loading it twice doubles memory (B-066).
    if (source?.url === first.source.url) source = null;
    let alt: Cesium3DTileset | undefined;
    if (source) {
      let pending = this.alternatives.get(source.url);
      if (!pending) {
        this.pendingGeometry++;
        pending = this.loadTileset(source)
          .then((t) => {
            t.show = false;
            this.altTilesets.push(t);
            return this.loadCompanions(t, source).then(() => t);
          })
          .finally(() => {
            this.pendingGeometry--;
          });
        this.alternatives.set(source.url, pending);
      }
      try {
        alt = await pending;
      } catch (e) {
        // Better the base than an empty scene.
        this.holdBase = false;
        this.applyGeometry();
        throw e;
      }
    }
    if (request !== this.alternativeRequest) return;
    this.holdBase = false;
    this.activeAlt = alt ?? null;
    this.applyGeometry();
  }

  /**
   * Show a patch over the mesh (null = none): a tileset with only one block whose
   * outline (root extras.clipPolygon, lon/lat degrees) is cut out of every mesh
   * tileset while the patch shows. Loaded on first use and then kept.
   */
  async showPatch(source: TilesetSource | null): Promise<void> {
    const request = ++this.patchRequest;
    let patch: Cesium3DTileset | null = null;
    if (source) {
      let pending = this.patches.get(source.url);
      if (!pending) {
        this.pendingGeometry++;
        pending = this.loadTileset(source)
          .then((t) => {
            t.show = false;
            const extras = t.extras as { clipPolygon?: number[][]; splats?: boolean } | undefined;
            const ring = extras?.clipPolygon;
            if (!ring || ring.length < 3) throw new Error(`${source.label}: tileset ohne extras.clipPolygon`);
            const positions = Cartesian3.fromDegreesArray(ring.flat());
            // The patch itself is clipped to the inside, so faces reaching over the outline do not overlap.
            // Splat patches are cropped in the pipeline; clipping is not applied to splat primitives.
            if (!extras?.splats) {
              t.clippingPolygons = new ClippingPolygonCollection({
                polygons: [new ClippingPolygon({ positions })],
                inverse: true,
              });
            }
            this.patchOutlines.set(t, positions);
            this.patchTilesets.push(t);
            return this.loadCompanions(t, source).then(() => t);
          })
          .finally(() => {
            this.pendingGeometry--;
          });
        this.patches.set(source.url, pending);
      }
      patch = await pending;
    }
    if (request !== this.patchRequest) return;
    this.activePatch = patch;
    const outline = patch ? (this.patchOutlines.get(patch) ?? null) : null;
    if (outline && outline !== this.patchOutline) {
      this.patchOutline = outline;
      // Existing collections were built for another patch outline.
      for (const t of [
        this.tilesets[0]?.tileset,
        ...this.altTilesets,
        this.trees?.deciduous,
        this.trees?.evergreen,
      ]) {
        if (t?.clippingPolygons)
          t.clippingPolygons = new ClippingPolygonCollection({
            polygons: [new ClippingPolygon({ positions: outline })],
          });
      }
    }
    this.applyGeometry();
  }

  private patchOutline: Cartesian3[] | null = null;
  private patchOutlines = new Map<Cesium3DTileset, Cartesian3[]>();

  /** Load the tilesets listed in extras.companions of a patch or an alternative, relative to it. */
  private async loadCompanions(patch: Cesium3DTileset, source: TilesetSource): Promise<void> {
    const list = (
      patch.extras as { companions?: { url: string; role?: string; clipToPatch?: boolean }[] } | undefined
    )?.companions;
    if (!list?.length) return;
    const base = new URL(source.url, window.location.href);
    const loaded = await Promise.all(
      list.map(async (c) => {
        const tileset = await this.loadTileset({
          label: `${source.label}-${c.role ?? "extra"}`,
          url: new URL(c.url, base).href,
        });
        tileset.customShader = this.treeShader;
        if (c.role === "trees" && !c.clipToPatch) {
          await this.addCrownCaster(tileset, { label: source.label, url: new URL(c.url, base).href });
        }
        if (c.clipToPatch) {
          const ring = (patch.extras as { clipPolygon: number[][] }).clipPolygon;
          tileset.clippingPolygons = new ClippingPolygonCollection({
            polygons: [new ClippingPolygon({ positions: Cartesian3.fromDegreesArray(ring.flat()) })],
            inverse: true,
          });
        }
        tileset.show = false;
        return { tileset, role: c.role ?? "extra" };
      }),
    );
    this.companions.set(patch, loaded);
  }

  /**
   * Leaf cards that cast and receive shadows darken each other to black speckles, and their
   * alpha test makes the shadow pass expensive. So the visible trees only receive, and the
   * coarsest level of the same tileset (closed crown bodies) casts for them, invisible.
   */
  private crownCasters = new Map<Cesium3DTileset, Cesium3DTileset>();

  private async addCrownCaster(trees: Cesium3DTileset, source: TilesetSource): Promise<void> {
    const caster = await this.loadTileset({ label: `${source.label}-caster`, url: source.url }, false);
    // Stay at the far level (about 200 KB for 384 m): no error left, nothing to refine.
    const stack: RuntimeTile[] = [caster.root as unknown as RuntimeTile];
    for (let t = stack.pop(); t; t = stack.pop()) {
      if (t._header.content) t.geometricError = 0;
      else stack.push(...t.children);
    }
    this.crownCasters.set(trees, caster);
  }

  private showTrees(trees: Cesium3DTileset, show: boolean): void {
    const caster = this.crownCasters.get(trees);
    trees.show = show;
    trees.shadows = caster ? ShadowMode.RECEIVE_ONLY : ShadowMode.ENABLED;
    if (!caster) return;
    caster.show = show && this.shadowsWanted;
    caster.customShader = this.crownCasterShader;
    caster.shadows = ShadowMode.CAST_ONLY;
  }

  /** Load the LoD2 tileset (analysis geometry); hidden until a mode needs it. */
  async addLod2(source: TilesetSource, bias: number): Promise<void> {
    this.lod2Bias = bias;
    this.applyLook();
    const tileset = await this.loadTileset(source);
    this.lod2 = tileset;
    this.applyGeometry();
  }

  /**
   * Load the tree crowns (bl-trees): broadleaf crowns and evergreen parts as two
   * tilesets, so the broadleaf crowns can drop out of the shadows in winter.
   * Like LoD2 they are invisible casters on the photomesh and visible in the LoD2 view.
   */
  async addTrees(urls: { deciduous?: string; evergreen?: string }): Promise<void> {
    const load = (url?: string) => (url ? this.loadTileset({ label: "trees", url }) : Promise.resolve(null));
    const [deciduous, evergreen] = await Promise.all([load(urls.deciduous), load(urls.evergreen)]);
    this.trees = { deciduous, evergreen };
    this.applyGeometry();
  }

  /**
   * Tree models with their own detail levels (bl-tree-lod): crown bodies far away, bark and
   * leaves near. Visible everywhere and casting their own shadows (B-064, B-065).
   */
  async addTreeModels(source: TilesetSource): Promise<void> {
    const tileset = await this.loadTileset(source);
    tileset.customShader = this.treeShader;
    await this.addCrownCaster(tileset, source);
    this.treeModels = tileset;
    this.applyGeometry();
  }

  private treeModels: Cesium3DTileset | null = null;

  /** Broadleaf crowns carry leaves (cast shadows) or not (winter). */
  setLeaves(on: boolean): void {
    this.leaves = on;
    this.applyGeometry();
  }

  /** Column-major local-to-ECEF matrix of the frame tapped points are reported in. */
  setAnalysisFrame(transform: number[]): void {
    this.analysisFrame = Matrix4.fromColumnMajorArray(transform);
  }

  /**
   * Report taps on the scene as points in the analysis frame (east, north, up),
   * null when the tap hit nothing. A drag does not count as a tap.
   */
  onPick(cb: (local: [number, number, number] | null) => void): () => void {
    const scene = this.viewer.scene;
    this.pickHandler?.destroy();
    const handler = new ScreenSpaceEventHandler(scene.canvas);
    handler.setInputAction((e: { position: Cartesian2 }) => {
      if (!this.analysisFrame || !scene.pickPositionSupported) return cb(null);
      const world = scene.pickPosition(e.position);
      if (!world) return cb(null);
      const inv = Matrix4.inverseTransformation(this.analysisFrame, new Matrix4());
      const l = Matrix4.multiplyByPoint(inv, world, new Cartesian3());
      cb([l.x, l.y, l.z]);
    }, ScreenSpaceEventType.LEFT_CLICK);
    this.pickHandler = handler;
    return () => {
      handler.destroy();
      if (this.pickHandler === handler) this.pickHandler = null;
    };
  }

  /**
   * Mark the analysed point, with a short ray towards the sun: warm when the
   * sun reaches the point, grey when something is in the way. null removes it.
   */
  setMarker(local: [number, number, number] | null): void {
    if (this.marker) {
      this.viewer.entities.remove(this.marker.point);
      this.viewer.entities.remove(this.marker.ray);
      this.marker = null;
    }
    if (local && this.analysisFrame) {
      const pos = Matrix4.multiplyByPoint(this.analysisFrame, new Cartesian3(...local), new Cartesian3());
      const point = this.viewer.entities.add({
        position: pos,
        point: {
          pixelSize: 14,
          color: Color.fromCssColorString("#ffb547"),
          outlineColor: Color.BLACK,
          outlineWidth: 2,
          disableDepthTestDistance: Number.POSITIVE_INFINITY,
        },
      });
      const ray = this.viewer.entities.add({
        polyline: { positions: [pos, pos], width: 3, material: Color.fromCssColorString("#ffd38a") },
      });
      this.marker = { local, point, ray };
      this.updateMarkerRay();
    }
    this.viewer.scene.requestRender();
  }

  setMarkerSunny(sunny: boolean): void {
    if (sunny === this.markerSunny) return;
    this.markerSunny = sunny;
    this.updateMarkerRay();
  }

  private updateMarkerRay(): void {
    const m = this.marker;
    if (!m || !this.analysisFrame || !m.ray.polyline) return;
    const up = (this.sun?.elevation ?? -1) > 0;
    m.ray.show = up;
    if (!up || !this.sun) return;
    const d = sunDirectionENU(this.sun);
    const len = 60;
    const a = Matrix4.multiplyByPoint(this.analysisFrame, new Cartesian3(...m.local), new Cartesian3());
    const b = Matrix4.multiplyByPoint(
      this.analysisFrame,
      new Cartesian3(m.local[0] + d[0] * len, m.local[1] + d[1] * len, m.local[2] + d[2] * len),
      new Cartesian3(),
    );
    m.ray.polyline.positions = [a, b] as never;
    m.ray.polyline.material = (
      this.markerSunny
        ? Color.fromCssColorString("#ffd38a")
        : Color.fromCssColorString("#8a93a6").withAlpha(0.8)
    ) as never;
    this.viewer.scene.requestRender();
  }

  /**
   * Load Gaussian splats that cover a window of the mesh tile, plus the LoD2
   * roof height map their shadows come from (null = splats without shadows).
   */
  async addSplats(source: TilesetSource, heightsUrl: string | null, bias = 0.3): Promise<void> {
    this.splatBias = bias;
    const json = (await (await fetch(source.url)).json()) as {
      root: { transform?: number[]; boundingVolume: { box: number[] } };
    };
    const localToWorld = json.root.transform ? Matrix4.fromArray(json.root.transform) : Matrix4.IDENTITY;
    const box = json.root.boundingVolume.box;
    const crop: [number, number, number, number] = [
      box[0] - box[3],
      box[1] - box[7],
      box[0] + box[3],
      box[1] + box[7],
    ];
    let grid: HeightGrid | null = null;
    if (heightsUrl) grid = decodeHeightGrid((await (await fetch(heightsUrl)).json()) as HeightGridDoc);
    const tileset = await Cesium3DTileset.fromUrl(source.url, { maximumScreenSpaceError: 16 });
    tileset.customShader = this.splatShader;
    tileset.show = false;
    this.viewer.scene.primitives.add(tileset);
    this.tileLabels.set(tileset, source.label);
    this.splats = {
      tileset,
      worldToLocal: Matrix4.inverse(localToWorld, new Matrix4()),
      crop,
      grid,
      shadowFor: "",
    };
    if (grid) {
      this.splatShader.setUniform(
        "u_grid",
        new Cartesian4(grid.origin[0], grid.origin[1], grid.cell, grid.width),
      );
      this.splatShader.setUniform("u_gridHeight", grid.height);
    }
    this.applyLook();
    this.applyGeometry();
  }

  /** Show the splats in their window (the mesh is cut out there) or the mesh everywhere. */
  setSplatView(on: boolean): void {
    this.splatView = on;
    this.applyGeometry();
  }

  /**
   * Recompute the splat shadow texture when the sun moved. One sweep over the
   * 1000² grid takes 40 to 60 ms in the cloud container, so during the day
   * animation it runs at most every SHADOW_UPDATE_MS and once more at the end.
   */
  private updateSplatShadows(): void {
    const s = this.splats;
    if (!s?.grid || !this.sun) return;
    const key = `${this.sun.azimuth.toFixed(2)}/${this.sun.elevation.toFixed(2)}`;
    if (key === s.shadowFor) return;
    const wait = this.lastShadowUpdate + SHADOW_UPDATE_MS - performance.now();
    if (wait > 0) {
      if (this.shadowTimer === null) {
        this.shadowTimer = setTimeout(() => {
          this.shadowTimer = null;
          this.updateSplatShadows();
        }, wait);
      }
      return;
    }
    this.lastShadowUpdate = performance.now();
    s.shadowFor = key;
    const sh = shadowHeights(s.grid, this.sun.azimuth, this.sun.elevation);
    this.splatShader.setUniform(
      "u_shadowTex",
      new TextureUniform({
        typedArray: packShadowTexture(sh),
        width: s.grid.width,
        height: s.grid.height,
        pixelFormat: PixelFormat.RGBA,
        pixelDatatype: PixelDatatype.UNSIGNED_BYTE,
        repeat: false,
        minificationFilter: TextureMinificationFilter.NEAREST,
        magnificationFilter: TextureMagnificationFilter.NEAREST,
      }),
    );
    this.splatShader.setUniform("u_floor", sh.floor);
    this.viewer.scene.requestRender();
  }

  /**
   * Load the sun hours: one map (bl-sunhours) or the index of a tile pyramid
   * (bl-sunhours-tiles), of which ``count`` x ``count`` tiles around the target stay loaded.
   */
  async addSunHours(url: string, count = 5): Promise<void> {
    const base = new URL(url, window.location.href);
    const doc = (await (await fetch(base)).json()) as SunHoursDoc | SunHoursIndex;
    this.sunHoursScale = doc.scale;
    if (doc.schema === "berlin-lab/sunhours-tiles@1") {
      this.sunTiles = { index: doc, base, count, window: null, wanted: null, cache: new Map(), checked: 0 };
    } else {
      const { pixels, width, height } = await decodePixels(new URL(doc.image, base).href);
      this.setSunTexture(new Uint8Array(pixels.buffer), width, height);
      this.sunShader.setUniform("u_sunGrid", new Cartesian4(doc.cell, 4, doc.size[0], doc.size[1]));
      this.ecefToMap = affineRows(doc.ecef_to_map.flat());
    }
    this.updateSunMonths();
    this.viewer.scene.requestRender();
  }

  private setSunTexture(typedArray: Uint8Array, width: number, height: number): void {
    this.sunShader.setUniform(
      "u_sunHours",
      new TextureUniform({
        typedArray,
        width,
        height,
        repeat: false,
        minificationFilter: TextureMinificationFilter.NEAREST,
        magnificationFilter: TextureMagnificationFilter.NEAREST,
      }),
    );
  }

  private sunTiles: {
    index: SunHoursIndex;
    base: URL;
    count: number;
    /** What the texture holds, and what is being loaded. */
    window: TileWindow | null;
    wanted: TileWindow | null;
    cache: Map<string, Promise<Uint8ClampedArray>>;
    checked: number;
  } | null = null;
  private sunHoursOn = false;

  /** Follow the camera's target with the tile window; at most every 300 ms. */
  private followSunTiles(): void {
    const st = this.sunTiles;
    if (!st || !this.sunHoursOn) return;
    const now = performance.now();
    if (now - st.checked < 300) return;
    st.checked = now;
    const camera = this.viewer.camera.positionWC;
    // Looking at the sky or past the data: the ground below the camera counts.
    const target = this.centerPivot() ?? camera;
    const pos = mapPosition(st.index, [target.x, target.y, target.z]);
    if (!pos) return;
    const level = levelFor(st.index, Cartesian3.distance(camera, target));
    const next = windowAt(st.index, pos, level, st.count);
    if (sameWindow(next, st.wanted)) return;
    st.wanted = next;
    void this.loadSunWindow(next);
  }

  private async loadSunWindow(w: TileWindow): Promise<void> {
    const st = this.sunTiles;
    if (!st) return;
    const { index, count } = st;
    const fit = windowFit(index, w, count);
    if (!fit) return;
    const width = index.size * count;
    const target = new Uint8Array(width * width * BLOCKS * 4).fill(index.no_data);
    await Promise.all(
      tilesOf(index, w, count).map(async ({ key, dc, dr }) => {
        const url = new URL(tileUrl(index, w.level, key), st.base).href;
        let tile = st.cache.get(url);
        if (!tile) tile = decodePixels(url).then((d) => d.pixels);
        // Most recently used last; about two windows stay decoded.
        st.cache.delete(url);
        st.cache.set(url, tile);
        try {
          placeTile(target, await tile, index.size, count, dc, dr);
        } catch {
          st.cache.delete(url); // leaves a gap, the next visit tries again
        }
      }),
    );
    for (const url of st.cache.keys()) {
      if (st.cache.size <= 2 * count * count) break;
      st.cache.delete(url);
    }
    if (!sameWindow(w, st.wanted) || this.viewer.isDestroyed()) return;
    st.window = w;
    this.setSunTexture(target, width, width * BLOCKS);
    this.sunShader.setUniform(
      "u_sunGrid",
      new Cartesian4(index.levels[w.level].cell, CHANNELS, width, width),
    );
    this.ecefToMap = affineRows(fit);
    this.sunShader.setUniform("u_sunOverlay", this.sunHoursOn ? 1 : 0);
    this.viewer.scene.requestRender();
  }

  /** Colour roofs and ground by hours of direct sun on the shown day. */
  setSunHoursVisible(on: boolean): void {
    this.sunHoursOn = on;
    this.sunShader.setUniform("u_sunOverlay", on && this.ecefToMap ? 1 : 0);
    this.viewer.scene.requestRender();
  }

  private ecefToMap: Matrix4 | null = null;
  private sunHoursScale = 15;
  private eyeToMap = new Matrix4();

  private updateSunMonths(): void {
    const [a, b, t] = monthMix(JulianDate.toDate(this.viewer.clock.currentTime));
    this.sunShader.setUniform("u_sunMonths", new Cartesian4(a, b, t, this.sunHoursScale));
  }

  private updateSunHoursFrame(): void {
    this.followSunTiles();
    if (!this.ecefToMap) return;
    Matrix4.multiply(this.ecefToMap, this.viewer.camera.inverseViewMatrix, this.eyeToMap);
    this.sunShader.setUniform("u_eyeToMap", this.eyeToMap);
  }

  /** Per frame: eye space to the splats' local ENU frame (camera moves). */
  private updateSplatFrame(): void {
    const s = this.splats;
    if (!s || !s.tileset.show) return;
    Matrix4.multiply(s.worldToLocal, this.viewer.camera.inverseViewMatrix, this.eyeToLocal);
    this.splatShader.setUniform("u_eyeToLocal", this.eyeToLocal);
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
    const splatsShown = this.splats !== null && this.splatView && !this.analysisView;
    for (const t of meshes) {
      t.show = !this.analysisView && t === shownMesh && !this.holdBase;
      t.shadows = lod2Casts ? ShadowMode.RECEIVE_ONLY : ShadowMode.ENABLED;
      if (this.splats && !t.clippingPlanes) t.clippingPlanes = cropHole(this.splats.crop);
      if (t.clippingPlanes) t.clippingPlanes.enabled = splatsShown;
      for (const c of this.companions.get(t) ?? []) {
        this.showTrees(c.tileset, t.show && (c.role !== "leaves" || this.leaves));
      }
    }
    // Trees that come with the shown mesh replace the crown casters and tree models everywhere.
    const meshTrees = !this.analysisView && !!shownMesh && this.companions.has(shownMesh);
    if (this.splats) this.splats.tileset.show = splatsShown;
    const patchShown = this.activePatch !== null && !this.analysisView && !splatsShown;
    for (const t of meshes) {
      if (this.patchOutline && !t.clippingPolygons) {
        t.clippingPolygons = new ClippingPolygonCollection({
          polygons: [new ClippingPolygon({ positions: this.patchOutline })],
        });
      }
      if (t.clippingPolygons) t.clippingPolygons.enabled = patchShown;
    }
    for (const t of this.patchTilesets) {
      t.show = patchShown && t === this.activePatch;
      t.shadows = lod2Casts ? ShadowMode.RECEIVE_ONLY : ShadowMode.ENABLED;
      for (const c of this.companions.get(t) ?? []) {
        c.tileset.show = t.show && (c.role !== "leaves" || this.leaves);
        c.tileset.shadows = ShadowMode.ENABLED; // modelled trees cast their own shadows
      }
    }
    // A patch with its own trees replaces the crown casters inside its outline.
    const ownTrees = patchShown && this.activePatch !== null && this.companions.has(this.activePatch);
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
    if (this.treeModels) this.showTrees(this.treeModels, !meshTrees);
    if (this.trees) {
      for (const [kind, t] of Object.entries(this.trees)) {
        if (!t) continue;
        const wanted = kind !== "deciduous" || this.leaves;
        if (this.analysisView) {
          t.show = wanted;
          t.customShader = this.sunShader;
          t.shadows = ShadowMode.ENABLED;
        } else {
          t.show = wanted && lod2Casts && !meshTrees;
          t.customShader = this.casterShader;
          t.shadows = ShadowMode.CAST_ONLY;
        }
        if (this.patchOutline && !t.clippingPolygons) {
          t.clippingPolygons = new ClippingPolygonCollection({
            polygons: [new ClippingPolygon({ positions: this.patchOutline })],
          });
        }
        if (t.clippingPolygons) t.clippingPolygons.enabled = ownTrees && !this.analysisView;
      }
    }
    this.viewer.scene.requestRender();
  }

  private async loadTileset(source: TilesetSource, show = true): Promise<Cesium3DTileset> {
    // With texture levels (bl-texture-lod) the cache decides how much detail a device keeps.
    const tileset = await Cesium3DTileset.fromUrl(source.url, {
      show,
      maximumScreenSpaceError: this.tileSse * this.detail,
      cacheBytes: this.tileCacheBytes,
      maximumCacheOverflowBytes: this.tileCacheBytes / 2,
      ...(this.ultra ? { dynamicScreenSpaceError: false, foveatedScreenSpaceError: false } : {}),
    });
    this.tileLabels.set(tileset, source.label);
    // Physically based models have their own glTF normals and materials.
    // The photomesh shader treats images as unlit and must not replace them.
    const extras = tileset.extras as { renderMaterial?: string } | undefined;
    if (extras?.renderMaterial !== "pbr") tileset.customShader = this.sunShader;
    else {
      // The neutral default environment is too dark for matte plaster.
      this.pbrTilesets.add(tileset);
      this.applyPbrLight(tileset);
      tileset.imageBasedLighting.sphericalHarmonicCoefficients = [
        new Cartesian3(1.3, 1.35, 1.4),
        ...Array.from({ length: 8 }, () => new Cartesian3()),
      ];
    }
    this.viewer.scene.preUpdate.addEventListener(() => {
      if (!tileset.isDestroyed()) capCoarsening(tileset);
    });
    this.viewer.scene.primitives.add(tileset);
    return tileset;
  }

  /**
   * Look at the first tileset from the south-west, 30 degrees down, framing its bounding sphere.
   * With fly the camera moves there in a short flight (the "home" button) instead of jumping.
   */
  focusFirstTileset(fly = false): void {
    const first = this.tilesets[0];
    if (!first) return;
    this.stopRotation();
    this.cameraMode = "orbit";
    this.streetGround = null;
    this.applyControls();
    const r = first.tileset.boundingSphere.radius;
    const offset = new HeadingPitchRange(
      CesiumMath.toRadians(45),
      CesiumMath.toRadians(-30),
      Math.min(Math.max(r * 2.2, MIN_CAMERA_DISTANCE_M), MAX_CAMERA_DISTANCE_M),
    );
    if (fly) void this.viewer.flyTo(first.tileset, { offset, duration: 1.2 });
    else void this.viewer.zoomTo(first.tileset, offset);
  }

  /**
   * Called when rendering stops: the browser dropped the WebGL context (on phones
   * usually because GPU memory ran out) or a frame threw. Cesium stops its loop then.
   */
  onGraphicsFailure(cb: (kind: "context" | "render", message: string) => void): () => void {
    const canvas = this.viewer.canvas;
    const lost = (e: Event) => {
      e.preventDefault();
      this.viewer.useDefaultRenderLoop = false;
      cb("context", "WebGL-Kontext verloren");
    };
    canvas.addEventListener("webglcontextlost", lost);
    const offRender = this.viewer.scene.renderError.addEventListener((_scene: unknown, error: unknown) => {
      // A lost context makes the next frame throw too; report the cause, not the symptom.
      const gl = canvas.getContext("webgl2") ?? canvas.getContext("webgl");
      const isLost = gl?.isContextLost() ?? false;
      cb(isLost ? "context" : "render", error instanceof Error ? error.message : String(error));
    });
    return () => {
      canvas.removeEventListener("webglcontextlost", lost);
      offRender();
    };
  }

  loadedTilesets(): LoadedTileset[] {
    return this.tilesets.map((e) => ({ label: e.source.label, url: e.source.url, loadedAtMs: e.loadedAtMs }));
  }

  /** GPU and CPU memory of all loaded tilesets in MB (texture levels, B-054). */
  tileMemory(): { label: string; mb: number }[] {
    return [...this.tileLabels.entries()].map(([t, label]) => ({
      label,
      mb: Math.round(t.totalMemoryUsageInBytes / 1e5) / 10,
    }));
  }

  /** True when all visible geometry has loaded for the current camera. */
  sceneReady(): boolean {
    return (
      this.tilesets.length > 0 &&
      this.pendingGeometry === 0 &&
      !this.holdBase &&
      this.viewer.scene.globe.tilesLoaded &&
      [...this.tileLabels.keys()].every((t) => !t.show || t.tilesLoaded) &&
      (!this.splats?.tileset.show || this.splats.tileset.tilesLoaded)
    );
  }

  renderMetrics() {
    const canvas = this.viewer.canvas;
    return {
      width: canvas.width,
      height: canvas.height,
      cssWidth: canvas.clientWidth,
      cssHeight: canvas.clientHeight,
      sse: this.tileSse * this.detail,
      resolutionScale: this.viewer.resolutionScale,
      tiles: [...this.tileLabels.entries()].map(([t, label]) => ({
        label,
        visible: t.show,
        loaded: t.tilesLoaded,
        effectiveSse: (t as unknown as { memoryAdjustedScreenSpaceError?: number })
          .memoryAdjustedScreenSpaceError,
        mb: Math.round(t.totalMemoryUsageInBytes / 1e5) / 10,
      })),
    };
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
    this.updateMarkerRay();
    if (this.ecefToMap) this.updateSunMonths();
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

  private applyPbrLight(tileset: Cesium3DTileset): void {
    const day = Math.max(0, Math.min(1, ((this.sun?.elevation ?? 45) + 3) / 12));
    tileset.lightColor = new Cartesian3(2.7 * day, 2.6 * day, 2.5 * day);
    tileset.imageBasedLighting.imageBasedLightingFactor = new Cartesian2(0.08 + 0.92 * day, 0.2 * day);
  }

  private applyLook(): void {
    for (const tileset of this.pbrTilesets) {
      if (!tileset.isDestroyed()) this.applyPbrLight(tileset);
    }
    const look = sunLook(this.sun?.elevation ?? 45, this.directScale);
    this.look = look;
    this.sunShader.setUniform("u_ambient", new Cartesian3(...look.ambient));
    this.sunShader.setUniform("u_sun", new Cartesian3(...look.sun));
    this.treeShader.setUniform("u_ambient", new Cartesian3(...look.ambient));
    this.treeShader.setUniform("u_sun", new Cartesian3(...look.sun));
    // Cesium draws the stars through a dim atmosphere even while the sun is still up.
    const stars = this.viewer.scene.skyBox;
    if (stars) stars.show = (this.sun?.elevation ?? 45) < -5;
    const haze = new Cartesian4(...look.haze, 1 / HAZE_RANGE_M);
    this.sunShader.setUniform("u_haze", haze);
    this.treeShader.setUniform("u_haze", haze);
    const g = this.ground.uniforms as { ground: Color; haze: Color };
    // About the grey of asphalt in the shadows' ambient light plus a little sun.
    const [r, gr, b] = look.ambient.map((a, i) => 0.42 * a + 0.12 * look.sun[i]);
    g.ground = new Color(r, gr, b, 1);
    g.haze = new Color(...look.haze, 1 / GROUND_HAZE_RANGE_M);
    (this.hazeBand.uniforms as { haze: Color }).haze = new Color(...look.haze, 1);
    this.viewer.shadows = this.shadowsWanted && look.shadows;
    this.viewer.scene.shadowMap.darkness = look.shadowDarkness;
    this.casterShader.setUniform("u_bias", casterBias(this.lod2Bias, this.sun?.elevation ?? 45));
    this.crownCasterShader.setUniform("u_bias", CROWN_BIAS_M);
    if (this.splats) {
      const sl = sunLook(this.sun?.elevation ?? 45, SPLAT_DIRECT_SCALE);
      this.splatShader.setUniform("u_ambient", new Cartesian3(...sl.ambient));
      this.splatShader.setUniform("u_sun", new Cartesian3(...sl.sun));
      this.splatShader.setUniform("u_darkness", sl.shadowDarkness);
      this.splatShader.setUniform("u_bias", this.splatBias);
      this.splatShader.setUniform("u_shadowOn", this.shadowsWanted && sl.shadows && this.splats.grid ? 1 : 0);
      this.updateSplatShadows();
    }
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

  /** Current camera as a keyframe without time, e.g. to store a test view in the URL. */
  getView(): Omit<Keyframe, "t"> {
    const cam = this.viewer.camera;
    const c = cam.positionCartographic;
    return {
      lon: CesiumMath.toDegrees(c.longitude),
      lat: CesiumMath.toDegrees(c.latitude),
      height: c.height,
      heading: CesiumMath.toDegrees(cam.heading),
      pitch: CesiumMath.toDegrees(cam.pitch),
    };
  }

  /**
   * Cesium's default shadow map always has four cascades, so the shadow casters are drawn
   * four extra times per frame. With one cascade they are drawn once; over a short range
   * (touch: 1000 m) the single map stays sharp enough. The number of cascades can only be
   * set in the constructor, so the scene gets a new ShadowMap (constructor options are
   * documented as private in Cesium 1.148, hence the cast).
   */
  private configureShadowMap(opts: ViewerOptions): void {
    const scene = this.viewer.scene;
    const cascades = opts.shadowCascades ?? 4;
    if (cascades !== 4) {
      const internal = scene as unknown as { context: unknown; _shadowMapCamera: unknown };
      const Ctor = ShadowMap as unknown as new (o: Record<string, unknown>) => ShadowMap;
      const old = scene.shadowMap;
      scene.shadowMap = new Ctor({
        context: internal.context,
        lightCamera: internal._shadowMapCamera,
        enabled: old.enabled,
        numberOfCascades: cascades,
      });
      (old as unknown as { destroy(): void }).destroy();
    }
    const sm = scene.shadowMap;
    sm.size = opts.shadowMapSize;
    sm.maximumDistance = opts.shadowDistance ?? 2000;
    // Soft PCF shadows accentuate self-shadow acne on the photogrammetry mesh.
    sm.softShadows = false;
    sm.normalOffset = true;
  }

  // ---------------------------------------------------------------- camera (B-072)

  private cameraMode: CameraMode = "orbit";
  private rotation: { id: number; stop: () => void } | null = null;
  private interactionCbs = new Set<() => void>();
  private streetGround: number | null = null;

  /**
   * Mouse and touch mapping. Orbit: left drag pans, right drag (or two fingers) turns and
   * tilts around the point under the cursor, wheel and pinch zoom; that is the usual
   * strategy-game mapping and gives the full 360 degrees with one hand. Street: dragging
   * looks around, walking goes through walk() (keys, joystick).
   */
  private applyControls(): void {
    const ctrl = this.viewer.scene.screenSpaceCameraController;
    const street = this.cameraMode === "street";
    ctrl.enableRotate = !street;
    ctrl.enableTranslate = !street;
    ctrl.enableZoom = !street;
    ctrl.enableTilt = !street;
    ctrl.enableLook = true;
    ctrl.minimumZoomDistance = street ? 1 : MIN_CAMERA_DISTANCE_M;
    if (street) {
      ctrl.lookEventTypes = [CameraEventType.LEFT_DRAG, CameraEventType.RIGHT_DRAG];
    } else {
      ctrl.lookEventTypes = [{ eventType: CameraEventType.LEFT_DRAG, modifier: KeyboardEventModifier.SHIFT }];
      ctrl.tiltEventTypes = [
        CameraEventType.RIGHT_DRAG,
        CameraEventType.MIDDLE_DRAG,
        CameraEventType.PINCH,
        { eventType: CameraEventType.LEFT_DRAG, modifier: KeyboardEventModifier.CTRL },
        { eventType: CameraEventType.RIGHT_DRAG, modifier: KeyboardEventModifier.CTRL },
      ];
      ctrl.zoomEventTypes = [CameraEventType.WHEEL, CameraEventType.PINCH];
    }
  }

  /** Called when the user grabs the view (pointer down, wheel); the app stops the round flight then. */
  onUserInteraction(cb: () => void): () => void {
    this.interactionCbs.add(cb);
    return () => this.interactionCbs.delete(cb);
  }

  private watchInteraction(): void {
    const canvas = this.viewer.canvas;
    const fire = () => {
      this.stopRotation();
      for (const cb of this.interactionCbs) cb();
    };
    canvas.addEventListener("pointerdown", fire);
    canvas.addEventListener("wheel", fire, { passive: true });
  }

  getCameraMode(): CameraMode {
    return this.cameraMode;
  }

  /** Point on the surface at the screen centre: scene depth first, the ellipsoid as fallback. */
  private centerPivot(): Cartesian3 | null {
    const scene = this.viewer.scene;
    const c = new Cartesian2(scene.canvas.clientWidth / 2, scene.canvas.clientHeight / 2);
    let p: Cartesian3 | undefined;
    if (scene.pickPositionSupported) {
      try {
        p = scene.pickPosition(c);
      } catch {
        p = undefined;
      }
    }
    if (!p) p = this.viewer.camera.pickEllipsoid(c) ?? undefined;
    if (p && Cartesian3.distance(p, this.viewer.camera.positionWC) > FOOTPRINT_MAX_M * 2) p = undefined;
    if (!p) {
      // Looking at the horizon (street mode): a point 150 m ahead on the ground.
      const cam = this.viewer.camera;
      const carto = cam.positionCartographic;
      const ahead = this.offsetLonLat(carto.longitude, carto.latitude, cam.heading, 150);
      const ground = this.streetGround ?? carto.height - EYE_HEIGHT_M;
      p = Cartesian3.fromRadians(ahead[0], ahead[1], this.cameraMode === "street" ? ground : 0);
    }
    return p;
  }

  /** Longitude/latitude in radians moved by distance (m) along heading (rad). */
  private offsetLonLat(lon: number, lat: number, heading: number, dist: number): [number, number] {
    const r = 6_378_137;
    const north = Math.cos(heading) * dist;
    const east = Math.sin(heading) * dist;
    return [lon + east / (r * Math.cos(lat)), lat + north / r];
  }

  private stopRotation(): void {
    if (this.rotation) {
      cancelAnimationFrame(this.rotation.id);
      this.rotation.stop();
      this.rotation = null;
    }
  }

  /**
   * Turn the view around the point at the screen centre. degrees > 0 turns the view
   * clockwise (heading grows). With durationMs = Infinity it keeps turning (round flight)
   * until the user grabs the view or stopRotation() is called.
   */
  rotateBy(degrees: number, durationMs = 450, onDone?: () => void): void {
    this.stopRotation();
    const cam = this.viewer.camera;
    const street = this.cameraMode === "street";
    const pivot = street ? null : this.centerPivot();
    const frame = pivot ? Transforms.eastNorthUpToFixedFrame(pivot) : null;
    const endless = !Number.isFinite(durationMs);
    let done = 0;
    let last = performance.now();
    const start = last;
    const step = (now: number) => {
      const t = endless ? 1 : Math.min(1, (now - start) / durationMs);
      // ease out for single turns, constant speed for the round flight
      const target = endless ? done + (AUTO_ORBIT_DEG_S * (now - last)) / 1000 : degrees * (1 - (1 - t) ** 3);
      const delta = CesiumMath.toRadians(target - done);
      done = target;
      last = now;
      if (frame) {
        cam.lookAtTransform(frame);
        cam.rotateLeft(delta);
        cam.lookAtTransform(Matrix4.IDENTITY);
      } else {
        cam.setView({
          orientation: { heading: cam.heading + delta, pitch: cam.pitch, roll: 0 },
        });
      }
      this.viewer.scene.requestRender();
      if (!endless && t >= 1) {
        this.rotation = null;
        onDone?.();
        return;
      }
      if (this.rotation) this.rotation.id = requestAnimationFrame(step);
    };
    this.rotation = { id: requestAnimationFrame(step), stop: () => onDone?.() };
  }

  /** Slow 360 degree round flight around the screen centre; false stops it. */
  setAutoOrbit(on: boolean, onStop?: () => void): void {
    if (on) this.rotateBy(0, Infinity, onStop);
    else this.stopRotation();
  }

  /** Turn so north is up again (compass click). */
  resetNorth(): void {
    const h = CesiumMath.toDegrees(this.viewer.camera.heading);
    const delta = h > 180 ? 360 - h : -h;
    this.rotateBy(delta, 600);
  }

  /** Lowest surface height around a point (radians), so the street mode stands on the ground, not a roof. */
  private groundHeight(lon: number, lat: number, fallback: number): number {
    const scene = this.viewer.scene;
    if (!scene.sampleHeightSupported) return fallback;
    const exclude = [
      this.treeModels,
      this.trees?.deciduous,
      this.trees?.evergreen,
      ...[...this.companions.values()].flat().map((c) => c.tileset),
    ].filter((t): t is Cesium3DTileset => !!t);
    let min = Infinity;
    for (const [dx, dy] of [
      [0, 0],
      [8, 0],
      [-8, 0],
      [0, 8],
      [0, -8],
      [14, 14],
      [-14, -14],
      [14, -14],
      [-14, 14],
    ]) {
      const [lo, la] = this.offsetLonLat(lon, lat, Math.atan2(dx, dy), Math.hypot(dx, dy));
      try {
        const h = scene.sampleHeight(new Cartographic(lo, la), exclude);
        if (h !== undefined && Number.isFinite(h)) min = Math.min(min, h);
      } catch {
        // sampleHeight needs rendered tiles at the spot; skip the sample
      }
    }
    return Number.isFinite(min) ? min : fallback;
  }

  /**
   * Switch the camera mode with a short flight. Orbit looks at the centre point from 35
   * degrees, top straight down, street puts the eye 1.7 m above the ground at that point.
   */
  setCameraMode(mode: CameraMode): void {
    this.stopRotation();
    const cam = this.viewer.camera;
    const from = this.cameraMode;
    const pivot = this.centerPivot();
    this.cameraMode = mode;
    this.applyControls();
    if (!pivot) return;
    const dist = Cartesian3.distance(cam.positionWC, pivot);
    const heading = cam.heading;
    if (mode === "street") {
      const c = Cartographic.fromCartesian(pivot);
      const ground = this.groundHeight(c.longitude, c.latitude, c.height);
      this.streetGround = ground;
      // Stand a few metres in front of the point, facing it.
      const [lo, la] = this.offsetLonLat(c.longitude, c.latitude, heading + Math.PI, 25);
      cam.flyTo({
        destination: Cartesian3.fromRadians(lo, la, ground + EYE_HEIGHT_M),
        orientation: { heading, pitch: CesiumMath.toRadians(2), roll: 0 },
        duration: 1.6,
      });
      return;
    }
    this.streetGround = null;
    const range =
      from === "street"
        ? 450
        : Math.min(Math.max(dist, mode === "top" ? 500 : 250), MAX_CAMERA_DISTANCE_M * 0.6);
    const pitch = mode === "top" ? -89.5 : -35;
    cam.flyToBoundingSphere(new BoundingSphere(pivot, 0), {
      offset: new HeadingPitchRange(heading, CesiumMath.toRadians(pitch), range),
      duration: 1.2,
    });
  }

  /**
   * Move the camera on the ground plane by forward/right metres along its heading (keys,
   * joystick). In street mode the eye stays at the ground height found when entering
   * (Berlin's centre is flat within a few metres); otherwise the height is kept.
   */
  walk(forward: number, right: number): void {
    if (forward === 0 && right === 0) return;
    this.stopRotation();
    const cam = this.viewer.camera;
    const c = cam.positionCartographic;
    const h = cam.heading;
    const fwd = this.offsetLonLat(c.longitude, c.latitude, h, forward);
    const [lo, la] = this.offsetLonLat(fwd[0], fwd[1], h + Math.PI / 2, right);
    cam.setView({
      destination: Cartesian3.fromRadians(lo, la, c.height),
      orientation: { heading: h, pitch: cam.pitch, roll: 0 },
    });
    this.viewer.scene.requestRender();
  }

  /** Move the view (keeping height and direction) so it looks at lon/lat in degrees (minimap click). */
  lookAtLonLat(lonDeg: number, latDeg: number): void {
    this.stopRotation();
    const cam = this.viewer.camera;
    const pivot = this.centerPivot();
    const c = cam.positionCartographic;
    if (!pivot) return;
    const p = Cartographic.fromCartesian(pivot);
    const dLon = CesiumMath.toRadians(lonDeg) - p.longitude;
    const dLat = CesiumMath.toRadians(latDeg) - p.latitude;
    cam.flyTo({
      destination: Cartesian3.fromRadians(c.longitude + dLon, c.latitude + dLat, c.height),
      orientation: { heading: cam.heading, pitch: cam.pitch, roll: 0 },
      duration: 0.8,
    });
  }

  /** Zoom by a factor towards (factor < 1) or away from the screen centre (buttons). */
  zoomBy(factor: number): void {
    const cam = this.viewer.camera;
    const pivot = this.centerPivot();
    if (!pivot || this.cameraMode === "street") return;
    const dist = Cartesian3.distance(cam.positionWC, pivot);
    const next = Math.min(Math.max(dist * factor, MIN_CAMERA_DISTANCE_M), MAX_CAMERA_DISTANCE_M);
    cam.flyToBoundingSphere(new BoundingSphere(pivot, 0), {
      offset: new HeadingPitchRange(cam.heading, cam.pitch, next),
      duration: 0.4,
    });
  }

  /** Camera position, direction and ground outline of the view, for compass and minimap. */
  cameraHud(): CameraHud {
    const cam = this.viewer.camera;
    const c = cam.positionCartographic;
    const canvas = this.viewer.scene.canvas;
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    const footprint: [number, number][] = [];
    for (const [x, y] of [
      [0, h],
      [w, h],
      [w, h * 0.35],
      [0, h * 0.35],
    ]) {
      let p = cam.pickEllipsoid(new Cartesian2(x, y)) ?? undefined;
      if (!p || Cartesian3.distance(p, cam.positionWC) > FOOTPRINT_MAX_M) {
        const ray = cam.getPickRay(new Cartesian2(x, y));
        if (!ray) continue;
        p = Cartesian3.add(
          ray.origin,
          Cartesian3.multiplyByScalar(ray.direction, FOOTPRINT_MAX_M, new Cartesian3()),
          new Cartesian3(),
        );
      }
      const g = Cartographic.fromCartesian(p);
      if (g) footprint.push([CesiumMath.toDegrees(g.longitude), CesiumMath.toDegrees(g.latitude)]);
    }
    return {
      lon: CesiumMath.toDegrees(c.longitude),
      lat: CesiumMath.toDegrees(c.latitude),
      heading: CesiumMath.toDegrees(cam.heading),
      pitch: CesiumMath.toDegrees(cam.pitch),
      height: c.height,
      footprint,
    };
  }

  /** Centre and radius (m) of the first tileset, the area the minimap shows; null before it loads. */
  dataExtent(): { lon: number; lat: number; radius: number } | null {
    const first = this.tilesets[0];
    if (!first) return null;
    const s = first.tileset.boundingSphere;
    const c = Cartographic.fromCartesian(s.center);
    if (!c) return null;
    return {
      lon: CesiumMath.toDegrees(c.longitude),
      lat: CesiumMath.toDegrees(c.latitude),
      radius: s.radius,
    };
  }

  /** The tapped point as [lon, lat] degrees, or null. */
  markerLonLat(): [number, number] | null {
    if (!this.marker || !this.analysisFrame) return null;
    const pos = Matrix4.multiplyByPoint(
      this.analysisFrame,
      new Cartesian3(...this.marker.local),
      new Cartesian3(),
    );
    const c = Cartographic.fromCartesian(pos);
    return c ? [CesiumMath.toDegrees(c.longitude), CesiumMath.toDegrees(c.latitude)] : null;
  }

  private governor: QualityGovernor | null = null;
  private restTimer: ReturnType<typeof setTimeout> | null = null;
  private lastChangeAt = 0;
  private lastView = new Matrix4();
  private lastLight = new Cartesian3();
  private detail = 1;

  /** Adaptive quality on or off; off restores the configured resolution and detail. */
  setAdaptive(on: boolean): void {
    if (this.restTimer !== null) clearTimeout(this.restTimer);
    this.restTimer = null;
    const canvas = this.viewer.canvas;
    this.governor = on
      ? new QualityGovernor({
          baseScale: this.baseScale,
          restScale: () =>
            restScale(
              { width: canvas.clientWidth, height: canvas.clientHeight },
              window.devicePixelRatio,
              matchMedia("(pointer: coarse)").matches ? 4 : 6,
            ),
        })
      : null;
    this.applyQuality(this.governor?.state ?? { scale: this.baseScale, detail: 1 });
  }

  private adaptAfterFrame(): void {
    const view = this.viewer.camera.viewMatrix;
    const changed =
      !Matrix4.equalsEpsilon(view, this.lastView, 1e-7) ||
      !Cartesian3.equals(this.light.direction, this.lastLight);
    Matrix4.clone(view, this.lastView);
    Cartesian3.clone(this.light.direction, this.lastLight);
    if (!this.governor) return;
    const now = performance.now();
    if (changed) this.lastChangeAt = now;
    this.governor.frame(now, changed);
    this.applyQuality(this.governor.state);
    if (this.restTimer === null && this.governor.isMoving) this.watchForRest(this.governor.restAfterMs);
  }

  /** One timer per movement instead of one per frame. */
  private watchForRest(delay: number): void {
    this.restTimer = setTimeout(() => {
      this.restTimer = null;
      if (!this.governor) return;
      const left = this.lastChangeAt + this.governor.restAfterMs - performance.now();
      if (left > 5) return this.watchForRest(left);
      this.governor.rest();
      this.applyQuality(this.governor.state);
    }, delay);
  }

  private applyQuality(q: QualityState): void {
    let changed = false;
    if (Math.abs(this.viewer.resolutionScale - q.scale) > 1e-3) {
      this.viewer.resolutionScale = q.scale;
      changed = true;
    }
    if (this.detail !== q.detail) {
      this.detail = q.detail;
      // Splats keep their own error (addSplats).
      for (const t of this.tileLabels.keys())
        if (t !== this.splats?.tileset) t.maximumScreenSpaceError = this.tileSse * q.detail;
      changed = true;
    }
    if (changed) this.viewer.scene.requestRender();
  }

  /** Ground point in the middle of the view, for flights around what the visitor looks at. */
  viewCentre(): { lon: number; lat: number; ground: number } | null {
    const pivot = this.centerPivot();
    const c = pivot ? Cartographic.fromCartesian(pivot) : null;
    return c
      ? { lon: CesiumMath.toDegrees(c.longitude), lat: CesiumMath.toDegrees(c.latitude), ground: c.height }
      : null;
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
    this.stopRotation();
    if (this.shadowTimer !== null) clearTimeout(this.shadowTimer);
    if (this.restTimer !== null) clearTimeout(this.restTimer);
    this.pickHandler?.destroy();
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
