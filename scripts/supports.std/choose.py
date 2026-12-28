#!/usr/bin/env python3
"""Pick a support from the vessel, first by size and then by load. Reference for the app's automatic selection.

Usage: python -I scripts/supports.std/choose.py     (prints a few worked vessels)

1. By size: the first row of the *-std table that fits the shell outside diameter.
2. By load: that table prints no load rating, so its row is compared with the load-rated support.* tables. The rating
   given to a row is the load of the heaviest rated support whose governing part is not thicker or larger than its own.
   This is an estimate for choosing default sizes, not a strength calculation.
3. When the load on one support is above that rating, or the vessel is outside the size range, the load-rated table
   gives the support instead. `why` says so in words the app can show. None means neither table covers the vessel.
Loads are the heaviest case (normally the vessel full of water) divided by the number of supports, in kN.
"""
from __future__ import annotations

import json
import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
KG = 7.85e-6           # kg/mm3
G = 9.81
ROUNDING = 1.005       # 254.0 against 253, 76.2 against 76: the same size in inches and in millimetres
GAP = 180              # mm under the lowest point of the shell, from support.saddle; not printed in the standard-detail sheets


def table(name):
    d = json.loads((ROOT / "datasets" / f"{name}.json").read_text(encoding="utf-8"))
    return [dict(zip(d["columns"], r)) for r in d["rows"]]


def full_of_water_kg(inside, length, wall, extra=1.10):
    """Cylinder and two 2:1 heads in steel (extra for nozzles and fittings), full of water. mm in, kg out."""
    d, t = inside / 1000, wall / 1000
    water = 1000 * (math.pi / 4 * d * d * length / 1000 + math.pi / 12 * d ** 3)
    steel = 7850 * t * (math.pi * (d + t) * length / 1000 + 2 * 1.084 * d * d)     # 2:1 head surface 1.084 D^2
    return water + steel * extra


# ---- saddles ----------------------------------------------------------------------------------------------------

def saddle_rating(row):
    """kN: heaviest rated saddle of the next diameter up whose web is no thicker; thinner webs count in proportion."""
    rated = table("support.saddle")
    dn = min((r["dnMm"] for r in rated if r["dnMm"] >= row["odMm"] / ROUNDING and r["form"] != "bent"), default=None)
    if dn is None:
        return None
    same = [r for r in rated if r["dnMm"] == dn]
    web = row["webThkMm"] * ROUNDING
    fit = [r["loadKn"] for r in same if r["webRibThkMm"] <= web]
    return max(fit) if fit else round(same[0]["loadKn"] * row["webThkMm"] / same[0]["webRibThkMm"])


def saddle(od, load_kn, form="concrete"):
    row = next((r for r in table("support.saddle-std") if r["form"] == form and r["odMm"] >= od), None)
    rating = row and saddle_rating(row)
    if row and load_kn <= rating:
        return {"from": "support.saddle-std", "key": row["key"], "row": row,
                "why": f"standard size for {row['odIn']} in, checked to about {rating} kN on each saddle"}
    heavy = next((r for r in table("support.saddle") if 2 * r["radiusMm"] >= od and r["loadKn"] >= load_kn
                  and r["form"] != "bent"), None)
    if heavy is None:
        return None
    why = (f"{load_kn:.0f} kN on each saddle is more than the {rating} kN of the standard size" if row
           else "vessel is larger than the standard sizes")
    return {"from": "support.saddle", "key": heavy["key"], "row": heavy, "why": f"{why}; heavier saddle used"}


def saddle_kg(row, od, gap=GAP):
    """One concrete / steel form saddle without and with its wear plate, kg."""
    r = od / 2 + row["wearThkMm"]
    half = (row["baseLengthMm"] - 25.4) / 2
    rise = lambda x: r - math.sqrt(r * r - x * x)  # noqa: E731
    web = 2 * half * gap + 2 * (r * half - 0.5 * (half * math.sqrt(r * r - half * half) + r * r * math.asin(half / r)))
    n, wide = row["innerRibCount"], row["ribWidthMm"] - row["webThkMm"]
    at = [-half + 2 * half * (i + 1) / (n + 1) for i in range(n)]
    volume = row["baseLengthMm"] * row["baseWidthMm"] * row["baseThkMm"] + web * row["webThkMm"]
    volume += 2 * (gap + rise(half)) * wide * row["webThkMm"]
    volume += sum(gap + rise(abs(x)) for x in at) * wide * (row["innerRibThkMm"] or 0)
    arc = (od + row["wearThkMm"]) * math.pi / 3 + 2 * od / 2 / 10
    wear = arc * row["wearWidthMm"] * row["wearThkMm"]
    return volume * KG, (volume + wear) * KG


# ---- legs -------------------------------------------------------------------------------------------------------

def leg_rating(row):
    """kN: heaviest rated angle leg not larger and not thicker. A beam is compared by steel area only."""
    rated = [r for r in table("support.leg") if r["form"] == "angle"]
    if row["form"] == "beam":
        kg = next(s["kgPerM"] for s in table("section.us") if s["designation"] == row["section"])
        area = kg / 1000 / KG
        return max(r["loadKn"] for r in rated if (2 * r["sectionMm"] - r["wallMm"]) * r["wallMm"] <= area)
    size, _, thk = row["section"][1:].split("X")
    num, den = thk.split("/")
    size, thk = float(size) * 25.4 * ROUNDING, 25.4 * int(num) / int(den) * ROUNDING
    return max(r["loadKn"] for r in rated if r["sectionMm"] <= size and r["wallMm"] <= thk)


def leg(od, load_kn, height):
    """load_kn is on one leg of the row's own leg count; height from base to tangent line, mm."""
    row = next((r for r in table("support.leg-std") if r["odMaxMm"] >= od), None)
    rating = row and leg_rating(row)
    if row and load_kn <= rating:
        return {"from": "support.leg-std", "key": row["key"], "row": row,
                "why": f"standard size for up to {row['odToIn']} in, checked to about {rating} kN on each leg"}
    heavy = next((r for r in table("support.leg") if r["loadKn"] >= load_kn and r["heightMaxMm"] >= height), None)
    if heavy is None:
        return None
    why = (f"{load_kn:.0f} kN on each leg is more than the {rating} kN of the standard size" if row
           else "vessel is larger than the standard sizes")
    return {"from": "support.leg", "key": heavy["key"], "row": heavy, "why": f"{why}; heavier leg used"}


# ---- lugs -------------------------------------------------------------------------------------------------------

def lug_rating(row):
    """kN: heaviest rated bare-vessel bracket that is not taller; height sets the load on the shell."""
    height = (row["gussetHeightMm"] + row["basePlateThkMm"] + row["topPlateThkMm"]) * ROUNDING
    return max(r["loadKn"] for r in table("support.lug")
               if r["form"] == "short" and r["gussetHeightMm"] + r["baseThkMm"] <= height)


def lug(load_kn):
    for row in table("support.lug-std"):
        if load_kn <= lug_rating(row):
            return {"from": "support.lug-std", "key": row["key"], "row": row,
                    "why": f"standard lug type {row['form']}, checked to about {lug_rating(row)} kN on each lug"}
    heavy = next((r for r in table("support.lug") if r["form"] == "short" and r["loadKn"] >= load_kn), None)
    return heavy and {"from": "support.lug", "key": heavy["key"], "row": heavy,
                      "why": f"{load_kn:.0f} kN on each lug is more than the standard lugs carry; heavier bracket used"}


# ---- skirts -----------------------------------------------------------------------------------------------------

def chair(skirt_id, max_kn, min_kn, form=None):
    """Bolt size and count from the overturning loads (see support.skirt-base), then the chair by bolt size.
    form None: A, without a top plate, for a light base with bolts up to 1 in, otherwise B."""
    bases = table("support.skirt-base")
    dn = min((r["dnMm"] for r in bases if r["dnMm"] >= skirt_id), default=None)
    base = next((r for r in bases if r["dnMm"] == dn and r["maxLoadKn"] >= max_kn and r["minLoadKn"] >= min_kn), None)
    if base is None:
        return None
    chairs = [r for r in table("support.skirt-chair-std") if r["boltMm"] * 1.06 >= base["boltDiaMm"]]    # M24 is 1 in
    form = form or ("A" if base["form"] == "light" and any(r["form"] == "A" for r in chairs) else "B")
    row = next((r for r in chairs if r["form"] == form), None)
    return row and {"from": "support.skirt-chair-std", "key": row["key"], "row": row, "boltCount": base["boltCount"],
                    "why": f"{base['boltCount']} anchor bolts of {row['boltIn']} in for the overturning load"}


# ---- attachments -------------------------------------------------------------------------------------------------

def full_pipe_kg_per_m(od, wall):
    """Steel pipe full of water; mm in."""
    bore = od - 2 * wall
    return math.pi / 4 * ((od ** 2 - bore ** 2) * 7850 + bore ** 2 * 1000) / 1e6


def pipe_support(nps, schedule, length_m, arm_mm):
    """Lightest bracket for length_m of the pipe full of water, arm_mm from shell to pipe. None: design it (20 in up)."""
    pipe = next(r for r in table("pipe.b36") if (r["nps"], r["schedule"]) == (nps, schedule))
    load = full_pipe_kg_per_m(pipe["odMm"], pipe["wallMm"]) * length_m * G / 1000
    fit = [r for r in table("attach.pipe-support-std") if r["nps"] == nps and r["armMm"] >= arm_mm
           and (r["loadKn"] is None or r["loadKn"] >= load)]
    row = min(fit, key=lambda r: (r["armMm"], r["massKg"] or 0), default=None)
    return row and {"from": "attach.pipe-support-std", "key": row["key"], "row": row,
                    "why": f"{length_m:g} m of {nps} in pipe full of water is {load:.0f} kN"}


def column_davit(load_kg, reach_mm):
    return next((r for r in table("attach.column-davit-std") if r["loadKg"] >= load_kg and r["reachMaxMm"] >= reach_mm), None)


def skirt_opening(od):
    rows = table("attach.skirt-opening-std")
    return next((r for r in reversed(rows) if r["odMm"] <= od * ROUNDING), rows[0])


def insulation_ring(form, thickness_mm):
    return next((r for r in table("attach.insulation-ring-std")
                 if r["form"] == form and r["insulationMm"] * 1.02 >= thickness_mm), None)       # 50 is 2 in, 102 is 4 in


if __name__ == "__main__":
    for inside, length, wall in ((1200, 3000, 10), (2400, 6000, 10), (3200, 5000, 12), (3200, 20000, 16), (3600, 12000, 16), (4000, 12000, 16)):
        load = full_of_water_kg(inside, length, wall) * G / 2 / 1000
        s = saddle(inside + 2 * wall, load)
        kg = "" if s["from"] == "support.saddle" else " %.0f kg, %.0f kg with wear plate" % saddle_kg(s["row"], inside + 2 * wall)
        print(f"drum {inside} x {length}, {load:.0f} kN each: {s['key']}, web {s['row'].get('webThkMm') or s['row'].get('webRibThkMm')} mm.{kg} {s['why']}")
    for od in (600, 900, 1200, 1600, 1800, 1900, 2100, 2700, 3000):
        wt = full_of_water_kg(od - 20, 2 * od, 10) * G / 1000
        s, g = leg(od, wt / 4, 1000), lug(wt / 4)
        print(f"vertical {od} OD x {2 * od}, {wt / 4:.0f} kN each: leg {s and (s['key'], s['row'].get('section'), s['why'])}; lug {g['key']}: {g['why']}")
    for n in table("support.lug-std"):
        print(n["key"], lug_rating(n))
    print([(r["odIn"], saddle_rating(r)) for r in table("support.saddle-std") if r["form"] == "concrete" and r["odIn"] >= 30])
