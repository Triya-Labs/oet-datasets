#!/usr/bin/env python3
"""Build datasets/section.is-hollow.json (IS 4923 square and rectangular, IS 1161 round hollow sections).

Usage:  python -I scripts/section.is-hollow/generate.py [<repo root>]

Rule (no value is typed by hand): a printed mass is kept only when it matches the mass worked out from the printed
dimensions within 0.6 % (plus the rounding of the print), and also 0.785 x the area printed beside it. The geometry
is the second source:
  square, rectangular  A = 2T(D + B - 2T) - (4 - pi)(ro^2 - ri^2), corner radii ro = 2T and ri = T (IS 4923)
  round                A = pi (D - T) T
  mass kg/m            0.785 x A (cm2), steel 7850 kg/m3
Rows that fail, and sizes printed twice with different masses, are listed in REVIEW.md and left out.
"""
from __future__ import annotations

import csv
import json
import math
import pathlib
import sys
from collections import defaultdict

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "lib"))
from sectiongen import write_json  # noqa: E402

NAME = "section.is-hollow"
VERSION = "1.0.0"
VERIFIER = "script:section-is-hollow-geometry"
COLUMNS = ["designation", "series", "kgPerM", "srcValue", "verifiedBy", "verifiedOn"]
SERIES = {"SHS": "Square hollow", "RHS": "Rectangular hollow", "CHS": "Round hollow"}
TOL = 0.006


def area_cm2(shape: str, a: float, b: float, t: float) -> float:
    if shape == "CHS":
        return math.pi * (a - t) * t / 100
    return (2 * t * (a + b - 2 * t) - (4 - math.pi) * ((2 * t) ** 2 - t ** 2)) / 100


def mass(shape: str, a: float, b: float, t: float) -> float:
    return 0.785 * area_cm2(shape, a, b, t)


def matches(printed: str, worked: float) -> bool:
    half = 0.5 * 10 ** -len(printed.split(".")[1])
    return abs(float(printed) - worked) <= TOL * worked + half


def designation(o: dict) -> str:
    return f"CHS {o['a']}X{o['t']}" if o["shape"] == "CHS" else f"{o['shape']} {o['a']}X{o['b']}X{o['t']}"


def build(obs: list[dict], retrieved: str):
    by: dict[str, list[dict]] = defaultdict(list)
    for o in obs:
        by[designation(o)].append(o)
    rows, ver, review = [], [], []
    for d, os_ in by.items():
        o = os_[0]
        worked = mass(o["shape"], float(o["a"]), float(o["b"] or 0), float(o["t"]))
        if len({x["massText"] for x in os_}) > 1:
            review.append((d, "printed twice with different masses", " / ".join(x["massText"] for x in os_), worked))
        elif not matches(o["massText"], worked):
            review.append((d, "does not match its dimensions", o["massText"], worked))
        elif not matches(o["massText"], 0.785 * float(o["areaText"])):
            review.append((d, "does not match its printed area", f"{o['massText']} (area {o['areaText']})", worked))
        else:
            rows.append([d, SERIES[o["shape"]], float(o["massText"]),
                         f"{o['massText']} kg/m [aplapollo {o['where']}]; agree: geometry {worked:.2f} kg/m", VERIFIER,
                         retrieved])
            ver.append([d, round(worked, 3), o["areaText"], "geometry"])
    order = {s: i for i, s in enumerate(SERIES.values())}
    size = {d: [float(x) for x in d.split(" ")[1].split("X")] for d in by}
    rows.sort(key=lambda r: (order[r[1]], size[r[0]]))
    at = {r[0]: i for i, r in enumerate(rows)}
    ver.sort(key=lambda v: at[v[0]])
    review.sort()
    return rows, ver, review


def main(argv: list[str]) -> int:
    root = pathlib.Path(argv[1]) if len(argv) > 1 else ROOT
    retrieved = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))["retrieved"]
    with open(HERE / "input" / "observations.csv", newline="", encoding="utf-8") as fh:
        rows, ver, review = build(list(csv.DictReader(fh)), retrieved)
    write_json(root / "datasets" / f"{NAME}.json", {
        "name": NAME, "version": VERSION, "kind": "transcribed",
        "source": "Hollow steel sections, square and rectangular to IS 4923:2017 and round to IS 1161:2014: mass per "
                  "metre printed by an Indian maker (APL Apollo), kept where it matches the section's dimensions",
        "sourceUrl": "https://github.com/Triya-Labs/oet-datasets/blob/main/scripts/section.is-hollow/SOURCE.md",
        "sourceRevision": f"catalogue of December 2020, retrieved {retrieved}",
        "license": "Factual data from a public catalogue; attribution in scripts/section.is-hollow/SOURCE.md",
        "unitsIn": "kg/m", "units": {"mass": "kg", "length": "mm"},
        "note": "Nominal mass per metre (steel 7850 kg/m3). Labels in mm: 'SHS 100X100X5' and 'RHS 100X50X4' (sides x "
                "wall), 'CHS 114.3X4.5' (outside diameter x wall).",
        "columns": COLUMNS, "rows": rows})
    write_json(root / "verification" / f"{NAME}.json", {
        "name": f"{NAME}.verification", "dataset": NAME, "version": VERSION,
        "note": "Mass of every row worked out from its dimensions (scripts/section.is-hollow/generate.py), and the "
                "area the catalogue prints.",
        "retrieved": retrieved, "columns": ["designation", "kgPerM", "printedAreaCm2", "source"], "rows": ver})
    lines = ["# section.is-hollow extraction review", "", "Generated by `scripts/section.is-hollow/generate.py`.", "",
             f"Kept: {len(rows)} rows. Left out: {len(review)}.", "", "## Left out", "",
             "| size | reason | printed kg/m | from dimensions kg/m |", "| --- | --- | --- | --- |"]
    lines += [f"| {d} | {why} | {p} | {w:.2f} |" for d, why, p, w in review]
    if root == ROOT:
        (HERE / "REVIEW.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{NAME}: {len(rows)} rows kept, {len(review)} left out")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
