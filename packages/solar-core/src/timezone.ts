/**
 * Convert a wall-clock time in an IANA time zone (default Europe/Berlin) to an
 * absolute instant. Handles daylight saving time:
 * - non-existent times (spring forward, e.g. 02:30 on the last Sunday of March)
 *   are shifted forward by the gap, like most calendar apps do;
 * - ambiguous times (fall back) resolve to the earlier instant (summer time).
 */
export interface WallClock {
  year: number;
  month: number; // 1-12
  day: number;
  hour: number;
  minute?: number;
}

function offsetMinutes(instant: number, timeZone: string): number {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).formatToParts(new Date(instant));
  const get = (t: string) => Number(parts.find((p) => p.type === t)?.value);
  const asUtc = Date.UTC(
    get("year"),
    get("month") - 1,
    get("day"),
    get("hour"),
    get("minute"),
    get("second"),
  );
  return Math.round((asUtc - instant) / 60000);
}

export function fromWallClock(w: WallClock, timeZone = "Europe/Berlin"): Date {
  const naive = Date.UTC(w.year, w.month - 1, w.day, w.hour, w.minute ?? 0);
  // Candidate offsets around the wall-clock time; pick the earliest matching one.
  const halfDay = 864e5 / 2;
  const offsets = [
    ...new Set([offsetMinutes(naive - halfDay, timeZone), offsetMinutes(naive + halfDay, timeZone)]),
  ].sort((a, b) => b - a);
  for (const off of offsets) {
    const instant = naive - off * 60000;
    if (offsetMinutes(instant, timeZone) === off) return new Date(instant);
  }
  // Non-existent local time (spring forward): interpreting it with the
  // smaller (pre-transition) offset shifts it forward by the gap.
  return new Date(naive - Math.min(...offsets) * 60000);
}
