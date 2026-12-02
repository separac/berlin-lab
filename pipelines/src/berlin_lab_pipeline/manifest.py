"""Source manifest for raw data (B-005).

Raw data stays outside Git; the manifest in the repo records where each file
came from and its checksum, so every derived tile can be traced back.

Usage:
  bl-manifest add ~/berlin-lab-data/raw/lod2/LoD2_33_391_5819.zip \
      --data-dir ~/berlin-lab-data --source lod2 \
      --publisher "SenSBW Berlin" --url https://gdi.berlin.de/data/a_lod2/atom/ \
      --data-date 2024-04-22 --crs EPSG:25833 --vertical DHHN2016 --license dl-de-zero-2.0
  bl-manifest verify --data-dir ~/berlin-lab-data
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

from berlin_lab_pipeline import REPO_ROOT

DEFAULT_MANIFEST = REPO_ROOT / "data-manifest.json"
FIELDS = ["source", "publisher", "url", "retrieved", "data_date", "coverage", "crs", "vertical",
          "format", "resolution", "license", "notes"]


def sha256(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


def load(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"schema": "berlin-lab/data-manifest@1", "files": {}}


def save(path: Path, manifest: dict) -> None:
    manifest["files"] = dict(sorted(manifest["files"].items()))
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def add(file: Path, data_dir: Path, manifest_path: Path, meta: dict) -> dict:
    file = file.expanduser().resolve()
    data_dir = data_dir.expanduser().resolve()
    try:
        key = file.relative_to(data_dir).as_posix()
    except ValueError:
        raise SystemExit(f"{file} is not inside --data-dir {data_dir}") from None
    m = load(manifest_path)
    entry = {k: v for k, v in meta.items() if v not in (None, "")}
    entry.setdefault("retrieved", date.today().isoformat())
    entry["bytes"] = file.stat().st_size
    entry["sha256"] = sha256(file)
    entry.setdefault("format", file.suffix.lstrip(".").upper() or None)
    m["files"][key] = entry
    save(manifest_path, m)
    return entry


def verify(data_dir: Path, manifest_path: Path) -> list[str]:
    """Return a list of problems; empty when every file exists with the recorded checksum."""
    data_dir = data_dir.expanduser().resolve()
    problems = []
    for key, entry in load(manifest_path)["files"].items():
        f = data_dir / key
        if not f.exists():
            problems.append(f"missing: {key}")
        elif sha256(f) != entry["sha256"]:
            problems.append(f"checksum differs: {key}")
    return problems


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    sub = p.add_subparsers(dest="cmd", required=True)
    a_add = sub.add_parser("add", help="record a raw file")
    a_add.add_argument("file", type=Path)
    a_add.add_argument("--data-dir", type=Path, required=True)
    for f in FIELDS:
        a_add.add_argument(f"--{f.replace('_', '-')}", dest=f)
    a_ver = sub.add_parser("verify", help="check that all recorded files exist unchanged")
    a_ver.add_argument("--data-dir", type=Path, required=True)
    a = p.parse_args(argv)
    if a.cmd == "add":
        entry = add(a.file, a.data_dir, a.manifest, {f: getattr(a, f) for f in FIELDS})
        print(json.dumps(entry, indent=2, ensure_ascii=False))
    else:
        problems = verify(a.data_dir, a.manifest)
        for pr in problems:
            print(pr)
        print("ok" if not problems else f"{len(problems)} problem(s)")
        sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
