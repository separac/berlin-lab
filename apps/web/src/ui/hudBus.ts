import type { CameraHud } from "../viewer/ViewerAdapter";

/**
 * Camera state for compass and minimap, pushed from the render loop. The HUD draws
 * straight into the DOM and a canvas, so a moving camera never re-renders React (rule 1).
 */
export class HudBus {
  private listeners = new Set<(h: CameraHud) => void>();
  last: CameraHud | null = null;

  subscribe(cb: (h: CameraHud) => void): () => void {
    this.listeners.add(cb);
    if (this.last) cb(this.last);
    return () => this.listeners.delete(cb);
  }

  emit(h: CameraHud): void {
    this.last = h;
    for (const cb of this.listeners) cb(h);
  }
}
