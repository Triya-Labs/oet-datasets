#!/usr/bin/env python3
"""Compute the size tables of the built-in saddles, legs and support lugs, by shell OD.

Usage: python -I scripts/parts/support_sizes.py [out sizes.json]

These are Tonnage's own estimating sizes, not a published standard: replace them with your company's table.

Saddles   width: least-squares line through the saddle widths of four published worked examples
          (input/published-saddles.csv), at the upper OD of each class, to 10 mm. Plate thicknesses: step rule
          SADDLE_PLATES, compared with the same examples in test_parts.py.
Legs      smallest Sch 40 pipe (datasets/pipe.b36.json) that carries the vessel full of water.
Lugs      bracket depth, gusset and plate thickness that carry the same vessel.

Design vessel for legs and lugs: length 3 x OD, full of water, wall max(8 mm, OD/200), steel weight x 1.3 for heads,
nozzles and fittings. A horizontal load of 10 % of the weight acts at the vessel. Working stresses are AISC ASD.
"""
from __future__ import annotations

import csv
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]

OD_CLASSES = [800, 1200, 1600, 2000, 2500, 3000, 3500, 4000, 5000]      # upper bounds, mm; the last also above
LOAD_CLASSES = OD_CLASSES[:-1]                                           # legs and lugs: larger vessels stand on skirts
SADDLE_PLATES = [(1200, 10, 16), (2000, 12, 20), (3000, 12, 25), (4000, 16, 25), (5000, 20, 30)]  # OD <=, web/ribs/wear, base
SADDLE_HEIGHTS = [(2000, 200), (5000, 250)]                             # OD <=, clear height below the shell
PLATES = [10, 12, 16, 20, 25, 28, 32, 36, 40, 45, 50, 56, 63]

G = 9.81
FY, E = 240.0, 200000.0         # MPa: SA-106 Gr.B yield, steel modulus
PLATE_BENDING = 165.0           # MPa: 0.66 x 250 (IS 2062 / A36 class plate)
BEARING = 5.0                   # MPa on the foundation concrete
LEG_LENGTH = 1500.0
SIDE_LOAD = 0.10
LUG_UNEVEN = 1.25               # share of the most loaded lug over the average


def plate(t: float, least: float = 10) -> int:
    return next(p for p in PLATES if p >= max(t, least))


def count(od: float) -> int:
    """Legs or lugs round the vessel."""
    return 4 if od <= 3000 else 8


def full_weight_kg(od: float) -> float:
    d = od / 1000
    t = max(8.0, od / 200) / 1000
    water = 1000 * (math.pi / 4 * d * d * 3 * d + 2 * math.pi / 24 * d ** 3)       # shell + two 2:1 heads
    steel = 7850 * 1.3 * math.pi * d * (3 * d + d / 2) * t
    return water + steel


def allowable_axial(kl_r: float) -> float:
    """AISC ASD (9th ed.) E2: allowable axial stress of a column, MPa."""
    cc = math.sqrt(2 * math.pi ** 2 * E / FY)
    if kl_r >= cc:
        return 12 * math.pi ** 2 * E / (23 * kl_r ** 2)
    x = kl_r / cc
    return (1 - x * x / 2) * FY / (5 / 3 + 3 * x / 8 - x ** 3 / 8)


def leg_use(od: float, wall: float, load: float) -> float:
    """Interaction of one pipe leg: axial + side load bending at the vessel; pinned foot, K = 2."""
    d = od - 2 * wall
    area = math.pi / 4 * (od ** 2 - d ** 2)
    inertia = math.pi / 64 * (od ** 4 - d ** 4)
    kl_r = 2 * LEG_LENGTH / math.sqrt(inertia / area)
    if kl_r > 200:
        return math.inf
    bending = SIDE_LOAD * load * LEG_LENGTH * (od / 2) / inertia
    return load / area / allowable_axial(kl_r) + bending / (0.66 * FY)


def pipes_sch40() -> list[tuple[float, float, float]]:
    d = json.loads((ROOT / "datasets/pipe.b36.json").read_text())
    c = {n: i for i, n in enumerate(d["columns"])}
    rows = [(float(r[c["nps"]]), r[c["odMm"]], r[c["wallMm"]]) for r in d["rows"]
            if r[c["schedule"]] == "40" and "/" not in str(r[c["nps"]]) and "-" not in str(r[c["nps"]])]
    return sorted(r for r in rows if r[0] >= 3 and r[0] % 2 == 0 or r[0] == 3)


def leg_row(od: float) -> dict:
    load = full_weight_kg(od) * G / count(od)
    nps, p_od, _ = next(p for p in pipes_sch40() if leg_use(p[1], p[2], load) <= 1)
    a = math.ceil(max(p_od + 100, math.sqrt(load / BEARING)) / 10) * 10
    arm = (a - 0.8 * p_od) / 2                                                      # AISC base plate cantilever
    t = plate(arm * math.sqrt(3 * load / a ** 2 / PLATE_BENDING), 12)
    return {"n_legs": count(od), "NPS_leg": int(nps), "a_base": a, "t_base": t}


def lug_row(od: float) -> dict:
    load = full_weight_kg(od) * G / count(od) * LUG_UNEVEN
    w = next(v for limit, v in [(1200, 150), (2000, 200), (3000, 250), (math.inf, 300)] if od <= limit)
    h = 1.5 * w
    # two gussets, section h x t at the shell, load at 0.6 w; free edge no thinner than w/16
    t_g = plate(max(6 * load * 0.6 * w / (2 * h ** 2 * PLATE_BENDING), w / 16))
    b = w + 50
    t_base = plate(w * math.sqrt(0.75 * load / (b * w) / PLATE_BENDING), 12)        # simple span between gussets
    return {"n_lugs": count(od), "h_g": int(h), "w_g": w, "t_g": t_g, "w_base": b, "l_base": w, "t_base": t_base,
            "w_top": b, "l_top": int(0.75 * w / 10) * 10, "t_top": t_g}


def width_line() -> tuple[float, float]:
    with (HERE / "input/published-saddles.csv").open() as f:
        pts = [(float(r["od_mm"]), float(r["width_mm"])) for r in csv.DictReader(f)]
    mx, my = (sum(v) / len(pts) for v in zip(*pts))
    slope = sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x, _ in pts)
    return my - slope * mx, slope


def saddle_row(od: float) -> dict:
    a, b = width_line()
    t_p, t_base = next((p, q) for limit, p, q in SADDLE_PLATES if od <= limit)
    return {"w_s": round((a + b * od) / 10) * 10, "t_p": t_p, "t_base": t_base,
            "h_clear": next(h for limit, h in SADDLE_HEIGHTS if od <= limit)}


def table(row, classes=OD_CLASSES) -> list[dict]:
    """[{odMaxMm, values}]; the last class is open-ended. Neighbouring equal classes are merged."""
    out: list[dict] = []
    for od in classes:
        values = row(od)
        if out and out[-1]["values"] == values:
            out[-1]["odMaxMm"] = od
        else:
            out.append({"odMaxMm": od, "values": values})
    out[-1]["odMaxMm"] = None
    return out


def sizes() -> dict:
    return {"saddle": table(saddle_row), "leg": table(leg_row, LOAD_CLASSES), "lug": table(lug_row, LOAD_CLASSES)}


def main(argv: list[str]) -> int:
    out = pathlib.Path(argv[0]) if argv else HERE / "sizes.json"
    out.write_text(json.dumps(sizes(), indent=1) + "\n")
    a, b = width_line()
    print(f"saddle width = {a:.1f} + {b:.4f} x OD")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
