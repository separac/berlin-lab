import { formatClock, formatDuration, isSunny, type Exposure, type Timeline } from "./sunTimeline";

const COLOURS: Record<Exposure, string> = {
  night: "#1b2030",
  sun: "#ffb547",
  bare: "#ffe0a3",
  tree: "#3f7d3a",
  building: "#4a5363",
};

const NOW_LABEL: Record<Exposure, string> = {
  night: "Sonne unter dem Horizont",
  sun: "Sonne",
  bare: "Sonne durch kahle Äste",
  tree: "Schatten von einem Baum",
  building: "Schatten von einem Gebäude",
};

interface Props {
  timeline: Timeline;
  /** Date in words, e.g. "21. Juni". */
  dayLabel: string;
  /** Current time of the scene, minutes after midnight. */
  minutes: number;
  leaves: boolean;
  onSeek: (minutes: number) => void;
  onClose: () => void;
}

/**
 * When the sun reaches the tapped point on the chosen day (B-026, D-031).
 * The bar spans sunrise to sunset plus half an hour; tapping it sets the time.
 */
export function SunCard({ timeline: t, dayLabel, minutes, leaves, onSeek, onClose }: Props) {
  if (t.sunrise === null || t.sunset === null) {
    return (
      <div className="suncard">
        <div className="row">
          <strong>Kein Sonnenaufgang an diesem Tag</strong>
          <button type="button" className="close" aria-label="Ort schließen" onClick={onClose}>
            ×
          </button>
        </div>
      </div>
    );
  }
  const from = Math.max(0, t.sunrise - 30);
  const to = Math.min(24 * 60, t.sunset + 30);
  const span = to - from;
  const now = t.samples[Math.min(t.samples.length - 1, Math.floor(minutes / t.stepMin))]?.exposure ?? "night";
  const shown = t.sunny.slice(0, 4).map(([a, b]) => `${formatClock(a)}–${formatClock(b)}`);
  const hours = [];
  for (let h = Math.ceil(from / 60); h * 60 <= to; h++) if (h % 3 === 0) hours.push(h);

  return (
    <div className="suncard">
      <div className="row head">
        <span className="headline">
          <strong>{formatDuration(t.sunMinutes)} Sonne</strong> hier am {dayLabel}
          <span className="sub"> · von {formatDuration(t.daylightMinutes)} Tageslicht</span>
        </span>
        <button type="button" className="close" aria-label="Ort schließen" onClick={onClose}>
          ×
        </button>
      </div>
      <svg
        className="sunbar"
        viewBox={`${from} 0 ${span} 30`}
        preserveAspectRatio="none"
        role="img"
        aria-label={`Sonne von ${shown.join(", ") || "nie"}`}
        onClick={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          onSeek(from + ((e.clientX - r.left) / r.width) * span);
        }}
      >
        {t.samples
          .filter((s) => s.minute + t.stepMin > from && s.minute < to)
          .map((s) => (
            <rect
              key={s.minute}
              x={s.minute}
              y={isSunny(s.exposure) ? 0 : 6}
              width={t.stepMin + 0.5}
              height={isSunny(s.exposure) ? 22 : 16}
              fill={COLOURS[s.exposure]}
            />
          ))}
        {hours.map((h) => (
          <line
            key={h}
            x1={h * 60}
            x2={h * 60}
            y1={22}
            y2={30}
            stroke="rgba(255,255,255,0.35)"
            strokeWidth={span / 400}
          />
        ))}
        <line x1={minutes} x2={minutes} y1={0} y2={30} stroke="#fff" strokeWidth={span / 250} />
      </svg>
      <div className="ticks" aria-hidden="true">
        {hours.map((h) => (
          <span key={h} style={{ left: `${((h * 60 - from) / span) * 100}%` }}>
            {h}
          </span>
        ))}
      </div>
      <div className="row small">
        <span>
          {shown.length
            ? `Sonnig ${shown.join(" · ")}${t.sunny.length > 4 ? " …" : ""}`
            : "Heute keine direkte Sonne"}
        </span>
      </div>
      <div className="row small">
        <span>
          Jetzt ({formatClock(minutes)}): {NOW_LABEL[now]}
          {!leaves && t.bareMinutes > 0 && ` · davon ${formatDuration(t.bareMinutes)} durch kahle Äste`}
        </span>
      </div>
      <div className="row small legend">
        <span>
          <i style={{ background: COLOURS.sun }} /> Sonne
        </span>
        {!leaves && (
          <span>
            <i style={{ background: COLOURS.bare }} /> durch kahle Äste
          </span>
        )}
        <span>
          <i style={{ background: COLOURS.tree }} /> Baum
        </span>
        <span>
          <i style={{ background: COLOURS.building }} /> Gebäude
        </span>
      </div>
      <details className="small note">
        <summary>Berechnet, nicht gemessen (wie?)</summary>
        Aus amtlichen LoD2-Gebäuden, Bäume aus Baumkataster und Fotomesh, 5-Minuten-Schritte, 1 m über dem
        angetippten Punkt. Gebäude weiter als etwa 350 m fehlen, Kronenform ist geschätzt.
      </details>
    </div>
  );
}
