/**
 * NREL Solar Position Algorithm (Reda & Andreas 2004, NREL/TP-560-34302).
 * Straight port of the reference implementation as used by pvlib, so that
 * SolarCore and the pvlib reference agree to numerical noise.
 */
import {
  B0,
  B1,
  L0,
  L1,
  L2,
  L3,
  L4,
  L5,
  NUTATION_ABCD,
  NUTATION_Y,
  R0,
  R1,
  R2,
  R3,
  R4,
  type Term,
} from "./spaTables";

const DEG = Math.PI / 180;
const rad = (d: number) => d * DEG;
const deg = (r: number) => r / DEG;
/** Python-style modulo (result has the sign of the divisor). */
const mod = (a: number, n: number) => ((a % n) + n) % n;

function series(terms: readonly Term[], x: number): number {
  let s = 0;
  for (const [a, b, c] of terms) s += a * Math.cos(b + c * x);
  return s;
}

export interface SpaInput {
  /** Seconds since 1970-01-01T00:00:00Z (UT). */
  unixSeconds: number;
  latitude: number;
  longitude: number;
  /** Observer height in metres. */
  elevation: number;
  /** Pressure in hPa (mbar). */
  pressure: number;
  /** Temperature in degrees Celsius. */
  temperature: number;
  /** TT - UT in seconds. */
  deltaT: number;
  /** Refraction at sunrise/sunset in degrees. */
  atmosRefract: number;
}

export interface SpaOutput {
  /** Degrees clockwise from north. */
  azimuth: number;
  /** Topocentric elevation without refraction (geometric), degrees. */
  elevation: number;
  /** Topocentric elevation including refraction, degrees. */
  apparentElevation: number;
  /** Equation of time in minutes. */
  equationOfTime: number;
}

export function spa(i: SpaInput): SpaOutput {
  const jd = i.unixSeconds / 86400 + 2440587.5;
  const jde = jd + i.deltaT / 86400;
  const jc = (jd - 2451545) / 36525;
  const jce = (jde - 2451545) / 36525;
  const jme = jce / 10;

  const R =
    (series(R0, jme) +
      series(R1, jme) * jme +
      series(R2, jme) * jme ** 2 +
      series(R3, jme) * jme ** 3 +
      series(R4, jme) * jme ** 4) /
    1e8;
  const Lrad =
    (series(L0, jme) +
      series(L1, jme) * jme +
      series(L2, jme) * jme ** 2 +
      series(L3, jme) * jme ** 3 +
      series(L4, jme) * jme ** 4 +
      series(L5, jme) * jme ** 5) /
    1e8;
  const L = mod(deg(Lrad), 360);
  const B = deg((series(B0, jme) + series(B1, jme) * jme) / 1e8);

  const theta = mod(L + 180, 360);
  const beta = -B;

  const x0 = 297.85036 + 445267.11148 * jce - 0.0019142 * jce ** 2 + jce ** 3 / 189474;
  const x1 = 357.52772 + 35999.05034 * jce - 0.0001603 * jce ** 2 - jce ** 3 / 300000;
  const x2 = 134.96298 + 477198.867398 * jce + 0.0086972 * jce ** 2 + jce ** 3 / 56250;
  const x3 = 93.27191 + 483202.017538 * jce - 0.0036825 * jce ** 2 + jce ** 3 / 327270;
  const x4 = 125.04452 - 1934.136261 * jce + 0.0020708 * jce ** 2 + jce ** 3 / 450000;

  let psiSum = 0;
  let epsSum = 0;
  for (let k = 0; k < NUTATION_Y.length; k++) {
    const y = NUTATION_Y[k];
    const [a, b, c, d] = NUTATION_ABCD[k];
    const arg = rad(y[0] * x0 + y[1] * x1 + y[2] * x2 + y[3] * x3 + y[4] * x4);
    psiSum += (a + b * jce) * Math.sin(arg);
    epsSum += (c + d * jce) * Math.cos(arg);
  }
  const deltaPsi = psiSum / 36000000;
  const deltaEps = epsSum / 36000000;

  const U = jme / 10;
  const e0 =
    84381.448 -
    4680.93 * U -
    1.55 * U ** 2 +
    1999.25 * U ** 3 -
    51.38 * U ** 4 -
    249.67 * U ** 5 -
    39.05 * U ** 6 +
    7.12 * U ** 7 +
    27.87 * U ** 8 +
    5.79 * U ** 9 +
    2.45 * U ** 10;
  const epsilon = e0 / 3600 + deltaEps;

  const deltaTau = -20.4898 / (3600 * R);
  const lambda = theta + deltaPsi + deltaTau;

  const v0 = mod(
    280.46061837 + 360.98564736629 * (jd - 2451545) + 0.000387933 * jc ** 2 - jc ** 3 / 38710000,
    360,
  );
  const v = v0 + deltaPsi * Math.cos(rad(epsilon));

  const lr = rad(lambda);
  const er = rad(epsilon);
  const alpha = mod(
    deg(Math.atan2(Math.sin(lr) * Math.cos(er) - Math.tan(rad(beta)) * Math.sin(er), Math.cos(lr))),
    360,
  );
  const delta = deg(
    Math.asin(Math.sin(rad(beta)) * Math.cos(er) + Math.cos(rad(beta)) * Math.sin(er) * Math.sin(lr)),
  );

  const M =
    280.4664567 +
    360007.6982779 * jme +
    0.03032028 * jme ** 2 +
    jme ** 3 / 49931 -
    jme ** 4 / 15300 -
    jme ** 5 / 2000000;
  let eot = mod(M - 0.0057183 - alpha + deltaPsi * Math.cos(er), 360) * 4;
  if (eot > 20) eot -= 1440;
  else if (eot < -20) eot += 1440;

  const H = mod(v + i.longitude - alpha, 360);
  const xi = 8.794 / (3600 * R);
  const u = Math.atan(0.99664719 * Math.tan(rad(i.latitude)));
  const x = Math.cos(u) + (i.elevation / 6378140) * Math.cos(rad(i.latitude));
  const y = 0.99664719 * Math.sin(u) + (i.elevation / 6378140) * Math.sin(rad(i.latitude));

  const xir = rad(xi);
  const Hr = rad(H);
  const dr = rad(delta);
  const deltaAlpha = deg(
    Math.atan2(-x * Math.sin(xir) * Math.sin(Hr), Math.cos(dr) - x * Math.sin(xir) * Math.cos(Hr)),
  );
  const deltaPrime = deg(
    Math.atan2(
      (Math.sin(dr) - y * Math.sin(xir)) * Math.cos(rad(deltaAlpha)),
      Math.cos(dr) - x * Math.sin(xir) * Math.cos(Hr),
    ),
  );
  const Hprime = H - deltaAlpha;

  const latr = rad(i.latitude);
  const dpr = rad(deltaPrime);
  const hpr = rad(Hprime);
  const e0Elev = deg(
    Math.asin(Math.sin(latr) * Math.sin(dpr) + Math.cos(latr) * Math.cos(dpr) * Math.cos(hpr)),
  );
  const deltaE =
    e0Elev >= -1 * (0.26667 + i.atmosRefract)
      ? (i.pressure / 1010) *
        (283 / (273 + i.temperature)) *
        (1.02 / (60 * Math.tan(rad(e0Elev + 10.3 / (e0Elev + 5.11)))))
      : 0;

  const gamma = mod(
    deg(Math.atan2(Math.sin(hpr), Math.cos(hpr) * Math.sin(latr) - Math.tan(dpr) * Math.cos(latr))),
    360,
  );
  const azimuth = mod(gamma + 180, 360);

  return { azimuth, elevation: e0Elev, apparentElevation: e0Elev + deltaE, equationOfTime: eot };
}
