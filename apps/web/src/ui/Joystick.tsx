import { useRef, useState } from "react";

interface Props {
  /** Stick position, x right and y forward in -1..1; called on every move and with 0, 0 on release. */
  onChange: (x: number, y: number) => void;
}

/** Thumb stick for walking on touch screens (street mode, B-072). */
export function Joystick({ onChange }: Props) {
  const base = useRef<HTMLDivElement>(null);
  const [knob, setKnob] = useState<[number, number]>([0, 0]);
  const active = useRef<number | null>(null);

  const move = (e: React.PointerEvent) => {
    const b = base.current;
    if (!b || active.current !== e.pointerId) return;
    const r = b.getBoundingClientRect();
    const radius = r.width / 2;
    let dx = e.clientX - (r.left + radius);
    let dy = e.clientY - (r.top + radius);
    const len = Math.hypot(dx, dy);
    if (len > radius) {
      dx = (dx / len) * radius;
      dy = (dy / len) * radius;
    }
    setKnob([dx, dy]);
    onChange(dx / radius, -dy / radius);
  };
  const end = () => {
    active.current = null;
    setKnob([0, 0]);
    onChange(0, 0);
  };

  return (
    <div
      className="joystick"
      ref={base}
      aria-label="Gehen: Daumen in eine Richtung schieben"
      role="application"
      onPointerDown={(e) => {
        active.current = e.pointerId;
        e.currentTarget.setPointerCapture(e.pointerId);
        move(e);
      }}
      onPointerMove={move}
      onPointerUp={end}
      onPointerCancel={end}
    >
      <div className="joystick-knob" style={{ transform: `translate(${knob[0]}px, ${knob[1]}px)` }} />
    </div>
  );
}
