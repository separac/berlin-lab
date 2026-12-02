"""Reference sun positions from pvlib (NREL SPA) for the SolarCore tests (E4, B-009).

Writes hourly values for one year at one location as compact JSON. SolarCore must
match these within 0.01 degrees in azimuth and elevation (Gate M0, point 2).

Usage:
  python -m berlin_lab_pipeline.solar_reference --year 2026 \
      --out packages/solar-core/test/fixtures/pvlib-reference.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from berlin_lab_pipeline import MUSEUMSINSEL, REPO_ROOT

DEFAULT_OUT = REPO_ROOT / "packages" / "solar-core" / "test" / "fixtures" / "pvlib-reference.json"


def build(year: int, lat: float, lon: float, elevation_m: float,
          pressure_pa: float = 101325.0, temperature_c: float = 12.0) -> dict:
    import pandas as pd
    import pvlib
    from pvlib import spa

    times = pd.date_range(f"{year}-01-01T00:00:00Z", f"{year}-12-31T23:00:00Z", freq="1h")
    delta_t = float(spa.calculate_deltat(year, 6))
    pos = pvlib.solarposition.spa_python(
        times, lat, lon, altitude=elevation_m, pressure=pressure_pa,
        temperature=temperature_c, delta_t=delta_t,
    )
    rows = [
        [int(t.timestamp()), round(float(r.azimuth), 6), round(float(r.elevation), 6),
         round(float(r.apparent_elevation), 6)]
        for t, r in pos.iterrows()
    ]
    return {
        "source": f"pvlib {pvlib.__version__} spa_python (NREL SPA)",
        "location": {"lat": lat, "lon": lon, "elevation_m": elevation_m},
        "pressure_pa": pressure_pa,
        "temperature_c": temperature_c,
        "delta_t_s": delta_t,
        "columns": ["unix_utc_s", "azimuth_deg", "elevation_deg", "apparent_elevation_deg"],
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--year", type=int, default=2026)
    p.add_argument("--lat", type=float, default=MUSEUMSINSEL["lat"])
    p.add_argument("--lon", type=float, default=MUSEUMSINSEL["lon"])
    p.add_argument("--elevation", type=float, default=MUSEUMSINSEL["elevation_m"])
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    a = p.parse_args(argv)
    data = build(a.year, a.lat, a.lon, a.elevation)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {len(data['rows'])} rows to {a.out}")


if __name__ == "__main__":
    main()
