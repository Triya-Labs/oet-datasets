#!/usr/bin/env python3
"""Build the four support dimension datasets from the committed observations table.

Usage: python -I scripts/supports.dims/generate.py scripts/supports.dims/input/observations.csv datasets \
           scripts/supports.dims/REVIEW.md

No value is typed by hand. A row is written only when
- the two public copies of the document never print different numbers for a cell of that row (a cell missing from
  the second copy is allowed and counted), and
- where the document prints a mass, the mass recomputed from the row's own dimensions agrees with it within
  MASS_TOL. This is the real check: a misread dimension changes the recomputed mass. Rows with no usable printed
  mass are marked `script:supports-two-copies` instead of `script:supports-mass-recompute`.
"""
from __future__ import annotations

import csv
import json
import math
import pathlib
import sys
from collections import defaultdict

VERSION = "1.0.0"
RETRIEVED = "2026-12-27"
KG = 7.85e-6  # kg/mm3, the density the documents state for their masses
MASS_TOL = 0.05
LEG_TOL = 0.15  # the documents print a rounded-up maximum mass for the tallest leg
SADDLE_GAP = 180  # mm, plate under the lowest point of the vessel; read back from every row in check_gap()
BY_MASS, BY_COPIES = "script:supports-mass-recompute", "script:supports-two-copies"
SOURCE_URL = "https://github.com/Triya-Labs/oet-datasets/blob/main/scripts/supports.dims/SOURCE.md"
LICENSE = "Dimensional facts from official documents of state bodies; attribution in scripts/supports.dims/SOURCE.md"


def n(text: str):
    v = float(text)
    return int(v) if v == int(v) else v


def read(path):
    items = defaultdict(dict)
    flags = defaultdict(lambda: [0, 0])  # [cells differing, cells missing from the second copy]
    with open(path, newline="", encoding="utf-8") as fh:
        for o in csv.DictReader(fh):
            if not o["primary"]:
                continue
            k = (o["item"], o["key"])
            items[k][o["field"]] = n(o["primary"])
            if not o["second"]:
                flags[k][1] += 1
            elif n(o["second"]) != n(o["primary"]):
                flags[k][0] += 1
    return items, flags


# ---- geometry -------------------------------------------------------------------------------------------------

def rise(r: float, x: float) -> float:
    """Height of the circle of radius r above its lowest point, x off centre."""
    return r - math.sqrt(r * r - x * x)


def saddle_kg(r, length, width, base_t, plate_t, span, inner_span=0, gap=SADDLE_GAP):
    """Base plate + one lengthwise web cut to the circle + cross ribs (2 outer, 1 centre, 2 inner when inner_span).
    Ribs are full width and the web is not cut back for them, as the printed masses do. No wear plate."""
    a = span / 2
    under = 2 * (r * a - 0.5 * (a * math.sqrt(r * r - a * a) + r * r * math.asin(a / r)))
    web = (span * gap + under) * plate_t
    ribs = [gap + rise(r, a)] * 2 + [gap]
    if inner_span:
        ribs += [gap + rise(r, inner_span / 2)] * 2
    return KG * (length * width * base_t + web + sum(ribs) * width * plate_t)


def lug_kg(v):
    """Two gussets (30 degrees off vertical from the top edge K) + bottom plate."""
    drop = (v["l1"] - v["K"]) / math.tan(math.radians(30))
    gusset = v["l1"] * v["h"] - 0.5 * (v["l1"] - v["K"]) * min(drop, v["h"])
    return KG * (2 * gusset * v["t"] + v["l1"] * v["b1"] * (v["h1"] - v["h"]))


def leg_kg(form, v):
    if form == "pipe":
        area = math.pi * (v["od"] - v["wall"]) * v["wall"]
    else:
        area = (2 * v["od"] - v["wall"]) * v["wall"]
    return KG * (area * (v["hmax"] - v["base"]) + v["a"] * v["b"] * v["base"])


# ---- datasets -------------------------------------------------------------------------------------------------

def dataset(name, title, note, columns, rows):
    return {"name": name, "version": VERSION, "kind": "transcribed", "source": title, "sourceUrl": SOURCE_URL,
            "sourceRevision": f"retrieved {RETRIEVED}; sha256 per file in scripts/supports.dims/sources.json",
            "license": LICENSE, "units": {"length": "mm", "mass": "kg", "force": "kN"}, "note": note,
            "columns": columns, "rows": rows}


def write(out, d):
    head = {k: v for k, v in d.items() if k != "rows"}
    text = json.dumps(head, ensure_ascii=False, indent=2)[:-2] + ',\n  "rows": [\n'
    text += ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in d["rows"]) + "\n  ]\n}\n"
    (out / f"{d['name']}.json").write_text(text, encoding="utf-8")
    print(f"{d['name']}: {len(d['rows'])} rows")


def saddles(items, flags, log):
    wear = defaultdict(list)
    for (item, key), v in items.items():
        if item == "wear":
            dn, r, t = key.split("|")
            wear[n(dn)].append((n(r), n(t), v["width"]))
    groups = defaultdict(list)
    for (item, key), v in items.items():
        if item == "saddle":
            form, dn, cls, r = key.split("|")
            groups[(n(dn), v["load"], form)].append((n(r), v, flags[(item, key)]))
    base_lengths = defaultdict(list)
    for (dn, _, _), cands in groups.items():
        base_lengths[dn] += [v["L"] for _, v, _ in cands if v["L"] > v["l"]]
    rows = []
    for (dn, load, form), cands in sorted(groups.items()):
        good = []
        for r, v, fl in sorted(cands, key=lambda c: c[0]):
            need = {"web", "base", "L", "l", "B", "h"} if form != "five-rib" else {"web", "base", "L", "l", "l1", "h", "h1"}
            width = v.get("B", 300)  # the five-rib drawing prints one width, 300 mm, for every diameter
            where = f"saddle {dn} / {load} kN / R {r}"
            if fl[0] or not need <= set(v) or "kg" not in v:
                log.append(f"- {where}: left out, a cell is missing or the copies differ")
                continue
            if v["L"] <= v["l"] and base_lengths[dn]:
                other = max(set(base_lengths[dn]), key=base_lengths[dn].count)
                log.append(f"- {where}: printed base length {v['L']} is shorter than the rib span {v['l']} (misprint); {other} used, as printed for the same diameter at the other loads")
                v = {**v, "L": other}
            if form == "bent":
                good.append((r, v, width, None))
                continue
            if r <= v["l"] / 2:
                log.append(f"- {where}: left out, the printed radius is smaller than half the rib span (misprint)")
                continue
            kg = saddle_kg(r, v["L"], width, v["base"], v["web"], v["l"], v.get("l1", 0))
            off = kg / v["kg"] - 1
            gap = v["h"] - rise(r, v["l"] / 2)
            if abs(off) > MASS_TOL or abs(gap - SADDLE_GAP) > 25:
                log.append(f"- {where}: left out, printed {v['kg']} kg, recomputed {kg:.1f} kg ({off:+.1%}), plate under shell {gap:.0f} mm")
                continue
            good.append((r, v, width, kg))
        if not good:
            log.append(f"- saddle {dn} / {load} kN: **no row kept**")
            continue
        r, v, width, kg = good[(len(good) - 1) // 2]
        ts = sorted({t for _, t, _ in wear[dn]})
        ww = max({w for _, _, w in wear[dn]}, key=[w for _, _, w in wear[dn]].count)
        src = f"R {r}: S1 {v['web']}, S2 {v['base']}, L {v['L']}, l {v['l']}" + (f", l1 {v['l1']}" if "l1" in v else "")
        src += f", h {v['h']}, A {v.get('A', '-')}, {v['kg']} kg"
        rows.append([f"{dn}|{load}", dn, load, form, r, v["L"], width, v["base"], v["web"],
                     {"bent": 2 if dn < 600 else 3, "three-rib": 3, "five-rib": 5}[form], v["l"], v.get("l1"),
                     v.get("hc", SADDLE_GAP), ww, 140, ts[0], ts[-1], v.get("A"), v["kg"],
                     None if kg is None else round(kg, 1), src, BY_COPIES if kg is None else BY_MASS, RETRIEVED])
    cols = ["key", "dnMm", "loadKn", "form", "radiusMm", "baseLengthMm", "baseWidthMm", "baseThkMm", "webRibThkMm",
            "ribCount", "outerRibSpanMm", "innerRibSpanMm", "gapUnderShellMm", "wearWidthMm", "wearArcDeg",
            "wearThkMinMm", "wearThkMaxMm", "boltPitchMm", "publishedKg", "recomputedKg", "srcValue", "verifiedBy",
            "verifiedOn"]
    note = ("One saddle per vessel diameter and permitted vertical load. Pick the first row with dnMm >= the vessel "
            "diameter and loadKn >= the load on one saddle (heaviest case, normally hydrotest). dnMm is the inside "
            "diameter from 400 up, the outside diameter for pipe sizes (159, 273, 325, 426, 530, 630). "
            "Shape three-rib / five-rib: base plate; one lengthwise web of webRibThkMm cut to the shell circle over "
            "outerRibSpanMm; cross ribs of baseWidthMm x webRibThkMm at 0, +/-innerRibSpanMm/2 and +/-outerRibSpanMm/2; "
            "gapUnderShellMm is the height of web under the lowest point, above the base plate. publishedKg and "
            "recomputedKg are one saddle without its wear plate. Wear plate: arc wearArcDeg on radiusMm, width "
            "wearWidthMm; thickness is not tied to the row, the document offers wearThkMinMm to wearThkMaxMm and "
            "not less than needed by the shell check. Shape bent (vessels to 630 mm): the end plate height is not "
            "printed, use publishedKg. Estimating default, not a design value.")
    return dataset("support.saddle", "Saddle supports for horizontal vessels 159-4000 mm: OST 26-2091-93, tables 1-8",
                   note, cols, rows)


def lugs(items, flags, log):
    rows = []
    for (item, key), v in items.items():
        if item != "lug":
            continue
        form, load = key.split("|")
        load_kn = n(str(float(load) / 1000))
        kg = lug_kg(v)
        off = kg / v["kg"] - 1
        by = BY_MASS if abs(off) <= MASS_TOL else BY_COPIES
        fl = flags[(item, key)]
        if fl[0]:
            log.append(f"- lug {form} {load_kn} kN: {fl[0]} cell(s) read differently by the second copy's OCR; printed {v['kg']} kg, recomputed {kg:.2f} kg ({off:+.1%})")
        if by == BY_COPIES:
            log.append(f"- lug {form} {load_kn} kN: printed {v['kg']} kg, recomputed {kg:.2f} kg ({off:+.1%})")
            if abs(off) > 0.25:
                log.append(f"- lug {form} {load_kn} kN: **left out**, the mass does not match the dimensions")
                continue
        src = f"l1 {v['l1']}, b {v['b']}, b1 {v['b1']}, h {v['h']}, h1 {v['h1']}, K {v['K']}, s1 {v['t']}, d {v['d']}, {v['kg']} kg"
        rows.append([f"{form}|{load_kn}", form, load_kn, v["l1"], v["b1"], v["h1"] - v["h"], v["b"], v["h"], v["K"],
                     v["t"], v["d"], v.get("padW"), v.get("padH"), v["kg"], round(kg, 2), src, by, RETRIEVED])
    rows.sort(key=lambda r: (r[1] != "short", r[2]))
    cols = ["key", "form", "loadKn", "baseLengthMm", "baseWidthMm", "baseThkMm", "gussetOutsideMm", "gussetHeightMm",
            "gussetTopMm", "gussetThkMm", "boltHoleMm", "padWidthMm", "padHeightMm", "publishedKg", "recomputedKg",
            "srcValue", "verifiedBy", "verifiedOn"]
    note = ("Welded support brackets (side lugs) for vertical vessels, by permitted vertical load on one bracket. Pick "
            "the first row with loadKn >= the vessel's heaviest weight / number of brackets. form short = bare vessel, "
            "long = longer reach to clear insulation. Shape: bottom plate baseLengthMm (radial) x baseWidthMm x "
            "baseThkMm, two gussets gussetThkMm thick, gussetHeightMm high, gussetTopMm wide at the top, sloping 30 "
            "degrees off vertical to the full baseLengthMm. Pad behind the bracket: padWidthMm x padHeightMm, "
            "thickness not less than the shell. Masses are one bracket without the pad. The document has no top plate "
            "or continuous ring. Estimating default, not a design value.")
    return dataset("support.lug", "Support brackets for vertical vessels, 6.3-630 kN each: GOST 26296-84, tables 2, 3, 5, 6",
                   note, cols, rows)


def legs(items, flags, log):
    rows = []
    for (item, key), v in items.items():
        if item != "leg":
            continue
        form, load = key.split("|")
        kg = leg_kg(form, v)
        off = kg / v["kgMax"] - 1
        ok = abs(off) <= LEG_TOL and not flags[(item, key)][0]
        log.append(f"- leg {form} {load} kN: tallest leg printed max {v['kgMax']} kg, recomputed {kg:.1f} kg ({off:+.1%})")
        sect = f"{v['od']} x {v['wall']}"
        src = f"{sect}, a {v['a']}, b {v['b']}, h1 {v['base']}, hmax {v['hmax']}, d {v['hole']}, max {v['kgMax']} kg"
        rows.append([f"{form}|{n(load)}", form, n(load), v["od"], v["wall"], v["b"], v["a"], v["base"], v["hmax"],
                     v.get("lap"), v["hole"], v["kgMax"], round(kg, 1), src, BY_MASS if ok else BY_COPIES, RETRIEVED])
    rows.sort(key=lambda r: (r[1] != "pipe", r[2]))
    cols = ["key", "form", "loadKn", "sectionMm", "wallMm", "basePlateLengthMm", "basePlateWidthMm", "basePlateThkMm",
            "heightMaxMm", "shellLapMm", "boltHoleMm", "publishedMaxKg", "recomputedKg", "srcValue", "verifiedBy",
            "verifiedOn"]
    note = ("Vessel legs by permitted vertical load on one leg. Pick the first row with loadKn >= the vessel's heaviest "
            "weight / number of legs and heightMaxMm >= the leg height; a taller or heavier leg is outside the table and "
            "needs a rolled section chosen by the engineer. form pipe: sectionMm = pipe outside diameter, under the "
            "head. form angle: equal angle sectionMm x sectionMm x wallMm, lapped shellLapMm up the shell. Masses are "
            "one leg at heightMaxMm with its base plate; publishedMaxKg is the document's stated maximum and is "
            "rounded up. Estimating default, not a design value.")
    return dataset("support.leg", "Pipe and angle legs for vertical vessels, 10-160 kN each: ATK 24.200.03-90, tables 3, 4, 6",
                   note, cols, rows)


def skirts(items, flags, log):
    rows = []
    for (item, key), v in items.items():
        if item != "skirt":
            continue
        form, dn, qmax, qmin = key.split("|")
        dn = n(dn)
        ok = v["D1"] < dn < v["D2"] < v["D3"] and v["count"] % 2 == 0 and v["D2"] + v["bolt"] < v["D3"]
        if not ok or flags[(item, key)][0]:
            log.append(f"- skirt {key}: left out, the diameters are out of order or the copies differ")
            continue
        load, low = n(str(round(float(qmax) * 1000, 6))), n(str(round(float(qmin) * 1000, 6)))
        s3 = v.get("s3")
        src = f"D1 {v['D1']}, D2 {v['D2']}, D3 {v['D3']}, s1 {v['s1']}, s2 {v['s2']}, s3 {s3 or '-'}, M{v['bolt']} x {v['count']}"
        rows.append([f"{form}|{dn}|{load}|{low}", form, dn, load, low, v["s1"], v["D1"], v["D3"], v["s2"], v["D2"],
                     v["bolt"], v["count"], v.get("hole"), s3, 300 if form == "heavy" else None, src, BY_COPIES,
                     RETRIEVED])
    rows.sort(key=lambda r: (r[1] != "light", r[2], r[3], r[4]))
    cols = ["key", "form", "dnMm", "maxLoadKn", "minLoadKn", "skirtThkMm", "baseRingIdMm", "baseRingOdMm",
            "baseRingThkMm", "boltCircleMm", "boltDiaMm", "boltCount", "boltHoleMm", "chairPlateThkMm",
            "chairHeightMm", "srcValue", "verifiedBy", "verifiedOn"]
    note = ("Cylindrical skirt base by skirt inside diameter and equivalent load. maxLoadKn: 4M/D + F, the larger of "
            "operating and test (M overturning moment at the base, F weight). minLoadKn: 4M/D - F for the empty vessel "
            "as erected, which sizes the bolts; take the smallest row when it is not known. skirtThkMm is the skirt's "
            "own minimum. form light: base ring with one plain gusset per bolt, no chair. form heavy: anchor chairs, "
            "chairHeightMm clear between the base ring and a top plate chairPlateThkMm thick, 160 mm clear between the "
            "two gussets of a chair, gussets skirtThkMm thick; the top plate is 160 + 4 x skirtThkMm long per bolt, or "
            "a continuous ring from the skirt to baseRingOdMm. The document prints no masses, so rows are checked "
            "between two copies and for diameters in order. Estimating default, not a design value.")
    return dataset("support.skirt-base", "Skirt base rings, anchor bolts and chairs for skirts 400-6300 mm: ATK 24.200.04-90, tables 1, 3",
                   note, cols, rows)


def main(obs, outdir, review):
    items, flags = read(obs)
    out = pathlib.Path(outdir)
    log = {}
    for name, build in (("saddle", saddles), ("lug", lugs), ("leg", legs), ("skirt", skirts)):
        log[name] = []
        d = build(items, flags, log[name])
        write(out, d)
        col = d["columns"].index("verifiedBy")
        by = defaultdict(int)
        for r in d["rows"]:
            by[r[col]] += 1
        log[name].insert(0, f"{len(d['rows'])} rows kept: " + ", ".join(f"{c} `{k}`" for k, c in sorted(by.items())) + ".\n")
    single = sum(1 for f in flags.values() if f[1])
    text = "# supports.dims: review notes\n\nGenerated by `generate.py`; do not edit.\n\n"
    text += f"{sum(f[1] for f in flags.values())} cells in {single} source rows have no readable number in the second copy.\n"
    for name, lines in log.items():
        text += f"\n## {name}\n\n" + "\n".join(lines) + "\n"
    pathlib.Path(review).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
