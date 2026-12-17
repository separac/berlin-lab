import { useEffect, useRef } from "react";
import type { CameraHud } from "../viewer/ViewerAdapter";
import type { HudBus } from "./hudBus";
import { LANDMARKS, project, SPREE, unproject, type MapFrame } from "./minimapGeometry";

interface Props {
  bus: HudBus;
  frame: MapFrame;
  sunAzimuth: number | null;
  /** Tapped point [lon, lat] or null. */
  marker: [number, number] | null;
  onPick: (lon: number, lat: number) => void;
}

/** Below this many milliseconds between two camera updates the map is not drawn again. */
const REDRAW_MS = 60;

/**
 * Minimap (B-072), north up like in a strategy game: data area, Spree and landmarks,
 * the ground outline of the view and the camera. A click moves the view there.
 */
export function Minimap({ bus, frame, sunAzimuth, marker, onPick }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const state = useRef({ frame, sunAzimuth, marker });

  useEffect(() => {
    let last = 0;
    let pending: CameraHud | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const draw = (h: CameraHud) => {
      const c = canvas.current;
      if (!c) return;
      const size = c.clientWidth;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      if (c.width !== Math.round(size * dpr)) {
        c.width = Math.round(size * dpr);
        c.height = Math.round(size * dpr);
      }
      const g = c.getContext("2d");
      if (!g) return;
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      paint(g, size, h, state.current);
    };
    const off = bus.subscribe((h) => {
      const now = performance.now();
      if (now - last >= REDRAW_MS) {
        last = now;
        draw(h);
        return;
      }
      pending = h;
      timer ??= setTimeout(() => {
        timer = null;
        last = performance.now();
        if (pending) draw(pending);
      }, REDRAW_MS);
    });
    return () => {
      off();
      if (timer) clearTimeout(timer);
    };
  }, [bus]);

  // Redraw at once when sun, marker or frame change while the camera rests.
  useEffect(() => {
    state.current = { frame, sunAzimuth, marker };
    const c = canvas.current;
    const g = c?.getContext("2d");
    if (c && g && bus.last) {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      paint(g, c.clientWidth, bus.last, state.current);
    }
  }, [bus, frame, sunAzimuth, marker]);

  return (
    <div className="minimap">
      <canvas
        ref={canvas}
        aria-label="Übersichtskarte: tippen, um dorthin zu schauen"
        role="img"
        onClick={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          const [lon, lat] = unproject(frame, r.width, e.clientX - r.left, e.clientY - r.top);
          onPick(lon, lat);
        }}
      />
      <span className="minimap-n" aria-hidden="true">
        N
      </span>
    </div>
  );
}

function paint(
  g: CanvasRenderingContext2D,
  size: number,
  h: CameraHud,
  s: { frame: MapFrame; sunAzimuth: number | null; marker: [number, number] | null },
): void {
  const P = (lon: number, lat: number) => project(s.frame, size, lon, lat);
  g.clearRect(0, 0, size, size);

  // rings every 500 m around the centre
  g.strokeStyle = "rgba(255,255,255,0.06)";
  g.lineWidth = 1;
  const pxPerM = size / (2 * s.frame.radius);
  for (let r = 500; r < s.frame.radius * 1.5; r += 500) {
    g.beginPath();
    g.arc(size / 2, size / 2, r * pxPerM, 0, Math.PI * 2);
    g.stroke();
  }

  // Spree
  g.strokeStyle = "rgba(96,165,250,0.55)";
  g.lineWidth = Math.max(2, 22 * pxPerM);
  g.lineCap = "round";
  g.lineJoin = "round";
  g.beginPath();
  SPREE.forEach(([lon, lat], i) => {
    const [x, y] = P(lon, lat);
    if (i === 0) g.moveTo(x, y);
    else g.lineTo(x, y);
  });
  g.stroke();

  // landmarks
  g.font = "600 9px system-ui, -apple-system, sans-serif";
  g.textAlign = "center";
  for (const l of LANDMARKS) {
    const [x, y] = P(l.lon, l.lat);
    if (x < -20 || y < -20 || x > size + 20 || y > size + 20) continue;
    g.fillStyle = "rgba(255,255,255,0.55)";
    g.beginPath();
    g.arc(x, y, 2, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = "rgba(255,255,255,0.5)";
    g.fillText(l.short, x, y - 5);
  }

  // view outline
  if (h.footprint.length >= 3) {
    g.beginPath();
    h.footprint.forEach(([lon, lat], i) => {
      const [x, y] = P(lon, lat);
      if (i === 0) g.moveTo(x, y);
      else g.lineTo(x, y);
    });
    g.closePath();
    g.fillStyle = "rgba(255,181,71,0.16)";
    g.fill();
    g.strokeStyle = "rgba(255,181,71,0.8)";
    g.lineWidth = 1.2;
    g.stroke();
  }

  // tapped point
  if (s.marker) {
    const [x, y] = P(s.marker[0], s.marker[1]);
    g.fillStyle = "#ffb547";
    g.strokeStyle = "#000";
    g.lineWidth = 1.5;
    g.beginPath();
    g.arc(x, y, 4, 0, Math.PI * 2);
    g.fill();
    g.stroke();
  }

  // camera: dot with a heading wedge
  const [cx, cy] = P(h.lon, h.lat);
  const a = (h.heading * Math.PI) / 180;
  g.save();
  g.translate(Math.min(size - 6, Math.max(6, cx)), Math.min(size - 6, Math.max(6, cy)));
  g.rotate(a);
  g.fillStyle = "#fff";
  g.beginPath();
  g.moveTo(0, -9);
  g.lineTo(5.5, 5);
  g.lineTo(0, 2.5);
  g.lineTo(-5.5, 5);
  g.closePath();
  g.shadowColor = "rgba(0,0,0,0.6)";
  g.shadowBlur = 4;
  g.fill();
  g.restore();

  // sun on the rim
  if (s.sunAzimuth !== null) {
    const sa = (s.sunAzimuth * Math.PI) / 180;
    const r = size / 2 - 9;
    const x = size / 2 + Math.sin(sa) * r;
    const y = size / 2 - Math.cos(sa) * r;
    g.fillStyle = "#ffb547";
    g.shadowColor = "rgba(255,181,71,0.9)";
    g.shadowBlur = 8;
    g.beginPath();
    g.arc(x, y, 4.5, 0, Math.PI * 2);
    g.fill();
    g.shadowBlur = 0;
  }
}
