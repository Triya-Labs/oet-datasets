#!/usr/bin/env python3
"""Build datasets/bolting.b1647a.json and bolting.b1647b.json (ASME B16.47 Series A and B) from the
committed observations.

Usage:
  python -I scripts/bolting.b1647/generate.py [<repo root>]

Reads scripts/bolting.b1647/input/observations.csv and, for the heavy hex nuts, the committed observations of
scripts/bolting.b165 (ASME B18.2.2, three sources). Writes the two datasets, their verification files and
REVIEW.md. No value is typed by hand.

Rule, per series, size and class (the voting rules of bolting.b165):
- stud count and diameter: kept when at least two sources print the same value and agreeing sources outnumber
  dissenting ones;
- stud length (raised face): the sources allow differently for the gasket and the stud ends, so lengths within
  1/4 in, or within 6 % of each other, agree and the longest agreeing one is kept (srcValue lists them all).
  6 % of the stud is about 4 % of the weight of a stud with its two nuts;
- nut width and thickness: as kept in bolting.b165.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import pathlib
import sys
from collections import defaultdict
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "lib"))
from inchfrac import parse_inch  # noqa: E402

_spec = importlib.util.spec_from_file_location("bolting_b165_generate", HERE.parent / "bolting.b165" / "generate.py")
b165 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(b165)

VERSION = "1.0.0"
VERIFIER = "script:bolting-b1647-crosscheck"
COLUMNS = b165.COLUMNS
REL_WINDOW = Fraction(6, 100)


def name(series: str) -> str:
    return f"bolting.b1647{series.lower()}"


def load(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def cells(obs: list[dict]) -> dict[tuple[str, str], dict[str, str]]:
    """{(key, field): {source: value}}; each source prints a cell once."""
    out: dict = defaultdict(dict)
    for o in obs:
        if o["source"] in out[(o["key"], o["field"])]:
            raise ValueError(f"{o['source']} prints {o['key']} {o['field']} twice")
        out[(o["key"], o["field"])][o["source"]] = o["value"]
    return out


def vote_length(values: dict[str, str], prec: dict[str, int]) -> dict:
    """bolting.b165's length vote with the wider of 1/4 in and 6 % of the longest length printed."""
    longest = max((parse_inch(v) for v in values.values()), default=Fraction(0))
    return b165.vote_window(values, prec, max(b165.LENGTH_WINDOW_IN, REL_WINDOW * longest))


def nut_votes() -> dict[str, tuple[str, str]]:
    """Bolt size -> (F, H) kept by bolting.b165's vote over its committed nut observations."""
    folder = HERE.parent / "bolting.b165"
    manifest = json.loads((folder / "sources.json").read_text(encoding="utf-8"))
    prec = {s["id"]: s["precedence"] for s in manifest["sources"]}
    v = b165.votes([o for o in b165.load_observations(folder / "input" / "observations.csv") if o["item"] == "nut"], prec)
    sizes = {k for (_i, k, _f) in v}
    return {k: (v[("nut", k, "F")]["value"], v[("nut", k, "H")]["value"]) for k in sizes
            if ("nut", k, "F") in v and ("nut", k, "H") in v and v[("nut", k, "F")]["value"] and v[("nut", k, "H")]["value"]}


def build(obs: list[dict], prec: dict[str, int], nuts: dict[str, tuple[str, str]], retrieved: str):
    """(rows by series, review lines, verification rows by series, dissents)."""
    c = cells(obs)
    keys = sorted({k for k, _ in c}, key=lambda k: (k.split("|")[0], int(k.split("|")[1]), int(k.split("|")[2])))
    rows, ver, review, notes = {"A": [], "B": []}, {"A": [], "B": []}, [], []
    for key in keys:
        series, nps, cls = key.split("|")
        got = {"count": b165.vote(c.get((key, "count"), {}), prec), "dia": b165.vote(c.get((key, "dia"), {}), prec),
               "length": vote_length(c.get((key, "length"), {}), prec)}
        bad = [f for f, v in got.items() if v["value"] is None]
        if bad:
            review += [(key, f, got[f]["reason"], c.get((key, f), {})) for f in bad]
            continue
        dia = got["dia"]["value"]
        if dia not in nuts:
            review.append((key, "nut", f"no nut size for {dia} in", {}))
            continue
        notes += [(key, f, v["value"], v["dissent"]) for f, v in got.items() if v["dissent"]]
        nut_f, nut_h = nuts[dia]
        n, d, ln = got["count"], got["dia"], got["length"]
        printed = c[(key, "length")]
        src = (f'{n["value"]} x {dia} in [{"+".join(n["agree"])}'
               f'{"" if d["agree"] == n["agree"] else "; dia " + "+".join(d["agree"])}]; L {ln["value"]} in RF '
               f'[{", ".join(f"{s} {printed[s]}" for s in ln["agree"])}]; nut F {nut_f} H {nut_h} in [bolting.b165]')
        rows[series].append([nps, int(cls), int(n["value"]), dia, b165.mm(parse_inch(dia)), b165.mm(parse_inch(ln["value"])),
                             b165.mm(parse_inch(nut_f)), b165.mm(parse_inch(nut_h)), src, VERIFIER, retrieved])
        kept = next(s for s in ln["agree"] if printed[s] == ln["value"])
        second = next(s for s in ln["agree"] if s != kept)
        ver[series].append([nps, int(cls), int(n["value"]), dia, b165.mm(parse_inch(printed[second])), second])
    return rows, review, ver, notes


def dataset_json(series: str, rows: list, retrieved: str) -> dict:
    return {
        "name": name(series), "version": VERSION, "kind": "computed",
        "source": (f"ASME B16.47 Series {series} flange bolting, NPS 26-60 (stud count, diameter, raised-face stud length "
                   "by size and class) and ASME B18.2.2 heavy hex nut dimensions, extracted by scripts/bolting.b1647 "
                   "from public tables; a value is kept only where at least two sources agree"),
        "sourceUrl": "https://github.com/Triya-Labs/oet-datasets/blob/main/scripts/bolting.b1647/SOURCE.md",
        "sourceRevision": f"sources retrieved {retrieved}",
        "license": "Dimensional facts; per-source attribution in scripts/bolting.b1647/SOURCE.md",
        "unitsIn": "in", "units": {"length": "mm"},
        "note": ("Same columns and mass formulas as bolting.b165 (dimensions only; consumers compute mass). Lengths are "
                 "for a raised-face weld neck bolted to a blind; where sources print lengths within 1/4 in or 6 % of "
                 "each other the longest is kept. mm = inch x 25.4 exactly."),
        "columns": COLUMNS, "rows": rows,
    }


def verification_json(series: str, ver: list, retrieved: str) -> dict:
    return {"name": f"{name(series)}.verification", "dataset": name(series), "version": VERSION,
            "note": "Second-source values for every row: count and diameter as voted, and the stud length another "
                    "agreeing source prints.",
            "retrieved": retrieved, "columns": ["nps", "cls", "count", "boltDia", "studLenMm", "source"], "rows": ver}


def review_md(rows: dict, review: list, notes: list) -> str:
    out = ["# bolting.b1647 extraction review", "",
           "Generated by `scripts/bolting.b1647/generate.py`. Keys are series|NPS|class.", "",
           f"Kept: Series A {len(rows['A'])} rows, Series B {len(rows['B'])} rows. "
           f"Left out: {len({r[0] for r in review})} sizes.", "", "## Left out", "",
           "| key | field | reason | values by source |", "| --- | --- | --- | --- |"]
    out += [f"| {k.replace('|', chr(92) + '|')} | {f} | {why} | {'; '.join(f'{s}: {v}' for s, v in sorted(vals.items()))} |"
            for k, f, why, vals in review]
    out += ["", "## Kept with a dissenting source", "", "| key | field | kept | dissent |", "| --- | --- | --- | --- |"]
    out += [f"| {k.replace('|', chr(92) + '|')} | {f} | {v} | {'; '.join(f'{s}: {x}' for s, x in sorted(d.items()))} |"
            for k, f, v, d in notes]
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    root = pathlib.Path(argv[1]) if len(argv) > 1 else ROOT
    manifest = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    prec = {s["id"]: s["precedence"] for s in manifest["sources"]}
    rows, review, ver, notes = build(load(HERE / "input" / "observations.csv"), prec, nut_votes(), manifest["retrieved"])
    for series in "AB":
        for folder, payload in (("datasets", dataset_json(series, rows[series], manifest["retrieved"])),
                                ("verification", verification_json(series, ver[series], manifest["retrieved"]))):
            (root / folder / f"{name(series)}.json").write_text(b165._dump(payload), encoding="utf-8")
        print(f"{name(series)}: {len(rows[series])} rows")
    (HERE / "REVIEW.md").write_text(review_md(rows, review, notes), encoding="utf-8")
    print(f"{len({r[0] for r in review})} sizes left out, listed in REVIEW.md")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
