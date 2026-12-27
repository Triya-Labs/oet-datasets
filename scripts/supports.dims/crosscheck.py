#!/usr/bin/env python3
"""Check the saddle shape against two saddles worked out by US vessel design software (ASME VIII-1 reports).

Usage: python -I scripts/supports.dims/crosscheck.py <reports-dir> datasets/support.saddle.json verification/support.saddle.json

Reads each report's saddle dimensions and printed weight, recomputes the weight with generate.py's shape, and finds
the support.saddle row the selection rule gives for the same diameter and load. URLs in REPORTS, sha256 in the output.
"""
from __future__ import annotations

import json
import math
import pathlib
import re
import sys

import pypdf

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "lib"), str(HERE)]
from generate import KG, rise  # noqa: E402
from htmltables import sha256_file  # noqa: E402

REPORTS = [
    ("saddle.pdf", "http://files.engineering.com/files/abf84674-0e4e-453f-9033-e8121505d439/saddle.pdf",
     1.0, 1.0),
    ("codeware.pdf", "https://www.codeware.com/prospects/bgr-tech/COMPRESS-PV-Report.pdf", 25.4, 0.45359237),
]
FIELDS = {"radius": r"Vessel\s+[Rr]adius[^\d]*?(\d[\d.,]*)", "height": r"Saddle\s+[Hh]eight[^\d]*?(\d[\d.,]*)",
          "web": r"Web\s+[Pp]late\s+[Tt]hickness[^\d]*?(\d[\d.,]*)", "L": r"Base\s+[Pp]late\s+[Ll]ength[^\d]*?(\d[\d.,]*)",
          "B": r"Base\s+[Pp]late\s+[Ww]idth[^\d]*?(\d[\d.,]*)", "base": r"Base\s+[Pp]late\s+[Tt]hickness[^\d]*?(\d[\d.,]*)",
          "ribs": r"[Ss]tiffen(?:er|ing)\s+[Rr]ibs[^\d]*?(\d+)", "pitch": r"[Rr]ib\s+[Ss]pacing[^\d]*?(\d[\d.,]*)",
          "rib": r"Stiffen(?:er|ing)\s+[Rr]ib\s+[Tt]hickness[^\d]*?(\d[\d.,]*)", "b": r"Saddle\s+[Ww]idth[^\d]*?(\d[\d.,]*)",
          "wear": r"(?:Wear plate thickness:\s*tp =\s*|Thickness, tp\s*)(\d[\d.,]*)",
          "wearW": r"(?:Wear plate width:\s*Wp =\s*|Width, W ?p\s*)(\d[\d.,]*)",
          "arc": r"(?:Wear plate contact angle:|Contact Angle, .{1,3}w)[^\d]*?(\d[\d.,]*)",
          "pairKg": r"Weight\s+of\s+[Ss]addle\s+[Pp]air[^\d]*?(\d[\d.,]*)"}


def text_of(path):
    pages = [p.extract_text() or "" for p in pypdf.PdfReader(path).pages]
    keep = [i for i, t in enumerate(pages) if re.search(r"[Ss]addle\s+[Cc]onstruction", t)]
    return "\n".join(pages[keep[0]:keep[0] + 2])


def pair_kg(v):
    r = v["radius"] + v["wear"]
    gap = v["height"] - r - v["base"]
    span = v["pitch"] * (v["ribs"] - 1)
    a = min(span, v["L"]) / 2
    under = 2 * (r * a - 0.5 * (a * math.sqrt(r * r - a * a) + r * r * math.asin(a / r)))
    kg = v["L"] * v["B"] * v["base"] + (span * gap + under) * v["web"]
    kg += math.radians(v["arc"]) * (v["radius"] + v["wear"] / 2) * v["wearW"] * v["wear"]
    for i in range(int(v["ribs"])):
        kg += (gap + rise(r, abs(-a + i * v["pitch"]))) * (v["b"] - v["web"]) * v["rib"]
    return 2 * KG * kg


def main(reports, dataset, dest):
    d = json.loads(pathlib.Path(dataset).read_text())
    col = {c: i for i, c in enumerate(d["columns"])}
    rows = []
    for name, url, mm, kg in REPORTS:
        path = pathlib.Path(reports) / name
        text = text_of(path)
        v = {k: float(re.search(p, text, re.S).group(1).rstrip(".").replace(",", "")) for k, p in FIELDS.items()}
        v = {k: x * (kg if k == "pairKg" else 1 if k in ("ribs", "arc") else mm) for k, x in v.items()}
        calc = pair_kg(v)
        out = {"file": name, "url": url, "sha256": sha256_file(path), **{k: round(x, 2) for k, x in v.items()},
               "recomputedPairKg": round(calc, 1), "difference": round(calc / v["pairKg"] - 1, 4)}
        row = next((r for r in d["rows"] if r[col["dnMm"]] >= 2 * v["radius"] - 1), None)
        if row:
            wear = KG * math.radians(row[col["wearArcDeg"]]) * row[col["radiusMm"]] * row[col["wearWidthMm"]] * v["wear"]
            out["tableRow"] = row[0]
            out["tablePairKgSameWearThickness"] = round(2 * (row[col["publishedKg"]] + wear), 1)
        rows.append(out)
        print(json.dumps(out, indent=1))
    note = ("Two saddles from vessel design software reports. 'difference' is the recomputed weight (this dataset's "
            "shape, the report's dimensions) against the report's own weight. Where the diameter is in range, the "
            "table row for it with the report's wear plate thickness is given too.")
    pathlib.Path(dest).write_text(json.dumps({"name": "support.saddle.verification", "dataset": "support.saddle",
                                              "version": d["version"], "note": note, "retrieved": "2026-12-27",
                                              "reports": rows}, indent=2) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
