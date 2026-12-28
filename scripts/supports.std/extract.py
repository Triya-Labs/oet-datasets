"""Read the support sheets of the standard-detail document into plain dicts of printed text.

The sheets are CAD drawings with no text layer, so strokes.py reads the pen strokes. A table cell is found from the
ruled lines around it, which also resolves cells that span several rows. The PDF is copyrighted and is not in this
repository: pass its path. SHA256 pins the copy the committed datasets came from.
"""
from __future__ import annotations

import hashlib
import math
import pathlib
import re
import sys
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "lib"))
from inchfrac import parse_inch  # noqa: E402
from strokes import Reader  # noqa: E402

SHA256 = "d37dfa4a3c6cf7b2cde6b5385199a3739d961b529b52615d125dfc10d68163a8"

# table: (PDF page, column names, y range of the data rows); a column named _x is not read
TABLES = {
    "small": (11, "od A B C D E F G H", (383, 453)),
    "concrete": (12, "od A B C D E F G H J K L M ribs", (317, 557)),
    "steel": (13, "od A B C D E F G H J K L M N ribs", (321, 561)),
    "chair-A": (14, "bolt A B C D E H T W", (484, 525)),
    "chair-B": (15, "bolt A B C D E F H T1 T2", (441, 589)),
    "chair-C": (16, "bolt A B C D E F H T1 T2", (441, 589)),
    "chair-D": (17, "bolt A B C D E H T1 T2", (441, 589)),
    "beam-leg": (18, "od section legs _plate bolt", (656, 717)),
    "angle-leg": (19, "od section legs plate bolt X", (541, 717)),
    "angle-leg-pad": (20, "od section legs plate bolt X", (544, 719)),
}
# single dimensions printed on a drawing: (PDF page, runs up the page?, centre of the label)
LABELS = {
    "beam-leg": {"lap": (18, True, (-208, 506)), "plateThk": (18, False, (480, 406)),
                 "plateW6": (18, False, (175, 554)), "plateW8": (18, False, (175, 568))},
    "angle-leg": {"lap": (19, True, (-209, 511))},
    "lug-A": {"capReach": (21, False, (199, 166)), "gussetSetback": (21, False, (172, 182)),
              "padWidth": (21, False, (403, 178)), "gussetClear": (21, False, (405, 207)),
              "gussetThk": (21, False, (448, 208)), "plateWidth": (21, False, (405, 407)),
              "plateOverhang": (21, False, (462, 311)), "boltToGusset": (21, False, (267, 279)),
              "steelClear": (21, False, (191, 429)), "boltToEdge": (21, False, (276, 430)),
              "capThk": (21, True, (-235, 228)), "baseThk": (21, True, (-372, 293)),
              "gussetHeight": (21, True, (-303, 293)), "gussetToe": (21, True, (-316, 264)),
              "padHeight": (21, True, (-301, 499))},
    "lug-B": {"capReach": (22, False, (110, 159)), "gussetSetback": (22, False, (164, 179)),
              "padWidth": (22, False, (432, 174)), "gussetClear": (22, False, (434, 210)),
              "gussetThk": (22, False, (492, 210)), "plateWidth": (22, False, (430, 481)),
              "plateOverhang": (22, False, (506, 350)), "boltToGusset": (22, False, (240, 314)),
              "steelClear": (22, False, (125, 467)), "boltToEdge": (22, False, (252, 468)),
              "capThk": (22, True, (-243, 173)), "baseThk": (22, True, (-423, 282)),
              "gussetHeight": (22, True, (-333, 282)), "gussetToe": (22, True, (-369, 247)),
              "padHeight": (22, True, (-329, 532))},
}


def feet_inch(text: str) -> Fraction:
    """2'-10" -> 34, 1'-3-1/2" -> 31/2, 4-1/2" -> 9/2, 3/8" -> 3/8 (inches)."""
    t = text.replace('"', "").replace(" X", "").strip()
    m = re.fullmatch(r"(\d+)\s*'-\s*(.+)", t)
    feet, rest = (int(m.group(1)), m.group(2)) if m else (0, t)
    v = parse_inch(rest)
    if v is None:
        raise ValueError(f"not an inch size: {text!r}")
    return 12 * feet + v


def merged(values, gap=1.5):
    out = []
    for v in sorted(values):
        if not out or v - out[-1] > gap:
            out.append(v)
    return out


def table(page, names, yrange):
    """[{column: text}] of a ruled table; a cell is bounded by the rules above and below the row's middle."""
    r = Reader(page)
    h, v = r.rules()
    y0, y1 = yrange
    xs = merged(x for x, a, b in v if a < y0 + 5 and b > y1 - 5)
    if len(xs) != len(names) + 1:                       # column rules drawn in pieces, one per row
        xs = merged(x for x, a, b in v if a > y0 - 45 and b < y1 + 3 and b > y0 + 5)
    if len(xs) != len(names) + 1:
        raise ValueError(f"{len(xs)} column rules for {len(names)} columns: {xs}")
    first = (xs[0] + xs[1]) / 2
    bounds = lambda x: merged(y for y, a, b in h if a < x < b and y0 - 3 < y < y1 + 3)  # noqa: E731
    edges, rows = bounds(first), []
    for top, bottom in zip(edges, edges[1:]):
        mid, row = (top + bottom) / 2, {}
        for name, x0, x1 in zip(names, xs, xs[1:]):
            if name.startswith("_"):
                continue
            ys = bounds((x0 + x1) / 2)
            row[name] = r.text((x0 + 0.2, max(y for y in ys if y < mid) + 0.2, x1 - 0.2, min(y for y in ys if y > mid) - 0.2))
        rows.append(row)
    return rows


def label(words, centre):
    """The size printed nearest to centre."""
    def far(box):
        return math.dist(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), centre)
    box, text = min(((b, t) for b, t in words if re.search(r"\d", t)), key=lambda w: far(w[0]))
    if far(box) > 12:
        raise ValueError(f"no size near {centre}, closest {text!r}")
    return text


def read(pdf_path):
    import pdfplumber
    digest = hashlib.sha256(pathlib.Path(pdf_path).read_bytes()).hexdigest()
    if digest != SHA256:
        raise SystemExit(f"{pdf_path}: sha256 {digest} is not the pinned copy")
    with pdfplumber.open(pdf_path) as pdf:
        tables = {k: table(pdf.pages[n - 1], cols.split(), ys) for k, (n, cols, ys) in TABLES.items()}
        words, labels = {}, {}
        for item, fields in LABELS.items():
            labels[item] = {}
            for name, (n, turned, centre) in fields.items():
                if (n, turned) not in words:
                    words[(n, turned)] = Reader(pdf.pages[n - 1], turned).words()
                labels[item][name] = label(words[(n, turned)], centre)
    return tables, labels


if __name__ == "__main__":
    t, lab = read(sys.argv[1])
    for k, rows in t.items():
        print(f"== {k}")
        for row in rows:
            print("  ", row)
    for k, v in lab.items():
        print(f"== {k}", v)
