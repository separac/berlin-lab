#!/usr/bin/env python3
"""Consistency check for the planning docs.

Checks:
1. Every B-/D-/O-/R-/E- ID referenced anywhere is defined in its home file.
2. Every defined task (B-xxx) is referenced by the roadmap or explicitly parked.
3. Relative Markdown links point to existing files.

Exit code 1 on any error. Usage: python3 scripts/check_docs.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = [ROOT / "README.md", ROOT / "CLAUDE.md", *sorted((ROOT / "docs").glob("*.md"))]

DEFINITIONS = {
    # prefix: (file, regex that marks a definition)
    "B": ("docs/BACKLOG.md", r"\*\*(B-\d{3})[:*]|~~(B-\d{3})|^- (B-\d{3}):"),
    "D": ("docs/DECISIONS.md", r"^## (D-\d{3})"),
    "O": ("docs/DECISIONS.md", r"^- (?:~~)?(O-\d{3})"),
    "R": ("docs/RISKS.md", r"^\| (R-\d{3}) "),
    "E": ("docs/EXPERIMENTS.md", r"^##+ (E(?:-AI)?-?\w*\d*|E-GEO) "),
}
REF = re.compile(r"\b(B-\d{3}|D-\d{3}|O-\d{3}|R-\d{3}|E-AI-\d|E-GEO|E\d)\b")
LINK = re.compile(r"\[[^\]]*\]\(([^)#\s]+)(?:#[^)]*)?\)")


def defined_ids() -> set[str]:
    ids: set[str] = set()
    for prefix, (rel, pattern) in DEFINITIONS.items():
        text = (ROOT / rel).read_text(encoding="utf-8")
        for m in re.finditer(pattern, text, flags=re.M):
            ids.update(g for g in m.groups() if g)
    # Experiments are headed like "## E1 – ..." or "### E-AI-1 – ..."
    exp = (ROOT / "docs/EXPERIMENTS.md").read_text(encoding="utf-8")
    ids.update(re.findall(r"^#+ (E\d|E-AI-\d|E-GEO)\b", exp, flags=re.M))
    return ids


def main() -> int:
    errors: list[str] = []
    ids = defined_ids()

    for path in FILES:
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT)
        for n, line in enumerate(text.splitlines(), 1):
            for ref in REF.findall(line):
                if ref not in ids:
                    errors.append(f"{rel}:{n}: unknown ID {ref}")
            for target in LINK.findall(line):
                if re.match(r"^[a-z]+:", target):
                    continue  # external URL
                if not (path.parent / target).exists():
                    errors.append(f"{rel}:{n}: broken link {target}")

    roadmap = (ROOT / "docs/ROADMAP.md").read_text(encoding="utf-8")
    backlog = (ROOT / "docs/BACKLOG.md").read_text(encoding="utf-8")
    parked = set(re.findall(r"(B-\d{3})", backlog.split("## Gestrichen oder verschoben")[1]))
    done = set(re.findall(r"- \[x\] \*\*(B-\d{3})", backlog))
    for b in sorted(i for i in ids if i.startswith("B-")):
        if b not in roadmap and b not in parked and b not in done:
            errors.append(f"docs/BACKLOG.md: {b} is neither in the roadmap nor parked")

    for e in errors:
        print(e)
    counts = {p: sum(1 for i in ids if i.startswith(p)) for p in "BDORE"}
    print(f"checked {len(FILES)} files, IDs defined: {counts}, errors: {len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
