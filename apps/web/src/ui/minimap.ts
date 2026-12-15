/**
 * Geometry of the minimap (B-072): a north-up map in metres around the data area,
 * with a few landmarks and a simplified Spree for orientation. Pure, so it is tested.
 */

export interface MapFrame {
  lon: number;
  lat: number;
  /** Half the side of the shown square in metres. */
  radius: number;
}

const M_PER_DEG_LAT = 110_574;

/** lon/lat to minimap pixels (x right, y down) for a square map of `size` pixels. */
export function project(frame: MapFrame, size: number, lon: number, lat: number): [number, number] {
  const mx = (lon - frame.lon) * 111_320 * Math.cos((frame.lat * Math.PI) / 180);
  const my = (lat - frame.lat) * M_PER_DEG_LAT;
  const s = size / (2 * frame.radius);
  return [size / 2 + mx * s, size / 2 - my * s];
}

/** Minimap pixels back to lon/lat (click to fly there). */
export function unproject(frame: MapFrame, size: number, x: number, y: number): [number, number] {
  const s = size / (2 * frame.radius);
  const mx = (x - size / 2) / s;
  const my = (size / 2 - y) / s;
  return [frame.lon + mx / (111_320 * Math.cos((frame.lat * Math.PI) / 180)), frame.lat + my / M_PER_DEG_LAT];
}

/** Square around the data with some margin; never smaller than 2.4 km across. */
export function frameFor(extent: MapFrame | null, fallback: MapFrame): MapFrame {
  if (!extent) return fallback;
  return { lon: extent.lon, lat: extent.lat, radius: Math.max(1200, extent.radius * 0.8) };
}

export const LANDMARKS: { name: string; short: string; lon: number; lat: number }[] = [
  { name: "Fernsehturm", short: "Fernsehturm", lon: 13.40942, lat: 52.52082 },
  { name: "Museumsinsel", short: "Museumsinsel", lon: 13.3986, lat: 52.5194 },
  { name: "Brandenburger Tor", short: "Brandenb. Tor", lon: 13.3777, lat: 52.51627 },
  { name: "Reichstag", short: "Reichstag", lon: 13.37618, lat: 52.51862 },
  { name: "Alexanderplatz", short: "Alex", lon: 13.4132, lat: 52.5219 },
  { name: "Gendarmenmarkt", short: "Gendarmenmarkt", lon: 13.3926, lat: 52.5137 },
  { name: "Potsdamer Platz", short: "Potsdamer Pl.", lon: 13.3761, lat: 52.5096 },
];

/** Spree through the centre, simplified to a few bridges (orientation, not a survey). */
export const SPREE: [number, number][] = [
  [13.4458, 52.5019],
  [13.429, 52.5085],
  [13.4183, 52.5139],
  [13.411, 52.5135],
  [13.4064, 52.5146],
  [13.404, 52.517],
  [13.4012, 52.5197],
  [13.4005, 52.5219],
  [13.3955, 52.5226],
  [13.3925, 52.5222],
  [13.3884, 52.52],
  [13.3858, 52.5193],
  [13.3802, 52.5195],
  [13.3757, 52.5203],
  [13.3717, 52.5213],
  [13.3687, 52.5217],
  [13.362, 52.52],
];
