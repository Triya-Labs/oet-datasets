#!/usr/bin/env python3
"""Build the attachment datasets (attach.*-std) read from the standard details and check them.

Usage: python -I scripts/supports.std/attachments.py <the PDF> datasets

The tables on these sheets are matrices, so a cell is found from the ruled lines listed in GRIDS (positions in points on
the pinned copy). SIZES lists the single dimensions printed on the drawings, each found from its place on the sheet.
Any character that is not recognised inside a table, and any check that fails, stops the run.
"""
from __future__ import annotations

import hashlib
import math
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import extract  # noqa: E402
import generate  # noqa: E402
from choose import full_pipe_kg_per_m, table as rows_of  # noqa: E402
from generate import AGREE, ONE, READ_ON, inch, mm  # noqa: E402
from strokes import Reader  # noqa: E402

LB, FT = 0.45359237, 0.3048

# Prints 31 ft for schedule 80, less than at the longer arm below it (33) and a sixth less load than schedule 40 gives.
MISPRINT = "1|10|16"


def steps(first, step, n):
    return [round(first + step * i, 2) for i in range(n + 1)]


# table: (PDF page, x of the column rules, y of the row rules)
GRIDS = {
    "hinge": (23, [129.5, 175.2, 204.2, 231.6, 262.4, 295.4, 324.5, 351.9, 382.8, 416.7, 445.6, 473.0, 503.9, 540],
              [640.9, 651.7, 662.6]),
    "davit-v": (24, [73, 118.8, 168.4, 216.0, 269.7, 317.3, 371.0, 418.5, 480.6, 540], [595.3, 606.1, 616.9]),
    "davit-h": (25, [73, 118.8, 168.4, 216.0, 269.7, 317.3, 371.0, 418.5, 480.6, 540], [594.0, 604.8, 615.6]),
    "column-1": (26, [380.3, 404.7, 440.9, 477.0, 540], steps(560.5, 10.85, 6)),
    "column-2": (27, [380.3, 404.7, 440.9, 477.0, 540], steps(564.3, 10.85, 6)),
    "pipe-1-head": (28, steps(275.7, 40, 6), [494.5, 509, 523.6]),
    "pipe-2-head": (28, steps(275.7, 40, 7), [623.6, 638.6, 653.6]),
    "pipe-3-head": (29, steps(277.6, 37.2, 6), [485, 499.5, 513.4]),
    "pipe-1": (28, steps(275.7, 40, 6), steps(523.6, 10, 10)),
    "pipe-2": (28, steps(275.7, 40, 7), steps(653.6, 10, 10)),
    "pipe-3": (29, steps(277.6, 37.2, 6), steps(513.4, 9.3, 10)),
    "plan-head": (29, steps(166.0, 37.2, 10), [622.5, 636.5]),
    "plan": (29, steps(166.0, 37.2, 10), [651.2, 669.8, 688.4, 707.0]),
    "guide-1": (31, [189.0] + steps(205.7, 33.2, 10), steps(593.5, 14.93, 9)),
    "guide-3": (32, [189.3] + steps(205.8, 33.2, 10), steps(683.0, 14.93, 3)),
    "ring": (38, steps(116.9, 23.05, 18), [617.7, 636.1, 650.2, 664.5, 678.6, 692.8, 707.0, 721.2]),
    "stud": (41, [338.5, 371.8, 405.2, 438.3, 471.6, 504.8, 540], steps(528.5, 12.45, 16)),
    "skirt-1": (53, [197.4, 242.4, 271.3, 294.5, 317.8, 341.0, 364.2, 411], [398, 415.5, 426.8, 438.2]),
    "skirt-2": (54, [197.4, 242.4, 271.3, 294.5, 317.8, 341.0, 364.2, 411], [415, 432.1, 443.5, 454.8]),
}

ISO_A, ISO_B = (1.1547, 0, 0.5774, 1), (1.1547, 0, -0.5774, 1)      # lettering along the two axes of an isometric view
# item|dimension: (PDF page, angle of the text, centre of the lettering, which of the sizes in it)
SIZES = {
    "hinge|handleDia": (23, 0, (108, 301), 0), "hinge|handleLength": (23, 90, (-261, 128), 0),
    "hinge|handleReach": (23, 0, (162, 213), 0), "hinge|pinOffset": (23, 0, (349, 342), 0),
    "hinge|tabFromEdge": (23, 90, (-339, 474), 0), "hinge|pinShorterThanCover": (23, 0, (477, 394), 0),
    "manway-davit|armRiseUpright": (24, 90, (-321, 161), 0), "manway-davit|armRiseTop": (25, 90, (-418, 99), 0),
    "manway-davit|bendRadius": (24, 55, (-76, 479), 0), "manway-davit|endPlateThk": (25, 0, (190, 360), 0),
    "manway-davit|eyeBoltDia": (25, 0, (379, 341), 0), "manway-davit|coverRodDia": (24, 0, (200, 319), 0),
    "manway-davit|coverRodRadius": (24, 0, (331, 316), 0), "manway-davit|sleevePlateThk": (24, 0, (335, 406), 0),
    "manway-davit|sleeveGap": (24, 0, (412, 537), 0), "manway-davit|halfSleeveLength": (24, 90, (-458, 472), 0),
    "manway-davit|halfPlateHeight": (24, 90, (-458, 327), 0), "manway-davit|bearingRingThk": (24, 90, (-386, 418), 0),
    "column-davit|capThk": (27, 0, (277, 158), 0), "column-davit|armPastEye": (27, 0, (247, 137), 0),
    "column-davit|braceNps": (26, 45, (-40, 267), 0), "column-davit|eyeBarDia": (27, 0, (376, 227), 0),
    "column-davit|eyeRadius": (27, 0, (483, 228), 0), "column-davit|bracketThk": (27, 0, (185, 436), 0),
    "column-davit|bracketSpacing": (27, 90, (-475, 203), 0), "column-davit|columnFromShell": (27, 0, (190, 574), 0),
    "column-davit|bracketNoseRadiusNps6": (27, 0, (326, 276), 0), "column-davit|bracketNoseRadiusNps8": (27, 0, (326, 292), 0),
    "column-davit|handleDia": (27, 0, (182, 311), 0), "column-davit|handleLength": (27, 0, (186, 318), 0),
    "column-davit|collarThk": (27, 0, (479, 471), 0), "column-davit|collarHeight": (27, 90, (-465, 365), 0),
    "pipe-support|clipThk": (29, 0, (359, 265), 0), "pipe-support|clipHeightType1": (28, 90, (-237, 85), 0),
    "pipe-support|clipHeightType2": (28, 90, (-228, 322), 0), "pipe-support|clipHeightType3": (29, 90, (-257, 80), 0),
    "pipe-support|stiffenerWidth": (29, 0, (473, 337), 0), "pipe-support|stiffenerThk": (29, 0, (473, 337), 1),
    "pipe-support|boltFromShell": (29, 0, (344, 171), 0),
    "pipe-guide|boltFromShell": (31, 0, (226, 311), 0), "pipe-guide|boltPitch": (31, 0, (266, 311), 0),
    "pipe-guide|boltToEnd": (31, 0, (333, 311), 0),
    "insulation-horizontal|barDia": (33, 0, (473, 585), 0), "insulation-horizontal|spacerPitch": (33, 0, (223, 240), 0),
    "insulation-horizontal|barInsideInsulation": (33, 0, (406, 467), 0),
    "insulation-horizontal|fromVesselDia": (33, 0, (454, 408), 0),
    "insulation-horizontal|nozzleRingBarDia": (33, 0, (469, 676), 0),
    "insulation-horizontal|nozzleRingFromNeck": (33, 0, (443, 609), 0),
    "insulation-vertical|ringPitch": (34, 90, (-504, 174), 0),
    "insulation-vertical|lugPlateThk": (35, 0, (451, 315), 0), "insulation-vertical|lugPitch": (35, 0, (444, 331), 0),
    "insulation-vertical|ringInsideInsulation": (35, 0, (460, 203), 0),
    "fireproofing|nutSize": (34, 0, (445, 642), 0), "fireproofing|nutPitch": (34, 0, (461, 650), 0),
    "fireproofing|dripRingThk": (36, 0, (478, 238), 0), "fireproofing|dripRingPastInsulation": (36, 0, (455, 329), 0),
    "fireproofing|flatBarThk": (36, 0, (274, 309), 0), "fireproofing|flatBarLength": (36, 0, (274, 309), 1),
    "fireproofing|flatBarPitch": (36, 0, (240, 325), 0),
    "skirt-opening|bandThk": (53, 0, (90, 537), 0), "skirt-opening|bandEachSide": (53, 90, (-530, 152), 0),
    "skirt-opening|drainWidth": (53, 0, (308, 626), 0), "skirt-opening|drainHeight": (53, 90, (-579, 352), 0),
    "vortex-breaker|bladeThk": (39, 0, (158, 416), 0), "vortex-breaker|bladeBelowNozzleEnd": (39, 0, (346, 619), 0),
    "ladder-rung|barDia": (40, 0, (296, 666), 0), "ladder-rung|width": (40, ISO_A, (233, 683), 0),
    "ladder-rung|reach": (40, ISO_B, (331, 381), 0), "ladder-rung|drop": (40, ISO_A, (374, 782), 0),
    "ladder-rung|pitch": (40, 0, (461, 338), 0),
    "grounding-lug|thk": (10, 0, (363, 513), 0), "grounding-lug|height": (10, 90, (-381, 486), 0),
    "grounding-lug|holePastInsulation": (10, 0, (290, 206), 0), "grounding-lug|holeToEnd": (10, 0, (388, 206), 0),
    "nameplate-bracket|thk": (7, 0, (377, 280), 0), "nameplate-bracket|pastInsulation": (7, 0, (411, 228), 0),
    "nameplate-bracket|leastProjection": (7, 0, (307, 239), 1),
}
# lettering that is not a single size: (PDF page, angle, centre)
TEXTS = {
    "pipe-1": (28, 0, (250, 163)), "pipe-2": (28, 0, (379, 149)), "pipe-3": (29, 0, (222, 320)),
    "clips-1": (28, 90, (-581, 219)), "clips-2": (28, 90, (-703, 219)), "clips-3": (29, 90, (-559, 225)),
    "pipe-5": (30, 0, (399, 429)), "load-5": (30, 0, (438, 438)),
    "guide-1": (31, 0, (242, 448)), "guide-2": (31, 0, (243, 455)), "guide-3": (32, 0, (368, 442)),
    "guide-3-clip": (32, 0, (361, 454)),
    "ring-gap-12": (38, 0, (112, 145)), "ring-gap-3": (38, 0, (117, 156)),
    "ring-thk-12": (38, 0, (271, 233)), "ring-thk-3": (38, 0, (263, 243)),
    "clip-12": (38, 0, (267, 288)), "clip-3": (38, 0, (266, 304)),
    "pitch-far": (38, 0, (396, 149)), "pitch-1": (38, 0, (435, 173)), "pitch-3": (38, 0, (438, 188)),
}
SIZE = re.compile(r"\d+'-\d+(?:-\d+/\d+)?|\d+(?:[- ]\d+/\d+|/\d+)?")


def grid(reader, xs, ys):
    """Rows of cell texts. A character belongs to the cell its centre is in, so none is lost when it touches a rule."""
    cells = [[[] for _ in xs[1:]] for _ in ys[1:]]
    for b, strokes in reader.characters((xs[0] - 1, ys[0] - 1, xs[-1] + 1, ys[-1] + 1)):
        x, y = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        i = next((i for i, y1 in enumerate(ys[1:]) if y < y1), None)
        k = next((k for k, x1 in enumerate(xs[1:]) if x < x1), None)
        if i is not None and k is not None:
            cells[i][k].append((b, reader.match(b, strokes)))
    return [[" ".join(t for _, t in Reader.lines(c)) for c in row] for row in cells]


def near(reader, centre):
    """The lettering nearest to centre."""
    x, y = centre
    chars = []
    for b, strokes in reader.characters((x - 80, y - 10, x + 80, y + 10)):
        try:
            chars.append((b, reader.match(b, strokes)))
        except ValueError:                              # part of the drawing
            pass
    words = [(math.dist(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), centre), t)
             for b, t in Reader.lines(chars, split=9) if re.search(r"\d", t)]
    if not words or min(words)[0] > 12:
        raise ValueError(f"no size near {centre}: {words}")
    return min(words)[1]


def sizes(text):
    """Inch sizes in a label. Refuses a fraction whose bar was not read (1 4")."""
    text = re.sub(r"(?<=\d)O", "0", text)
    if re.search(r'(?<![\d/])\d+ \d+"', text):
        raise ValueError(f"broken fraction in {text!r}")
    return SIZE.findall(text)


def read(pdf_path):
    import pdfplumber
    if hashlib.sha256(pathlib.Path(pdf_path).read_bytes()).hexdigest() != extract.SHA256:
        raise SystemExit(f"{pdf_path} is not the pinned copy")
    readers = {}
    with pdfplumber.open(pdf_path) as pdf:
        def reader(n, angle=0):
            if (n, angle) not in readers:
                readers[(n, angle)] = Reader(pdf.pages[n - 1], angle)
            return readers[(n, angle)]
        tables = {k: grid(reader(n), xs, ys) for k, (n, xs, ys) in GRIDS.items()}
        single = {k: sizes(near(reader(n, a), c))[i] for k, (n, a, c, i) in SIZES.items()}
        texts = {k: near(reader(n, a), c) for k, (n, a, c) in TEXTS.items()}
    return tables, single, texts


def dataset(name, title, note, columns, rows, units):
    d = generate.dataset(name, title, note, columns, rows)
    return {**d, "units": units}


def check(ok, what):
    if not ok:
        raise SystemExit(f"check failed: {what}")


def pipe_supports(t, texts):
    pipe = {(r["nps"], r["schedule"]): (r["odMm"], r["wallMm"]) for r in rows_of("pipe.b36")}

    plan = {inch(n): [mm(t["plan"][i][k]) for i in range(3)] for k, n in enumerate(t["plan-head"][0])}
    rows = []
    for form in "123":
        section = texts[f"pipe-{form}"].replace(" ", "")
        kg_per_m = next(r["kgPerM"] for r in rows_of("section.us") if r["designation"] == section)
        clips = round(int(re.search(r"--(\d+)#", texts[f"clips-{form}"]).group(1)) * LB, 2)
        heads = t[f"pipe-{form}-head"]
        for k, size in enumerate(heads[0]):
            nps, before = inch(size), None
            printed = heads[1][k].split()
            # 10 in "80" only carries the same load as "40" with the 1/2 in extra strong wall, so that is what is meant
            schedules = ["XS" if (nps, s) == ("10", "80") else s for s in printed]
            for i in range(5):
                arm = 12 + 2 * i
                spans = re.findall(r"\d+|-", t[f"pipe-{form}"][2 * i][k])
                pounds = int(t[f"pipe-{form}"][2 * i + 1][k].rstrip("#"))
                check(len(spans) == len(schedules) == 2, f"two schedules {form} {nps} {arm}")
                loads = [round(int(s) * FT * full_pipe_kg_per_m(*pipe[(nps, sch)]) * 9.80665e-3, 2) if s != "-" else None
                         for s, sch in zip(spans, schedules)]
                # Both schedules must give the same load on the bracket: it checks the spans, the sizes and the schedules.
                if f"{form}|{nps}|{arm}" == MISPRINT:
                    loads[1], spans[1] = None, spans[1] + " (misprint, left out)"
                known = [x for x in loads if x]
                if len(known) == 2:
                    slack = 1 / min(int(s) for s in spans) + 0.02
                    check(abs(known[0] / known[1] - 1) < slack, f"load {form} {nps} {arm} {loads}")
                if before:
                    step = 2 * 2 * 0.0254 * kg_per_m / LB               # two channels, 2 in longer
                    check(abs(pounds - before[0] - step) < 2, f"weight step {form} {nps} {arm}")
                    check(not (before[1] and known) or max(known) <= max(before[1]) * 1.02,
                          f"load falls with the arm {form} {nps} {arm}")
                before = (pounds, known)
                a, b, c = plan[nps]
                rows.append([f"{form}|{nps}|{arm}", form, nps, arm, mm(f"{arm}"), section, round(pounds * LB, 2), clips,
                             *(x for s, sch in zip(spans, schedules) for x in (sch, round(int(s) * FT, 1) if s.isdigit() else None)),
                             min(known) if known else None, a, b, c,
                             f"weight {pounds}#, span sch {printed[0]} {spans[0]} ft, sch {printed[1]} {spans[1]} ft", ONE, READ_ON])
    small = sizes(texts["pipe-5"].replace("'", " "))
    load = int(re.search(r"LOAD OF (\d+)#", texts["load-5"]).group(1))
    for nps in ("1", "1-1/2"):
        rows.append([f"5|{nps}|12", "5", nps, 12, mm("12"), "L" + "X".join(small), None, None, None, None, None, None,
                     round(load * LB * 9.80665e-3, 2), None, None, None, f"L {' x '.join(small)}, max load {load}#", ONE, READ_ON])
    cols = ["key", "form", "nps", "armIn", "armMm", "section", "massKg", "clipsMassKg", "scheduleA", "spanAM", "scheduleB",
            "spanBM", "loadKn", "clipAngleMm", "reachPastArmMm", "overallWidthMm"]
    note = ("Bracket on the shell that carries a vertical pipe. armIn (L) is from the shell to the near side of the pipe or "
            "its insulation. Forms 1-3 are two channels (section) bolted to two clips on the shell, joined by a flat; "
            "massKg is the printed fabricated weight of the whole bracket, clips included, so no geometry is needed. "
            "Pick by nps and the next armIn, then the lightest form whose loadKn carries the pipe full of water; spanAM "
            "and spanBM are the lengths of water-filled pipe one bracket carries for scheduleA and scheduleB. loadKn is "
            "worked out here from those lengths; both are empty where the source prints a dash, which it does above some 200 ft of "
            "pipe, so take the bracket as strong enough there. Form 5 is one angle "
            "(section), armMm long, for 1 and 1-1/2 in pipe: mass = length x section.us. Pipe 20 in and larger needs its "
            "own design. overallWidthMm is across the channels for bare pipe; add twice the insulation.")
    return dataset("attach.pipe-support-std", "Pipe support brackets on vessels, 1-18 in pipe", note, cols, rows,
                   {"length": "mm", "mass": "kg", "load": "kN", "span": "m", "armIn": "in"})


def pipe_guides(t, texts):
    rows = []
    member = {"1": "bar", "2": "bar", "3": "channel"}
    for form, table in (("1", t["guide-1"][:6]), ("2", t["guide-1"][6:]), ("3", t["guide-3"])):
        clip = sizes(texts["guide-3-clip" if form == "3" else f"guide-{form}"])[:2]
        section = texts["guide-3"].replace(" ", "") if form == "3" else None
        for r in table:
            spans = [int(x[:-1]) for x in r[1:] if x]
            check(spans == sorted(spans, reverse=True), f"guide spacing {r}")
            for i, feet in enumerate(spans):
                arm = 12 + 2 * i
                rows.append([f"{inch(r[0])}|{arm}", form, inch(r[0]), arm, mm(f"{arm}"), mm(clip[0]), mm(clip[1]), member[form],
                             section, round(feet * FT, 1), f"line {r[0]}, L {arm}\", {feet} ft, {texts[f'guide-{form}']}",
                             ONE, READ_ON])
    cols = ["key", "form", "nps", "armIn", "armMm", "clipWidthMm", "clipThkMm", "outerMember", "outerSection", "maxSpacingM"]
    note = ("Guide that steadies a vertical pipe on the shell. A flat clip clipWidthMm x clipThkMm on the shell is bolted to "
            "an outer member that carries a pipe clamp: a second flat of the same size for forms 1 and 2, the channel "
            "outerSection for form 3. Clip length and overlap come from the pipe-guide rows of attach.detail-std: clip = "
            "boltFromShell + boltPitch + boltToEnd; outer member = armMm - boltFromShell + boltToEnd. armIn (L) is from the "
            "shell to the pipe clamp. Number of guides = pipe length / maxSpacingM. The clamp is not sized in the source.")
    return dataset("attach.pipe-guide-std", "Pipe guides on vessels, 1-18 in pipe", note, cols, rows,
                   {"length": "mm", "span": "m", "armIn": "in"})


def pipe_size(text):
    m = re.fullmatch(r'([\d/-]+)" SCH\. (\d+)', text)
    return inch(m.group(1)), m.group(2)


def davits(t):
    check(t["davit-v"] == t["davit-h"], "manway davit sheets agree")
    check(t["column-1"] == t["column-2"], "column davit sheets agree")
    known = {(r["nps"], r["schedule"]) for r in rows_of("pipe.b36")}
    rows = []
    for r in t["davit-v"]:
        for i, cls in enumerate(("150", "300", "400", "600")):
            arm, sleeve = pipe_size(r[1 + 2 * i]), pipe_size(r[2 + 2 * i])
            check({arm, sleeve} <= known, f"pipe sizes {arm} {sleeve}")
            rows.append([f"{inch(r[0])}|{cls}", inch(r[0]), cls, *arm, *sleeve, f"arm {r[1 + 2 * i]}, sleeve {r[2 + 2 * i]}", AGREE, READ_ON])
    note = ("Davit that swings the blind cover of a 20 or 24 in manway, by manway size and flange class. The arm is one bent "
            "pipe, the sleeve a pipe that holds it on the neck flange. Sizes of the bend, sleeve, plate and eye bolt are the "
            "manway-davit rows of attach.detail-std. Arm length from the cover: rise above the cover, a quarter bend, and the "
            "reach to the centre of the cover = cover OD / 2 + sleeveGap + sleeve OD / 2. The same sizes serve covers on the "
            "side and on top.")
    first = dataset("attach.manway-davit-std", "Manway cover davits, 20 and 24 in", note,
                    ["key", "manwayNps", "flangeClass", "armNps", "armSchedule", "sleeveNps", "sleeveSchedule"], rows, {"length": "mm"})
    rows = []
    for mark, load, reach, size in t["column-1"]:
        pipe = pipe_size(size)
        check(pipe in known, f"pipe size {pipe}")
        pounds = int(load.rstrip("#"))
        rows.append([mark, round(pounds * LB, 1), mm(reach), *pipe, f"load {load}, H max {reach}, pipe {size}", AGREE, READ_ON])
    note = ("Davit at the top of a column, by lifted load and reach. Pick the first row with loadKg and reachMaxMm at least "
            "what is needed. Column and arm are the same pipe; the arm is mitred with a "
            "knee brace at 45 degrees or bent. Brackets, eye, handles and collar are the column-davit rows of "
            "attach.detail-std. Pipe length = reach + height above the top bracket + bracketSpacing.")
    second = dataset("attach.column-davit-std", "Column davits, 1000-2000 lb", note,
                     ["key", "loadKg", "reachMaxMm", "nps", "schedule"], rows, {"length": "mm", "mass": "kg"})
    return first, second


def hinges(t):
    rows = []
    for r in t["hinge"]:
        for i, cls in enumerate(("150", "300", "600")):
            a, b, c, d = (x.strip("'\"") + '"' for x in r[1 + 4 * i:5 + 4 * i])
            check(abs(mm(c) - mm(a) - 25.4 / 16) < 0.002, f"hinge hole is the pin plus 1/16 in: {r[0]} {cls}")
            rows.append([f"{inch(r[0])}|{cls}", inch(r[0]), cls, mm(a), mm(b), mm(c), mm(d), f"A {a}, B {b}, C {c}, D {d}", ONE, READ_ON])
    note = ("Hinge for the blind cover of a 20 or 24 in manway, by manway size and flange class. One round pin and four flat "
            "tabs tabThkMm thick, two on the cover and two on the flange, each ending in a radius tabRadiusMm around the "
            "pin; the pin centre is pinOffset outside the flange OD. Pin length = cover OD - pinShorterThanCover. Pin offset, "
            "pin length and handle are the hinge rows of attach.detail-std. The other tab lengths follow the flange.")
    return dataset("attach.manway-hinge-std", "Manway cover hinges, 20 and 24 in", note,
                   ["key", "manwayNps", "flangeClass", "pinDiaMm", "tabThkMm", "holeDiaMm", "tabRadiusMm"], rows, {"length": "mm"})


def skirt_openings(t):
    rows = []
    one, two = t["skirt-1"], t["skirt-2"]
    check(one == two, "skirt opening sheets agree")
    for od, a, b in list(zip(*one))[1:]:
        n = int(re.match(r"\d+", od).group())
        rows.append([str(n), n, mm(f"{n}"), mm(a), round(1.5 * mm(a), 2), 1 if n < 60 else 2, inch(b), 4,
                     f"vessel {od}, A {a}, B {b}", AGREE, READ_ON])
    note = ("Openings in the skirt by vessel diameter: pick the last row with odMm <= the vessel OD (the first row for smaller "
            "vessels). Access opening: accessWidthMm wide, accessHeightMm high, half-round top and corners of a quarter of the "
            "width; edge to base ring at least 4 anchor bolt diameters. Banded all round with flat bar bandThk thick that stands "
            "bandEachSide out on both faces (skirt-opening rows of attach.detail-std). Vents are standard-wall pipe stubs of "
            "ventNps, 2 instead of 4 on skirts up to 30 in. Two drains at the bottom. The source gives one access opening "
            "under 60 in and two above; 60 in itself takes two here. Subtract the openings from the skirt and add the bands.")
    return dataset("attach.skirt-opening-std", "Skirt access openings and vents", note,
                   ["key", "odIn", "odMm", "accessWidthMm", "accessHeightMm", "accessCount", "ventNps", "ventCount"], rows,
                   {"length": "mm", "odIn": "in"})


def insulation_rings(t, texts):
    thickness, x, one, two, three, f, _ = t["ring"]
    value = lambda k: mm(sizes(texts[k])[0])  # noqa: E731
    angle = lambda k: "L" + "X".join(sizes(texts[k].split("L-")[1])[:3])  # noqa: E731
    pitch = {k: mm(re.search(r'ON (\d+)"', texts[k]).group(1)) for k in ("pitch-far", "pitch-1", "pitch-3")}
    rows = []
    for form, widths, clips, gap, thk, clip in (
            ("1", one, x, "ring-gap-12", "ring-thk-12", "clip-12"), ("2", two, x, "ring-gap-12", "ring-thk-12", "clip-12"),
            ("3", three, f, "ring-gap-3", "ring-thk-3", "clip-3")):
        last = 0
        for thick, w, c in zip(thickness, widths, clips):
            if not w:
                continue
            t_mm, w_mm = mm(thick), mm(w)
            check(w_mm >= last, f"ring width grows {form} {thick}")
            check(value(gap) + w_mm <= max(t_mm + 0.01, mm("1-7/8")), f"ring stays inside the insulation {form} {thick}")
            last = w_mm
            every = pitch["pitch-3"] if form == "3" else pitch["pitch-1"] if t_mm > mm("5") else pitch["pitch-far"]
            rows.append([f"{form}|{inch(thick)}", form, inch(thick), t_mm, w_mm, value(thk), value(gap), angle(clip), mm(c), every,
                         f"insulation {thick}, wr {w}, clip {c}", ONE, READ_ON])
    cols = ["key", "form", "insulationIn", "insulationMm", "ringWidthMm", "ringThkMm", "gapMm", "clipSection", "clipLengthMm", "clipPitchMm"]
    note = ("Bolted flat ring that carries the insulation of a vertical vessel, by insulation thickness (next one up). Form 1: "
            "under the top head seam; 2: intermediate, up to 4 in insulation; 3: intermediate, above 4 in. The ring runs from "
            "gapMm outside the shell, ringWidthMm wide, in segments up to 72 in with at least 3 clips each; clips are pieces "
            "clipLengthMm long of the angle clipSection (section.us), at most clipPitchMm apart. Intermediate rings are at most "
            "ringPitch apart up the shell (insulation-vertical rows of attach.detail-std). A plain alternative there: ring on "
            "lugPlateThk triangular lugs every lugPitch. Horizontal vessels take the insulation-horizontal bars instead.")
    return dataset("attach.insulation-ring-std", "Insulation support rings for vertical vessels", note, cols, rows,
                   {"length": "mm", "insulationIn": "in"})


def locking_studs(t):
    rows, last = [], 0
    for d, a, b, c, depth, e in t["stud"]:
        check(mm(d) > last, f"stud sizes in order {d}")
        check(abs(mm(c) - mm(a) - 25.4 / 8) < 0.002 and abs(mm(depth) - mm(b) - 25.4 / 8) < 0.002,
              f"counterbore is the collar plus 1/8 in both ways {d}")
        last = mm(d)
        rows.append([inch(d), mm(d), mm(a), mm(b), mm(c), mm(depth), mm(e), f"A {a}, B {b}, C {c}, D {depth}, E {e}", ONE, READ_ON])
    note = ("Threaded collar that locks a stud in a removable tubesheet, by stud size. Used on every fourth bolt of an exchanger "
            "with a stationary tubesheet gasketed on both sides. The collar is a ring collarOdMm x collarLengthMm on the stud; "
            "the tubesheet has a counterbore counterboreDiaMm x counterboreDepthMm with at least leastWebMm left under it. "
            "The stud is longer than the others only by its wrench flats, one stud diameter.")
    return dataset("attach.locking-stud-std", "Locking stud collars for removable tubesheets", note,
                   ["key", "studDiaMm", "collarOdMm", "collarLengthMm", "counterboreDiaMm", "counterboreDepthMm", "leastWebMm"],
                   rows, {"length": "mm"})


def details(single):
    rows = []
    for key, text in single.items():
        item, name = key.split("|")
        nps = name.endswith("Nps")
        rows.append([key, item, name, None if nps else mm(text), inch(text) if nps else None, text + ('' if nps else '"'), ONE, READ_ON])
    note = ("Single dimensions of small attachments; the name says what is measured. manway-davit, column-davit, hinge, "
            "pipe-support, pipe-guide and skirt-opening complete the tables of those names. manway-davit: sleeve length = 2 x "
            "halfSleeveLength, plate height = 2 x halfPlateHeight, both on the side manway. column-davit: brace of braceNps "
            "schedule 80 on the mitred arm, two bracket plates bracketThk with gussets of the same thickness, two handles, collar "
            "OD = column ID - 3/16 in. insulation-horizontal: a ring of barDia round bar at each tangent line and a bar along each side from "
            "fromVesselDia up, standing on spacers of the same bar. fireproofing: nuts on the skirt in a triangular pitch; "
            "drip ring width = insulation thickness + dripRingPastInsulation; flat bars as wide as the insulation. "
            "vortex-breaker: 3 or 4 blades as high and as long from the centre as the nozzle size, bladeThk + 2 x corrosion allowance. ladder-rung: bent "
            "bar of barDia + 2 x corrosion allowance, length = width + 2 x reach + 2 x drop. grounding-lug: length = insulation + holePastInsulation "
            "+ holeToEnd. nameplate-bracket: face plate to suit the nameplate on one web; projection = the largest of leastProjection, "
            "insulation + pastInsulation and half the plate length.")
    return dataset("attach.detail-std", "Small attachments: single dimensions", note,
                   ["key", "item", "dimension", "valueMm", "nps"], rows, {"length": "mm"})


def main(pdf, outdir):
    t, single, texts = read(pdf)
    out = pathlib.Path(outdir)
    for d in (pipe_supports(t, texts), pipe_guides(t, texts), *davits(t), hinges(t), skirt_openings(t),
              insulation_rings(t, texts), locking_studs(t), details(single)):
        generate.write(out, d)


if __name__ == "__main__":
    main(*sys.argv[1:])
