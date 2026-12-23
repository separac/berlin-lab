/**
 * Adaptive quality (B-016, D-047): sharp when the picture rests, fluid while it moves.
 *
 * Rest: one frame in device pixels. Nothing moves, so it may take long.
 * Motion: the base resolution. If frames stay slow, one lever at a time is tried and only
 * kept when it really made frames faster; a renderer limited by draw calls gains nothing from
 * fewer pixels and should not get blurry for it.
 *
 * Pure logic without Cesium: the adapter feeds frame times and applies the returned state.
 */
export interface QualityState {
  /** Factor for Cesium's resolutionScale (1 = CSS pixels). */
  scale: number;
  /** Factor for the maximum screen space error of the tiles (1 = configured detail). */
  detail: number;
}

export interface GovernorOptions {
  /** Resolution while moving at full quality. */
  baseScale: number;
  /** Resolution of the resting picture; a function, because windows are resized and turned. */
  restScale: () => number;
}

/** Slower than this (median) and a lever is tried: 40 frames per second. */
const SLOW_MS = 25;
/** Faster than this and quality goes back up. */
const FAST_MS = 14;
/** Frames per decision; the first ones after a change are ignored (new buffers, new tiles). */
const WINDOW = 40;
const SETTLE = 12;
/** A lever must save at least this share of the frame time to stay. */
const WORTH = 0.1;
/** Nothing changed for this long (or for two frames of a slow device): the picture rests. */
const REST_AFTER_MS = 220;
/** Gaps above this are pauses, not slow frames. */
const PAUSE_MS = 2000;
/** So many changed frames in a row count as motion. */
const MOTION_FRAMES = 3;

const SCALES = [1, 0.8, 0.65];
const DETAILS = [1, 1.5, 2];

type Lever = "scale" | "detail";

export class QualityGovernor {
  private last = -Infinity;
  private streak = 0;
  private pace = 0;
  private moving = false;
  private times: number[] = [];
  private skip = SETTLE;
  private level: Record<Lever, number> = { scale: 0, detail: 0 };
  private useless: Record<Lever, boolean> = { scale: false, detail: false };
  private trial: { lever: Lever; before: number } | null = null;
  /** Windows to wait before going up again; grows each time going up turned out too early. */
  private patience = 2;
  private calm = 0;

  constructor(private readonly opts: GovernorOptions) {}

  /** The state to draw the next frame with. */
  get state(): QualityState {
    const detail = DETAILS[this.level.detail];
    return this.moving
      ? { scale: this.opts.baseScale * SCALES[this.level.scale], detail }
      : { scale: Math.max(this.opts.restScale(), this.opts.baseScale), detail };
  }

  get isMoving(): boolean {
    return this.moving;
  }

  /**
   * Call after every rendered frame. ``changed``: the camera or the sun moved since the frame
   * before. The pause between frames cannot tell motion from rest, because a slow GPU makes
   * pauses too; frames without change come from loading tiles.
   */
  frame(now: number, changed: boolean): void {
    const dt = now - this.last;
    this.last = now;
    if (!changed) return;
    if (dt > PAUSE_MS) {
      this.streak = 1;
      return;
    }
    this.pace = dt;
    if (!this.moving) {
      if (++this.streak < MOTION_FRAMES) return;
      this.moving = true;
      this.skip = SETTLE;
      this.times = [];
      return;
    }
    if (this.skip > 0) {
      this.skip--;
      return;
    }
    this.times.push(dt);
    if (this.times.length >= WINDOW) this.decide();
  }

  /** Time without a changed frame after which the adapter calls rest(). */
  get restAfterMs(): number {
    return Math.max(REST_AFTER_MS, 2 * this.pace);
  }

  /** Call when nothing changed for restAfterMs. */
  rest(): void {
    this.moving = false;
    this.streak = 0;
    // A window that the pause cut short says nothing.
    this.times = [];
  }

  private decide(): void {
    const sorted = [...this.times].sort((a, b) => a - b);
    const median = sorted[sorted.length >> 1];
    this.times = [];
    this.skip = SETTLE;
    if (this.trial) {
      const { lever, before } = this.trial;
      this.trial = null;
      if (median > before * (1 - WORTH)) {
        this.level[lever]--;
        this.useless[lever] = true;
        return;
      }
    }
    if (median > SLOW_MS) {
      this.calm = 0;
      const lever = this.nextLever();
      if (!lever) return;
      this.level[lever]++;
      this.trial = { lever, before: median };
      return;
    }
    if (median < FAST_MS && (this.level.scale > 0 || this.level.detail > 0)) {
      if (++this.calm < this.patience) return;
      this.calm = 0;
      this.patience = Math.min(this.patience * 2, 16);
      // Detail costs more to the eye than a softer moving picture, so it returns first.
      this.level[this.level.detail > 0 ? "detail" : "scale"]--;
      return;
    }
    this.calm = 0;
  }

  private nextLever(): Lever | null {
    if (!this.useless.scale && this.level.scale < SCALES.length - 1) return "scale";
    if (!this.useless.detail && this.level.detail < DETAILS.length - 1) return "detail";
    return null;
  }
}

/** Device pixels for the resting picture, capped so the buffers stay small. */
export function restScale(
  css: { width: number; height: number },
  dpr: number,
  maxMegapixels: number,
): number {
  const area = Math.max(1, css.width * css.height);
  return Math.max(1, Math.min(dpr, 2, Math.sqrt((maxMegapixels * 1e6) / area)));
}
