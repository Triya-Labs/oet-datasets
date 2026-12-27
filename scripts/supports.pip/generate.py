#!/usr/bin/env python3
"""Build the support datasets read from PIP VEFV1100 and check them.

Usage: python -I scripts/supports.pip/generate.py <the PDF> datasets

The standard prints most tables on two or three sheets (saddles on concrete and on steel, angle legs without and with
pad, skirt chairs B, C and D). A row is marked `script:supports-pip-sheets-agree` when another sheet prints the same
sizes, and `script:supports-pip-one-sheet` when there is no other sheet to compare. Any disagreement stops the run.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import extract  # noqa: E402
from extract import feet_inch  # noqa: E402
from inchfrac import label  # noqa: E402  (extract puts scripts/lib on the path)

VERSION, READ_ON = "1.0.0", "2026-12-28"
AGREE, ONE = "script:supports-pip-sheets-agree", "script:supports-pip-one-sheet"
SOURCE_URL = "https://github.com/Triya-Labs/oet-datasets/blob/main/scripts/supports.pip/SOURCE.md"
LICENSE = "Dimensions only, as facts; the source document is copyrighted and is not redistributed (scripts/supports.pip/SOURCE.md)"
STARTING = "The source calls these sizes suggested starting values and gives no load rating; estimating default, not a design value."


def mm(text):
    v = round(float(feet_inch(text)) * 25.4, 3)
    return int(v) if v == int(v) else v


def inch(text):
    return label(feet_inch(text))


def src(row, skip=()):
    return ", ".join(f"{k} {v}" for k, v in row.items() if k not in skip and v != "NOTE 5")


def number(text):
    return 0 if text == "-" else int(re.match(r"\d+", text).group())


def same(what, a, b, fields):
    diff = [(f, a[f], b[f]) for f in fields if a[f].replace("-", " ") != b[f].replace("-", " ")]
    if diff:
        raise SystemExit(f"{what}: sheets disagree {diff}")


def dataset(name, title, note, columns, rows):
    return {"name": name, "version": VERSION, "kind": "transcribed", "source": f"{title}: PIP VEFV1100, October 2017",
            "sourceUrl": SOURCE_URL, "sourceRevision": "sha256 in scripts/supports.pip/extract.py", "license": LICENSE,
            "units": {"length": "mm", "odIn": "in", "boltIn": "in"}, "note": f"{note} {STARTING}",
            "columns": columns + ["srcValue", "verifiedBy", "verifiedOn"], "rows": rows}


def write(out, d):
    head = {k: v for k, v in d.items() if k != "rows"}
    text = json.dumps(head, ensure_ascii=False, indent=2)[:-2] + ',\n  "rows": [\n'
    text += ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in d["rows"]) + "\n  ]\n}\n"
    (out / f"{d['name']}.json").write_text(text, encoding="utf-8")
    print(f"{d['name']}: {len(d['rows'])} rows")


def saddles(t):
    rows = []
    for c, s in zip(t["concrete"], t["steel"], strict=True):
        same(f"saddle {c['od']}", c, s, ["od", "A", "C", "D", "E", "J", "L", "ribs"])
        same(f"saddle bolt {c['od']}", {"bolt": c["M"]}, {"bolt": s["N"]}, ["bolt"])
    for form in ("concrete", "steel"):
        for r in t[form]:
            w = {k: feet_inch(r[k]) for k in "FGHK"}
            if (w["G"] + 1, w["G"] + 2, 2 * w["K"]) != (w["F"], w["H"], w["F"]):  # drawn: 1/2 in each side; K = F/2
                raise SystemExit(f"saddle {form} {r['od']}: widths do not add up {w}")
            od = int(inch(r["od"]))
            rows.append([f"{form}|{od}", form, od, mm(r["od"]), mm(r["A"]), mm(r["F"]), mm(r["D"]), mm(r["J"]),
                         number(r["ribs"]), None if r["L"] == "-" else mm(r["L"]), mm(r["G"]), mm(r["H"]), mm(r["C"]),
                         round(2 * mm(r["E"]), 3), None if form == "concrete" else round(2 * mm(r["M"]), 3),
                         2 if form == "concrete" else 4, inch(r["M" if form == "concrete" else "N"]), src(r), AGREE,
                         READ_ON])
    for r in t["small"]:
        od = int(inch(r["od"]))
        rows.append([f"small|{od}", "small", od, mm(r["od"]), mm(r["A"]), mm(r["H"]), mm(r["D"]), mm(r["E"]), 0, None,
                     None, None, None, round(2 * mm(r["F"]), 3), None, 2, inch(r["G"]), src(r), ONE, READ_ON])
    cols = ["key", "form", "odIn", "odMm", "baseLengthMm", "baseWidthMm", "baseThkMm", "webThkMm", "innerRibCount",
            "innerRibThkMm", "ribWidthMm", "wearWidthMm", "wearThkMm", "boltPitchMm", "boltGaugeMm", "boltCount", "boltIn"]
    note = ("One saddle per vessel outside diameter. Pick the first row with odMm >= the shell OD. form concrete: narrow "
            "saddle on a concrete pier (default); steel: wider base for bolting to structural steel; small: single "
            "plate on a base plate, an option up to 42 in. Shape concrete / steel: base plate baseLengthMm x "
            "baseWidthMm x baseThkMm; one web of webThkMm along the base, cut to the shell, baseLengthMm - 25.4 long; "
            "two end ribs also webThkMm thick and innerRibCount ribs of innerRibThkMm, equally spaced, all "
            "ribWidthMm - webThkMm wide; wear plate wearWidthMm x wearThkMm over the 120 degree contact arc plus shell "
            "radius / 10 beyond each horn. The end ribs and the wear plate are optional at 16, 18 and 20 in. The height "
            "from vessel centre to underside is not in the source: it follows insulation and nozzle projection.")
    return dataset("support.saddle-pip", "Saddles for horizontal vessels 16-144 in OD", note, cols, rows)


def legs(t, lab):
    rows = []
    for a, b in zip(t["angle-leg"], t["angle-leg-pad"], strict=True):
        same(f"leg {a['od']}", a, b, list(a))
    for form in ("angle-leg", "beam-leg"):
        extra = lab[form]
        for r in t[form]:
            ods = [int(x) for x in re.findall(r'(\d+)"', r["od"])]
            size = r["section"].replace('"', "").replace(" ANOLE", "").replace(" ", "")
            if form == "angle-leg":
                designation = "L" + size
                p = [mm(x) for x in r["plate"].split(" X ")]
                printed, by = src(r), AGREE
            else:
                designation = size
                side = extra["plateW6" if size.startswith("W6") else "plateW8"].split(" ")[0]
                p = [mm(side), mm(side), mm(extra["plateThk"].split(" ")[0])]
                printed = f"od {r['od']}, section {r['section']}, legs {r['legs']}, plate {side}\" square x {extra['plateThk']}"
                by = ONE
            lap = extra["lap"].replace("'", "")
            lap = f"{lap[0]}'-{lap[2:]}" if "-" in lap else lap                      # 1'- 0" (the foot mark is drawn apart)
            printed = printed.replace("ANOLE", "ANGLE").replace("(MIN')", "(MIN.)")
            rows.append([f"{form[:-4]}|{ods[0]}", form[:-4], ods[0], ods[-1], mm(f"{ods[-1]}"), number(r["legs"]),
                         designation, p[0], p[1], p[2], mm(lap), inch(r["bolt"]), printed, by, READ_ON])
    cols = ["key", "form", "odFromIn", "odToIn", "odMaxMm", "legCount", "section", "basePlateLengthMm",
            "basePlateWidthMm", "basePlateThkMm", "shellLapMm", "boltIn"]
    note = ("Legs for small vertical vessels by outside diameter. Pick the first row with odMaxMm >= the shell OD. "
            "section is the designation in section.us (kg/m there). A leg runs from the base plate to shellLapMm above "
            "the bottom tangent line, its top cut at 45 degrees under a 1/4 in rain cap; the height below the tangent "
            "line is the user's. Carbon steel shells under 1/4 in and stainless under 3/8 in get a pad behind the leg.")
    return dataset("support.leg-pip", "Angle and beam legs for vertical vessels 12-120 in OD", note, cols, rows)


def lugs(lab):
    rows = []
    for form in ("A", "B"):
        v = {k: mm(re.match(r"[\d/ -]+", x).group().strip(" -")) for k, x in lab[f"lug-{form}"].items()}
        if abs(v["gussetClear"] + 2 * v["gussetThk"] + 2 * v["plateOverhang"] - v["plateWidth"]) > 0.01:
            raise SystemExit(f"lug {form}: widths do not add up {v}")
        rows.append([f"lug|{form}", form, v["plateWidth"], v["baseThk"], v["capReach"], v["capThk"], v["gussetHeight"],
                     v["gussetThk"], v["gussetClear"], round(v["capReach"] - v["gussetSetback"], 3), v["gussetToe"],
                     v["boltToEdge"], v["boltToGusset"], v["steelClear"], v["padWidth"], v["padHeight"],
                     ", ".join(f"{k} {x}" for k, x in lab[f"lug-{form}"].items()), ONE, READ_ON])
    cols = ["key", "form", "plateWidthMm", "basePlateThkMm", "topPlateReachMm", "topPlateThkMm", "gussetHeightMm",
            "gussetThkMm", "gussetClearMm", "gussetTopMm", "gussetToeMm", "boltToEdgeMm", "boltToGussetMm",
            "steelClearMm", "padWidthMm", "padHeightMm"]
    note = ("Two support lugs for vertical vessels: base plate and top plate of plateWidthMm, two gussets gussetHeightMm "
            "high between them, gussetTopMm wide at the top, sloping out to boltToGussetMm beyond the bolt centre, with a "
            "gussetToeMm upright toe there. Form B may have continuous rings in place of the plates. The radial length of the base plate "
            "is not in the source: insulation + steelClearMm + the distance from the edge of the supporting steel to the "
            "bolt + boltToEdgeMm. A pad padWidthMm x padHeightMm is needed on carbon steel shells under 1/4 in and "
            "stainless under 3/8 in. The source has no load or vessel size for either; scripts/supports.pip/choose.py "
            "takes them by load.")
    return dataset("support.lug-pip", "Support lugs with top plate, types A and B", note, cols, rows)


def chairs(t):
    rows = []
    for b, c, d in zip(t["chair-B"], t["chair-C"], t["chair-D"], strict=True):
        same(f"chair {b['bolt']}", b, c, list(b))
        same(f"chair {b['bolt']}", b, d, list(d))
    for form in "ABCD":
        for r in t[f"chair-{form}"]:
            r = {**r, "bolt": r["bolt"].replace("1 ", "1-").replace("2 ", "2-")}
            rows.append([f"{form}|{inch(r['bolt'])}", form, inch(r["bolt"]), mm(r["bolt"]), mm(r["A"]), mm(r["B"]),
                         mm(r["C"]), round(2 * mm(r["D"]), 3), mm(r["E"]), mm(r["H"]), mm(r.get("T1", r.get("T"))),
                         mm(r["T2"]) if "T2" in r else None, mm(r["F"]) if "F" in r else None, src(r),
                         ONE if form == "A" else AGREE, READ_ON])
    cols = ["key", "form", "boltIn", "boltMm", "boltToEdgeMm", "ringWidthMm", "skirtToBoltMm", "gussetClearMm",
            "gussetThkMm", "heightMm", "baseRingThkMm", "topPlateThkMm", "topPlateLengthMm"]
    note = ("Skirt base ring and anchor chair by anchor bolt size. Pick by bolt size; the bolt size and count come from "
            "the overturning load (support.skirt-base). ringWidthMm is the base ring from its inside edge to the outer "
            "edge of the chair; bolt circle = skirt OD + 2 x skirtToBoltMm; ring OD = bolt circle + 2 x boltToEdgeMm. "
            "form A: base ring and two gussets per bolt, no top plate; heightMm is the gusset height above the ring. B: "
            "top plate topPlateLengthMm long over each bolt. C: like B, gussets cut back and the base ring stopping "
            "short of the bolts. D: continuous top ring. In B, C and D heightMm runs from the underside of the ring to "
            "the top of the top plate. Two gussets per bolt, gussetClearMm apart. baseRingThkMm is a minimum.")
    return dataset("support.skirt-chair-pip", "Skirt base rings and anchor chairs for 3/4-3 in anchor bolts", note, cols, rows)


def main(pdf, outdir):
    t, lab = extract.read(pdf)
    out = pathlib.Path(outdir)
    for d in (saddles(t), legs(t, lab), lugs(lab), chairs(t)):
        write(out, d)


if __name__ == "__main__":
    main(*sys.argv[1:])
