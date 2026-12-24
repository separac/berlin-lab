#!/usr/bin/env python3
"""Error of the stored sun hours (E-AI-4): 12 days, 10 min steps, one byte, linear in between,
against rays every 2 minutes on the days furthest from a stored one. Random cells, fixed seed.

  python scripts/sunhours_check.py --lod2 LoD2_33_392_582*.xml --trees trees.json \
      --bbox 392690 5821824 393074 5822208 --out benchmarks/sunhours-error.json
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np
from berlin_lab_pipeline import sunhours as sh
from berlin_lab_pipeline.georef import build_chain

# 21 January and 21 June are stored days: they show the error of the encoding alone.
DAYS = [(1, 21), (2, 5), (3, 6), (4, 6), (5, 6), (6, 21), (7, 6), (8, 6), (9, 6), (10, 6),
        (11, 5), (12, 6)]


def on_days(days):
    """Stand-in for ``sunhours.datetime`` that moves the month's 21st to another day."""

    class Moved(datetime):
        def __new__(cls, year, month, day, **kw):
            return datetime(year, month, days[month - 1][1], **kw)

    return Moved


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--lod2", type=Path, nargs="+", required=True)
    p.add_argument("--trees", type=Path, required=True)
    p.add_argument("--bbox", type=float, nargs=4, required=True)
    p.add_argument("--limit", type=int, default=4000, help="number of random cells")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    a.cell, a.margin, a.lift, a.step = 1.0, 150.0, 0.3, 10.0
    chain = build_chain()
    buildings = sh.load_buildings(a.lod2, a.bbox, a.margin)
    trees = json.loads(a.trees.read_text())["trees"]

    def run():
        return sh.trace(a.bbox, buildings, trees, a, chain, log=lambda *_, **__: None)["hours"]

    stored = np.clip(np.round(run() * sh.SCALE), 0, 254) / sh.SCALE
    a.step = 2.0
    sh.datetime = on_days(DAYS)
    truth = run()

    def doy(month, day):
        return datetime(sh.YEAR, month, day).timetuple().tm_yday

    rows = []
    for m, d in DAYS:
        est = stored[m - 1]
        if d < 21:
            x0, x1 = doy(m - 1, 21), doy(m, 21)
            w = (doy(m, d) - x0) / (x1 - x0)
            est = stored[m - 2] * (1 - w) + stored[m - 1] * w
        e = (est - truth[m - 1]) * 60
        rows.append({
            "day": f"{sh.YEAR}-{m:02d}-{d:02d}", "stored_day": d == 21,
            "hours": round(float(truth[m - 1].mean()), 2),
            "bias_min": round(float(e.mean()), 1),
            "median_abs_min": round(float(np.median(np.abs(e))), 1),
            "p90_abs_min": round(float(np.percentile(np.abs(e), 90)), 1),
            "within_15_min": round(float((np.abs(e) <= 15).mean()), 3),
        })
        print(rows[-1])
    if a.out:
        a.out.write_text(json.dumps({
            "schema": "berlin-lab/benchmark@1", "task": "B-044", "experiment": "E-AI-4",
            "bbox": a.bbox, "cells": a.limit, "reference": "rays every 2 min on the day itself",
            "days": rows,
            "note": "Same LoD2 and crowns on both sides, so this is the error of step, byte and "
                    "interpolation, not of the city model. April to May also holds the step in "
                    "the assumed leaf cover.",
        }, indent=1) + "\n")


if __name__ == "__main__":
    main()
