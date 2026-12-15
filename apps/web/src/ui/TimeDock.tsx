import { useEffect, useRef, useState } from "react";
import type { SunPosition } from "@berlin-lab/solar-core";
import { sunLook } from "../viewer/sunLook";
import { compassName, dayGradient, type DayCurve } from "./daylight";
import { IconCalendar, IconPause, IconPlay } from "./icons";

export interface QuickDay {
  label: string;
  day: string;
  /** Also set the time, for the fixed test scenes. */
  minutes?: number;
}

interface Props {
  day: string;
  minutes: number;
  sun: SunPosition | null;
  curve: DayCurve;
  playing: boolean;
  speed: number;
  days: QuickDay[];
  scenes: QuickDay[];
  onMinutes: (m: number) => void;
  onDay: (day: string, minutes?: number) => void;
  onPlay: () => void;
  onSpeed: () => void;
}

export function clock(minutes: number): string {
  const m = Math.round(minutes);
  return `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

/** "21. Juni 2026" */
function longDay(day: string): string {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("de-DE", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

/**
 * Time dock (B-072): play button, clock with sun state, and a slider whose track is the
 * day's own light (night, blue hour, golden hour, day) with sunrise and sunset marked.
 */
export function TimeDock(p: Props) {
  const [dateOpen, setDateOpen] = useState(false);
  const popover = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!dateOpen) return;
    const close = (e: PointerEvent) => {
      if (popover.current && !popover.current.contains(e.target as Node)) setDateOpen(false);
    };
    window.addEventListener("pointerdown", close);
    return () => window.removeEventListener("pointerdown", close);
  }, [dateOpen]);

  const shown = Math.round(p.minutes);
  const up = (p.sun?.apparentElevation ?? -90) > -0.833;
  const pct = (m: number) => `${(m / (24 * 60)) * 100}%`;
  return (
    <div className="dock" role="group" aria-label="Datum und Uhrzeit">
      <div className="dock-main">
        <button
          type="button"
          className="dock-play"
          aria-label={p.playing ? "Tagesablauf anhalten" : "Tagesablauf abspielen"}
          title="Tagesablauf (Leertaste)"
          onClick={p.onPlay}
        >
          {p.playing ? <IconPause /> : <IconPlay />}
        </button>
        <div className="dock-clock">
          <strong>{clock(shown)}</strong>
          {p.sun && (
            <span className="dock-sun">
              <i className={up ? "dot sun" : "dot moon"} />
              {sunLook(p.sun.elevation).phase}
              {up && (
                <span className="dock-sun-num">
                  {" "}
                  · {p.sun.elevation.toFixed(0)}° {compassName(p.sun.azimuth)}
                </span>
              )}
            </span>
          )}
        </div>
        <div className="dock-spacer" />
        {p.playing && (
          <button type="button" className="dock-speed" onClick={p.onSpeed} title="Tempo des Tagesablaufs">
            {p.speed}×
          </button>
        )}
        <div className="dock-date" ref={popover}>
          <button
            type="button"
            className="dock-date-btn"
            aria-expanded={dateOpen}
            onClick={() => setDateOpen((o) => !o)}
          >
            <IconCalendar />
            <span>{longDay(p.day)}</span>
          </button>
          {dateOpen && (
            <div className="popover date-pop">
              <label className="micro" htmlFor="bl-date">
                Datum
              </label>
              <input
                id="bl-date"
                type="date"
                value={p.day}
                onChange={(e) => e.target.value && p.onDay(e.target.value)}
              />
              <div className="micro">Jahreszeiten</div>
              <div className="chips">
                {p.days.map((d) => (
                  <button
                    key={d.label}
                    type="button"
                    className={`chip${p.day === d.day ? " on" : ""}`}
                    aria-pressed={p.day === d.day}
                    onClick={() => p.onDay(d.day, d.minutes)}
                  >
                    {d.label}
                  </button>
                ))}
              </div>
              <div className="micro">Testszenen (Vergleichsbilder)</div>
              <div className="chips">
                {p.scenes.map((d) => {
                  const on = p.day === d.day && d.minutes === shown;
                  return (
                    <button
                      key={d.label}
                      type="button"
                      className={`chip${on ? " on" : ""}`}
                      aria-pressed={on}
                      onClick={() => {
                        p.onDay(d.day, d.minutes);
                        setDateOpen(false);
                      }}
                    >
                      {d.label}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>
      <div className="dock-track">
        <div className="dock-sky" style={{ background: dayGradient(p.curve) }} />
        {p.curve.sunrise !== null && (
          <span className="dock-mark rise" style={{ left: pct(p.curve.sunrise) }}>
            <b>↑</b> {clock(p.curve.sunrise)}
          </span>
        )}
        {p.curve.sunset !== null && (
          <span className="dock-mark set" style={{ left: pct(p.curve.sunset) }}>
            <b>↓</b> {clock(p.curve.sunset)}
          </span>
        )}
        <input
          type="range"
          min={0}
          max={24 * 60 - 1}
          step={1}
          value={shown}
          aria-label="Uhrzeit"
          aria-valuetext={`${clock(shown)} Uhr`}
          onChange={(e) => p.onMinutes(Number(e.target.value))}
        />
        <div className="dock-hours" aria-hidden="true">
          {[0, 6, 12, 18, 24].map((h) => (
            <span key={h} style={{ left: pct(h * 60) }}>
              {h}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
