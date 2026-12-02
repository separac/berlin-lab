"""Georeferencing chain and pass-point check (B-043, D-023, E-GEO).

Berlin data: ETRS89 / UTM 33N (EPSG:25833) with DHHN2016 normal heights (EPSG:7837).
Renderers want WGS84 ellipsoidal heights (EPSG:4979) or ECEF (EPSG:4978). The
difference in Berlin is roughly 40 m and needs the BKG quasigeoid GCG2016
(PROJ grid ``de_bkg_gcg2016.tif``).

Without that grid PROJ silently falls back to a "ballpark" vertical transformation
that ignores the geoid. This module refuses that fallback unless explicitly allowed.

Usage:
  bl-georef check                         # show the transformation in use
  bl-georef passpoints points.csv --out benchmarks/georef.json

Get the grid once (needs network):  pyproj sync --file de_bkg_gcg2016.tif
or allow on-demand download:        export PROJ_NETWORK=ON
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

SRC_CRS = "EPSG:25833+7837"  # ETRS89 / UTM 33N + DHHN2016 height
GEO3D_CRS = "EPSG:4979"  # WGS 84 lon/lat/ellipsoidal height
ECEF_CRS = "EPSG:4978"
GRID = "de_bkg_gcg2016.tif"


class BallparkTransformationError(RuntimeError):
    pass


@dataclass
class Chain:
    to_geo3d: object  # pyproj.Transformer
    to_ecef: object
    description: str
    ballpark: bool


def build_chain(allow_ballpark: bool = False) -> Chain:
    """Return transformers EPSG:25833+7837 -> EPSG:4979 and -> EPSG:4978.

    Raises BallparkTransformationError when the GCG2016 grid is not available and
    allow_ballpark is False.
    """
    from pyproj import Transformer
    from pyproj.transformer import TransformerGroup

    group = TransformerGroup(SRC_CRS, GEO3D_CRS, always_xy=True)
    best = group.transformers[0]
    ballpark = "ballpark vertical" in best.description.lower() or not group.best_available
    if ballpark and not allow_ballpark:
        raise BallparkTransformationError(
            "Best transformation is not available: the GCG2016 geoid grid is missing, PROJ would "
            "ignore the ~40 m geoid height. Install it with `pyproj sync --file "
            f"{GRID}` or set PROJ_NETWORK=ON. Current fallback: {best.description}"
        )
    geo_to_ecef = Transformer.from_crs(GEO3D_CRS, ECEF_CRS, always_xy=True)

    class _ToEcef:
        def transform(self, e, n, h):
            lon, lat, hell = best.transform(e, n, h)
            return geo_to_ecef.transform(lon, lat, hell)

    return Chain(best, _ToEcef(), best.description, ballpark)


def geoid_separation(chain: Chain, e: float = 391350.0, n: float = 5819980.0) -> float:
    """Ellipsoidal minus normal height at a point (Museumsinsel by default), in metres."""
    _, _, h = chain.to_geo3d.transform(e, n, 0.0)
    return float(h)


# --- pass points -----------------------------------------------------------------------------

@dataclass
class PassPoint:
    id: str
    source: str  # mesh | lod2 | official
    e: float
    n: float
    h: float


def read_passpoints(path: Path) -> list[PassPoint]:
    """CSV with header: id,source,e,n,h[,note] in EPSG:25833 + DHHN2016."""
    with path.open(newline="", encoding="utf-8") as fh:
        return [
            PassPoint(r["id"].strip(), r["source"].strip().lower(), float(r["e"]), float(r["n"]),
                      float(r["h"]))
            for r in csv.DictReader(fh)
        ]


def compare(points: list[PassPoint], a: str, b: str) -> dict:
    """Horizontal and vertical offsets between two sources for points present in both."""
    pa = {p.id: p for p in points if p.source == a}
    pb = {p.id: p for p in points if p.source == b}
    rows = []
    for pid in sorted(pa.keys() & pb.keys()):
        p, q = pa[pid], pb[pid]
        rows.append({
            "id": pid,
            "horizontal_m": round(math.hypot(p.e - q.e, p.n - q.n), 3),
            "vertical_m": round(p.h - q.h, 3),
        })
    if not rows:
        return {"pair": f"{a}-{b}", "n": 0}
    hz = [r["horizontal_m"] for r in rows]
    vt = [abs(r["vertical_m"]) for r in rows]
    return {
        "pair": f"{a}-{b}",
        "n": len(rows),
        "horizontal_median_m": round(statistics.median(hz), 3),
        "horizontal_max_m": max(hz),
        "vertical_abs_median_m": round(statistics.median(vt), 3),
        "vertical_abs_max_m": max(vt),
        "points": rows,
    }


def gate(result: dict, limit_m: float = 0.5, min_points: int = 5) -> bool:
    """Gate M0, point 1: median offset <= 0.5 m horizontally and vertically at >= 5 points."""
    return (
        result.get("n", 0) >= min_points
        and result["horizontal_median_m"] <= limit_m
        and result["vertical_abs_median_m"] <= limit_m
    )


def passpoint_report(points: list[PassPoint]) -> dict:
    pairs = [compare(points, a, b) for a, b in (("mesh", "lod2"), ("mesh", "official"),
                                               ("lod2", "official"))]
    main_pair = pairs[0]
    return {
        "schema": "berlin-lab/georef@1",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "crs": SRC_CRS,
        "gate_m0_point1": {"pair": "mesh-lod2", "limit_m": 0.5, "min_points": 5,
                           "passed": gate(main_pair) if main_pair["n"] else False},
        "pairs": pairs,
    }


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="print the transformation chain and the geoid separation")
    c.add_argument("--allow-ballpark", action="store_true")
    pp = sub.add_parser("passpoints", help="compare mesh, LoD2 and official pass points")
    pp.add_argument("csv", type=Path)
    pp.add_argument("--out", type=Path)
    a = p.parse_args(argv)

    if a.cmd == "check":
        import pyproj

        try:
            chain = build_chain(allow_ballpark=a.allow_ballpark)
        except BallparkTransformationError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            sys.exit(2)
        print(f"pyproj {pyproj.__version__}, PROJ {pyproj.proj_version_str}")
        print(f"transformation: {chain.description}")
        print(f"ballpark: {chain.ballpark}")
        sep = geoid_separation(chain)
        print(f"geoid separation at Museumsinsel: {sep:.3f} m (expected about 40 m)")
        return

    report = passpoint_report(read_passpoints(a.csv))
    text = json.dumps(report, indent=2)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
