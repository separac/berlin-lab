/**
 * TT - UT in seconds, polynomial approximation by Espenak & Meeus (NASA),
 * the same one pvlib uses (pvlib.spa.calculate_deltat). Valid 2005-2050.
 * For the ephemeris part of SPA an error of a few seconds is negligible.
 */
export function deltaT(year: number, month: number): number {
  const y = year + (month - 0.5) / 12;
  if (year >= 2005 && year < 2050) {
    const t = y - 2000;
    return 62.92 + 0.32217 * t + 0.005589 * t * t;
  }
  if (year >= 1986 && year < 2005) {
    const t = y - 2000;
    return (
      63.86 +
      0.3345 * t -
      0.060374 * t ** 2 +
      0.0017275 * t ** 3 +
      0.000651814 * t ** 4 +
      0.00002373599 * t ** 5
    );
  }
  if (year >= 2050 && year < 2150) {
    return -20 + 32 * ((y - 1820) / 100) ** 2 - 0.5628 * (2150 - y);
  }
  throw new RangeError(`deltaT: year ${year} outside supported range 1986-2149`);
}
