import { useEffect, useRef } from "react";
import type { HudBus } from "./hudBus";

interface Props {
  bus: HudBus;
  /** Sun azimuth in degrees, null at night. */
  sunAzimuth: number | null;
  onNorth: () => void;
  onRotate: (deg: number) => void;
}

/**
 * Compass ring (B-072): turns with the camera, shows the sun on the rim and the shadow
 * direction through the centre. Click resets north; the arrows turn the view by 45 degrees.
 */
export function Compass({ bus, sunAzimuth, onNorth, onRotate }: Props) {
  const ring = useRef<SVGGElement>(null);
  const label = useRef<HTMLSpanElement>(null);
  useEffect(
    () =>
      bus.subscribe((h) => {
        ring.current?.setAttribute("transform", `rotate(${-h.heading} 50 50)`);
        if (label.current) label.current.textContent = `${Math.round(((h.heading % 360) + 360) % 360)}°`;
      }),
    [bus],
  );
  const sun = sunAzimuth !== null ? (sunAzimuth * Math.PI) / 180 : null;
  const sx = sun !== null ? 50 + Math.sin(sun) * 38 : 0;
  const sy = sun !== null ? 50 - Math.cos(sun) * 38 : 0;
  return (
    <div className="compass">
      <button
        type="button"
        className="compass-dial"
        onClick={onNorth}
        aria-label="Norden nach oben drehen"
        title="Norden nach oben (N)"
      >
        <svg viewBox="0 0 100 100" aria-hidden="true">
          <circle cx="50" cy="50" r="47" className="c-bg" />
          <g ref={ring}>
            {Array.from({ length: 36 }, (_, i) => (
              <line
                key={i}
                x1="50"
                y1={i % 9 === 0 ? 6 : 7.5}
                x2="50"
                y2={i % 9 === 0 ? 14 : 11}
                className={i % 9 === 0 ? "c-tick major" : "c-tick"}
                transform={`rotate(${i * 10} 50 50)`}
              />
            ))}
            {sun !== null && (
              <>
                <line x1={sx} y1={sy} x2={100 - sx} y2={100 - sy} className="c-shadow" />
                <circle cx={sx} cy={sy} r="7" className="c-sun" />
              </>
            )}
            <path d="M50 17 L56 30 L50 27 L44 30 Z" className="c-north" />
            <text x="50" y="40" className="c-n">
              N
            </text>
            <text x="50" y="87" className="c-l">
              S
            </text>
            <text x="83" y="54" className="c-l">
              O
            </text>
            <text x="17" y="54" className="c-l">
              W
            </text>
          </g>
          <path d="M50 2 L53.5 8 L46.5 8 Z" className="c-pointer" />
        </svg>
        <span className="compass-deg" ref={label} />
      </button>
      <div className="compass-turn">
        <button
          type="button"
          aria-label="Nach links drehen"
          title="Links drehen (Q)"
          onClick={() => onRotate(-45)}
        >
          ↺
        </button>
        <button
          type="button"
          aria-label="Nach rechts drehen"
          title="Rechts drehen (E)"
          onClick={() => onRotate(45)}
        >
          ↻
        </button>
      </div>
    </div>
  );
}
