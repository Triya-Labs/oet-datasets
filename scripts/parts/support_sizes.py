#!/usr/bin/env python3
"""Choose the default sizes of the built-in saddles, legs, support lugs, beams, rings and trunnions.

Usage: python -I scripts/parts/support_sizes.py     (prints the tables; generate.py puts them into the parts)

First choice is the standard-detail tables (support.saddle-std, support.leg-std, support.lug-std; see
scripts/supports.std/SOURCE.md): saddles and legs by shell OD, lugs by the load on one lug. Outside their range the
load-rated tables take over (support.saddle, support.leg, support.lug; scripts/supports.dims/SOURCE.md).

A part's table can follow one input only, the OD, so a load is that of a design vessel: length 3 x OD, full of water,
wall max(8 mm, OD/200), steel x 1.3 for heads, nozzles and fittings. Tonnage then checks the vessel's own load
and moves up a size where that is needed (its KERNEL 4.2, the rule of scripts/supports.std/choose.py). The skirt base goes
by anchor bolt size.

Outside every table:
Saddles above 4040 mm: the saddle of a 4337 mm vessel in a published US software report
          (verification/support.saddle.json), with the clear height of the smaller sizes.
Legs      above 160 kN: the smallest Sch 40 pipe that carries the load as a column with 10 % of it sideways at the
          vessel (AISC ASD, K = 2, 1500 mm); base plate for 5 MPa on concrete.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/supports.std"))
import choose  # noqa: E402

OD_CLASSES = [800, 1200, 1400, 1600, 2000, 2500, 3000, 3500, 4000]     # lugs and larger legs: upper bounds, mm; the last also above
WEAR_FIT = 8                    # mm: a saddle of cradle radius R takes a shell of OD <= 2 (R - 8 mm wear plate)
LOAD_MARGIN = 1.05              # a design load up to 5 % over the permitted one still takes that row
PAD_FREE = 9.525                # mm (3/8 in): no pad behind a standard lug from this shell thickness up; the limit for
                                # stainless shells, also used for carbon steel (1/4 in there), whose material a part does not know
MIN_PLATE = 8                   # mm: thinner lug plates are not used on vessels
PLATES = [12, 16, 20, 25, 30, 36, 40]
G = 9.81
FY, E = 240.0, 200000.0         # MPa: SA-106 Gr.B yield, steel modulus
PLATE_BENDING = 165.0           # MPa: 0.66 x 250 (IS 2062 / A36 class plate)
BEARING = 5.0                   # MPa on the foundation concrete
LEG_LENGTH = 1500.0
SIDE_LOAD = 0.10


def rows(name: str) -> list[dict]:
    d = json.loads((ROOT / f"datasets/{name}.json").read_text())
    return [dict(zip(d["columns"], r)) for r in d["rows"]]


def full_weight_kg(od: float) -> float:
    d = od / 1000
    t = max(8.0, od / 200) / 1000
    water = 1000 * (math.pi / 4 * d * d * 3 * d + 2 * math.pi / 24 * d ** 3)       # shell + two 2:1 heads
    steel = 7850 * 1.3 * math.pi * d * (3 * d + d / 2) * t
    return water + steel


def count(od: float) -> int:
    """Legs or lugs round the vessel."""
    return 4 if od <= 2500 else 8


def support_load_kn(od: float, n: int) -> float:
    return full_weight_kg(od) * G / n / 1000


# ---- saddles ---------------------------------------------------------------------------------------------------

def saddle_values(r: dict) -> dict:
    return {"w_s": r["baseWidthMm"], "t_p": r["webRibThkMm"], "t_base": r["baseThkMm"], "n_ribs": r["ribCount"],
            "h_gap": r["gapUnderShellMm"], "w_wear": r["wearWidthMm"], "t_wear": 0, "w_rib": r["baseWidthMm"],
            "t_rib": r["webRibThkMm"]}


def std_saddle_rows() -> list[dict]:
    return [r for r in rows("support.saddle-std") if r["form"] == "concrete"]


def std_saddle_values(r: dict) -> dict:
    """The end ribs are as thick as the web; all ribs stand on one side of it."""
    return {"w_s": r["baseWidthMm"], "t_p": r["webThkMm"], "t_base": r["baseThkMm"], "n_ribs": r["innerRibCount"] + 2,
            "h_gap": choose.GAP, "w_wear": r["wearWidthMm"], "t_wear": r["wearThkMm"],
            "w_rib": round(r["ribWidthMm"] - r["webThkMm"], 3), "t_rib": r["innerRibThkMm"] or r["webThkMm"]}


def saddle_rows() -> list[tuple[int, dict]]:
    """(largest shell OD, dataset row) per vessel diameter of the dataset, at the design vessel's load."""
    out = []
    table = [r for r in rows("support.saddle") if r["dnMm"] >= 800]
    for dn in sorted({r["dnMm"] for r in table}):
        sizes = [r for r in table if r["dnMm"] == dn]
        od = 2 * (sizes[0]["radiusMm"] - WEAR_FIT)
        fit = [r for r in sizes if r["loadKn"] * LOAD_MARGIN >= support_load_kn(od, 2)]
        # A diameter listed for one (heavy) load only would make a 1100 mm saddle heavier than a 1200 mm one.
        if fit and len(sizes) > 1:
            out.append((od, fit[0]))
    return out


def large_saddle() -> dict:
    reports = json.loads((ROOT / "verification/support.saddle.json").read_text())["reports"]
    r = max(reports, key=lambda x: x["radius"])
    tens = lambda v: round(v / 10) * 10  # noqa: E731
    return {"w_s": tens(r["B"]), "t_p": round(r["web"]), "t_base": round(r["base"]), "n_ribs": int(r["ribs"]),
            "h_gap": rows("support.saddle")[-1]["gapUnderShellMm"],
            "w_wear": tens(r["wearW"]), "t_wear": 0, "w_rib": tens(r["B"]), "t_rib": round(r["web"])}


def saddle_table() -> list[dict]:
    """The standard details to 144 in, then the load-rated rows. Plates never get thinner as the vessel grows."""
    standard = [(r["odMm"], std_saddle_values(r)) for r in std_saddle_rows()]
    larger = [(od, saddle_values(r)) for od, r in saddle_rows() if od > standard[-1][0]] + [(None, large_saddle())]
    out, t_p, t_base = [], 0, 0
    for od, v in standard + larger:
        t_p, t_base = max(t_p, v["t_p"]), max(t_base, v["t_base"])
        rib = v["t_rib"] if (od, v) in standard else t_p
        out.append((od, {**v, "t_p": t_p, "t_base": t_base, "t_rib": rib}))
    return merged(out)


# ---- legs ------------------------------------------------------------------------------------------------------

def pipes_sch40() -> list[tuple[int, float, float]]:
    """(NPS, OD, wall) of the commonly stocked whole sizes from 3 up (not 5, 7, 9)."""
    return sorted((int(r["nps"]), r["odMm"], r["wallMm"]) for r in rows("pipe.b36")
                  if r["schedule"] == "40" and str(r["nps"]).isdigit() and (int(r["nps"]) == 3 or int(r["nps"]) in range(4, 61, 2)))


def allowable_axial(kl_r: float) -> float:
    """AISC ASD (9th ed.) E2: allowable axial stress of a column, MPa."""
    cc = math.sqrt(2 * math.pi ** 2 * E / FY)
    if kl_r >= cc:
        return 12 * math.pi ** 2 * E / (23 * kl_r ** 2)
    x = kl_r / cc
    return (1 - x * x / 2) * FY / (5 / 3 + 3 * x / 8 - x ** 3 / 8)


def leg_use(od: float, wall: float, load: float) -> float:
    """Interaction of one pipe leg under `load` N: axial + side load bending at the vessel."""
    d = od - 2 * wall
    area = math.pi / 4 * (od ** 2 - d ** 2)
    inertia = math.pi / 64 * (od ** 4 - d ** 4)
    kl_r = 2 * LEG_LENGTH / math.sqrt(inertia / area)
    if kl_r > 200:
        return math.inf
    bending = SIDE_LOAD * load * LEG_LENGTH * (od / 2) / inertia
    return load / area / allowable_axial(kl_r) + bending / (0.66 * FY)


def leg_values(od: float) -> dict:
    kn = support_load_kn(od, count(od))
    fit = [r for r in rows("support.leg") if r["form"] == "pipe" and r["loadKn"] >= kn and r["heightMaxMm"] >= LEG_LENGTH]
    if fit:
        r = fit[0]
        # the smallest NPS not thinner than the published pipe; square base plate of the published area
        nps = next(n for n, d, _ in pipes_sch40() if d >= r["sectionMm"])
        a = round(math.sqrt(r["basePlateLengthMm"] * r["basePlateWidthMm"]) / 10) * 10
        t = r["basePlateThkMm"]
    else:
        nps, d, _ = next(p for p in pipes_sch40() if leg_use(p[1], p[2], kn * 1000) <= 1)
        a = math.ceil(max(d + 100, math.sqrt(kn * 1000 / BEARING)) / 10) * 10
        arm = (a - 0.8 * d) / 2                                                     # AISC base plate cantilever
        t = max(30, next(p for p in PLATES if p >= arm * math.sqrt(3 * kn * 1000 / a ** 2 / PLATE_BENDING)))
    return {"n_legs": count(od), "NPS_leg": nps, "a_base": a, "t_base": t}


def std_leg_values(r: dict) -> dict:
    """`section` is a designation: generate.py puts it in the table row's `sections`, beside the numbers."""
    if not any(x["designation"] == r["section"] for x in rows("section.us")):
        raise KeyError(f"{r['section']} is not in section.us")
    return {"n_legs": r["legCount"], "NPS_leg": 0, "a_base": r["basePlateLengthMm"], "t_base": r["basePlateThkMm"],
            "section": r["section"]}


def leg_table() -> list[dict]:
    """Angles and beams to 120 in, pipe legs above."""
    standard = [(r["odMaxMm"], std_leg_values(r)) for r in rows("support.leg-std")]
    return merged(standard + [(od, leg_values(od)) for od in OD_CLASSES if od > standard[-1][0]])


# ---- lugs ------------------------------------------------------------------------------------------------------

def lug_row(od: float) -> dict:
    kn = support_load_kn(od, count(od))
    return next(r for r in rows("support.lug") if r["form"] == "short" and r["loadKn"] >= kn
                and min(r["baseThkMm"], r["gussetThkMm"]) >= MIN_PLATE)


def std_lug_row(od: float) -> dict | None:
    kn = support_load_kn(od, count(od))
    return next((r for r in rows("support.lug-std") if kn <= choose.lug_rating(r)), None)


def top_past_gusset() -> float:
    """mm the top plate reaches past the gussets: 1/2 in on both standard lugs."""
    (past,) = {round(r["topPlateReachMm"] - r["gussetTopMm"], 3) for r in rows("support.lug-std")}
    return past


def lug_values(od: float) -> dict:
    """The base plate reach is not in the standard details: it is that of the rated bracket for the same load.

    `type` is the arrangement the source draws: 2 with a top plate (standard details), 1 without (rated brackets). A
    rated bracket still gets top plate sizes, for an engineer who picks a top plate or continuous rings: as thick as its
    gussets, reaching as far past them as on the standard details.
    """
    r, p = lug_row(od), std_lug_row(od)
    if p:
        return {"type": 2, "n_lugs": count(od), "l_base": r["baseLengthMm"], "w_base": p["plateWidthMm"], "t_base": p["basePlateThkMm"],
                "h_g": p["gussetHeightMm"], "w_g": p["gussetTopMm"], "h_toe": p["gussetToeMm"], "t_g": p["gussetThkMm"],
                "l_top": p["topPlateReachMm"], "t_top": p["topPlateThkMm"], "w_pad": p["padWidthMm"], "h_pad": p["padHeightMm"], "t_free": PAD_FREE}
    toe = max(0.0, r["gussetHeightMm"] - (r["baseLengthMm"] - r["gussetTopMm"]) * math.sqrt(3))
    return {"type": 1, "n_lugs": count(od), "l_base": r["baseLengthMm"], "w_base": r["baseWidthMm"], "t_base": r["baseThkMm"],
            "h_g": r["gussetHeightMm"], "w_g": r["gussetTopMm"], "h_toe": round(toe, 1), "t_g": r["gussetThkMm"],
            "l_top": round(r["gussetTopMm"] + top_past_gusset(), 3), "t_top": r["gussetThkMm"], "w_pad": r["padWidthMm"],
            "h_pad": r["padHeightMm"], "t_free": 0}


# ---- skirt base ------------------------------------------------------------------------------------------------

BOLT_FIT = 1.06                 # an M24 bolt takes the 1 in row, as in choose.chair


def skirt_table() -> list[dict]:
    """Base ring and anchor chair by anchor bolt diameter. `h_g` is the clear gusset height."""
    out = []
    for r in rows("support.skirt-chair-std"):
        if r["form"] != "B":
            continue
        out.append((round(r["boltMm"] * BOLT_FIT, 3), {
            "w_ring": r["ringWidthMm"], "p_out": round(r["skirtToBoltMm"] + r["boltToEdgeMm"], 3), "t_ring": r["baseRingThkMm"],
            "h_g": round(r["heightMm"] - r["baseRingThkMm"] - r["topPlateThkMm"], 3), "t_g": r["gussetThkMm"],
            "l_top": r["topPlateLengthMm"], "t_top": r["topPlateThkMm"]}))
    return merged(out)


def tank_chair_table() -> list[dict]:
    """The same chairs without the base ring, for the anchors of a tank."""
    names = ("p_out", "h_g", "t_g", "l_top", "t_top")
    return merged([(r["odMaxMm"], {k: r["values"][k] for k in names}) for r in skirt_table()])


def stacking_table() -> list[dict]:
    """The saddle sizes that a saddle between two stacked exchangers shares with one on the ground."""
    names = ("w_s", "t_p", "t_base", "n_ribs", "w_rib", "w_wear", "t_wear")
    return merged([(r["odMaxMm"], {k: r["values"][k] for k in names}) for r in saddle_table()])


# ---- attachments and internals ---------------------------------------------------------------------------------
# Estimating proportions, not strength checks: they give a realistic weight where the engineer has not typed a size.

BEAM_SPANS = [2000, 3000, 4000, 5000, 6000, 7000, 8000]      # upper bounds, mm; the last class is open
BEAM_DEPTH = {"beam": 20, "heavy_beam": 15}                  # span / depth: trays and demisters; catalyst beds
SHOCK = 1.5                                                  # on the lifted weight
TRUNNION_BENDING = 60.0                                      # MPa in the pipe stub: low, because the shell under it governs


def section_depth(designation: str) -> int:
    return int(designation.split()[1])


def beam_section(depth: float) -> str:
    """The shallowest medium channel up to 200, or medium beam above, that is at least `depth` mm deep."""
    names = [r["designation"] for r in rows("section.is")]
    fit = [n for n in names if (n.startswith("ISMC ") and "@" not in n and section_depth(n) <= 200)
           or (n.startswith("ISMB ") and "@" not in n and section_depth(n) >= 250)]
    fit.sort(key=section_depth)
    return next((n for n in fit if section_depth(n) >= depth), fit[-1])


def beam_table(kind: str) -> list[dict]:
    ratio = BEAM_DEPTH[kind]
    spans: list[float | None] = [*BEAM_SPANS, None]
    return merged([(s, {"section": beam_section((s or 10000) / ratio)}) for s in spans])


RING_ANGLES = [(2000, "ISA 65X65X6"), (3000, "ISA 75X75X8"), (4500, "ISA 100X100X10"), (None, "ISA 150X150X12")]


def ring_angle_table() -> list[dict]:
    """Rolled angle rings, a leg of about 1/30 of the shell OD."""
    known = {r["designation"] for r in rows("section.is")}
    if not {a for _, a in RING_ANGLES} <= known:
        raise KeyError("a ring angle is not in section.is")
    return merged([(od, {"Angle_size": int(a.split()[1].split("X")[0]), "section": a}) for od, a in RING_ANGLES])


def trunnion_table() -> list[dict]:
    """Two pipe stubs (XS) by the empty weight they lift: sling at mid length, bending at TRUNNION_BENDING."""
    walls = {r["nps"]: (r["odMm"], r["wallMm"]) for r in rows("pipe.b36") if r["schedule"] == "XS"}
    tens = lambda v: math.ceil(v / 10) * 10  # noqa: E731
    out = []
    for nps in ("6", "8", "10", "12", "14", "16", "18", "20", "24"):
        od, wall = walls[nps]
        z = math.pi / 32 * (od ** 4 - (od - 2 * wall) ** 4) / od
        length = max(150, tens(0.75 * od))
        load = TRUNNION_BENDING * z / (length / 2)                                   # N on one stub
        weight = math.floor(2 * load / (SHOCK * G) / 100) * 100
        out.append((weight, {"NPS_tr": int(nps), "L_tr": length, "d_cap": tens(od + 50), "t_cap": 12 if od < 250 else 16 if od < 450 else 20,
                             "a_pad": tens(1.5 * od)}))
    return merged(out)


# ---- tables ----------------------------------------------------------------------------------------------------

def merged(classes: list[tuple[float | None, dict]]) -> list[dict]:
    """[{odMaxMm, values}] (skirt: bolt diameter; trunnion: empty weight in kg), neighbouring equal classes joined; the last class is open-ended."""
    out: list[dict] = []
    for od, values in classes:
        if out and out[-1]["values"] == values:
            out[-1]["odMaxMm"] = od
        else:
            out.append({"odMaxMm": od, "values": values})
    out[-1]["odMaxMm"] = None
    return out


def sizes() -> dict:
    return {"saddle": saddle_table(), "leg": leg_table(),
            "lug": merged([(od, lug_values(od)) for od in OD_CLASSES]), "skirt": skirt_table(),
            "stacking": stacking_table(), "tank_chair": tank_chair_table(), "trunnion": trunnion_table(),
            "ring_angle": ring_angle_table(), **{k: beam_table(k) for k in BEAM_DEPTH}}


if __name__ == "__main__":
    for part, table in sizes().items():
        for row in table:
            print(part, f"up to {row['odMaxMm'] or 'any'}", row["values"])
    sys.exit(0)
