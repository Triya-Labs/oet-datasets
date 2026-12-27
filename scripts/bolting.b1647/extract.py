#!/usr/bin/env python3
"""Extract ASME B16.47 (NPS 26-60) flange bolting observations from the pinned source snapshots.

Usage:  python -I scripts/bolting.b1647/extract.py <sources-dir> scripts/bolting.b1647/input/observations.csv

<sources-dir> holds the files listed in scripts/bolting.b1647/sources.json (see SOURCE.md); every file's
sha256 is checked before parsing. Output: one row per cell a source prints, with the printed text and a
canonical inch label. No consensus is applied here; generate.py does that. Nothing is typed by hand.

Key 'series|nps|cls', fields count, dia (in), length (stud length for raised-face flanges, in):
- texasflange  one page per series and class: '# of Holes', 'HoleDia' and 'Bolt Length'. The page's note 2 (and the
               catalogue's note B) says the bolt is 1/8 in smaller than the hole, so dia = hole - 1/8.
- wermac       one page per series, one table per class: count, 'Stud Bolt Dia' in inches, length in whole mm.
- usafastener  a PDF chart per series and class: count, bolt diameter, stud length in inches.
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from htmltables import read_tables, sha256_file  # noqa: E402
from inchfrac import label, parse_inch, snap  # noqa: E402

FIELDS = ["source", "key", "field", "value", "text", "where"]
EIGHTH = Fraction(1, 8)
MM_PER_IN = Fraction(254, 10)
CLASSES = (75, 150, 300, 400, 600, 900)
SIZES = {str(n) for n in range(26, 61, 2)}


def dia_from_hole(text: str) -> str | None:
    """'1.38' (1-3/8 in hole printed to 2 decimals) -> '1-1/4'."""
    hole = parse_inch(text)
    s = hole and snap(hole, EIGHTH, 0.0051)
    return label(s - EIGHTH) if s and s > EIGHTH else None


def length_from_mm(text: str) -> str | None:
    """Whole millimetres of a length made in 1/8 in steps: '222' (222.25 truncated) -> '8-3/4'."""
    if not re.fullmatch(r"\d+", text.strip()):
        return None
    # a value cut or rounded to whole mm lies at most 1 mm (0.04 in) from its 1/8 in step (3.175 mm)
    s = snap(Fraction(int(text)) / MM_PER_IN, EIGHTH, 0.0394)
    return label(s) if s else None


def inch_label(text: str, step: Fraction = Fraction(1, 16)) -> str | None:
    v = parse_inch(text)
    s = v and snap(v, step, 0.0051)
    return label(s) if s else None


def _cells(sid, series, nps, cls, count, dia, length, where):
    """(value, printed text) pairs to observations; unreadable cells are dropped."""
    key = f"{series}|{nps}|{cls}"
    out = []
    for field, (value, text) in (("count", count), ("dia", dia), ("length", length)):
        if value:
            out.append({"source": sid, "key": key, "field": field, "value": value, "text": text.strip(),
                        "where": where})
    return out


def _count(text: str) -> str | None:
    return str(int(text)) if re.fullmatch(r"\d+", text.strip()) and int(text) % 4 == 0 else None


def realign(row: list[str], hole_col: int) -> list[str]:
    """The Series B class 600 page has one cell more in its rows than in its header, so every cell stands
    one column right of its heading. A 'hole' above 5 in (the largest B16.47 stud is 4 in) shows it."""
    v = parse_inch(row[hole_col])
    return row[1:] if v is not None and v > 5 else row


def parse_texasflange(html: str, sid: str, series: str, cls: int):
    out = []
    for ti, g in enumerate(read_tables(html)):
        if len(g) < 4 or not g[1] or not g[1][0].startswith("Nom"):
            continue
        hdr = [re.sub(r"\s+", "", c).lower() for c in g[1]]
        li, hi, ci = hdr.index("boltlength"), hdr.index("holedia"), hdr.index("#ofholes")
        for r in g[2:]:
            nps, r = r[0].strip(), realign(r, hi)
            if nps in SIZES:
                out += _cells(sid, series, nps, cls, (_count(r[ci]), r[ci]),
                              (dia_from_hole(r[hi]), f"hole {r[hi]}"), (inch_label(r[li]), r[li]),
                              f"class {cls} series {series}, table {ti}")
    return out


def parse_wermac(html: str, sid: str, series: str):
    out = []
    for ti, g in enumerate(read_tables(html)):
        m = g and g[0] and re.fullmatch(r"Class (\d+)", g[0][0].strip())
        if not m or int(m.group(1)) not in CLASSES:
            continue
        cls = int(m.group(1))
        for r in g[2:]:
            if r[0].strip() in SIZES:
                out += _cells(sid, series, r[0].strip(), cls, (_count(r[1]), r[1]), (inch_label(r[2]), r[2]),
                              (length_from_mm(r[3]), f"{r[3]} mm"), f"series {series}, table {ti}")
    return out


# ---- the PDF chart: 'NPS | OD | bolt circle | hole | count | bolt dia | length', two classes side by side

def merge_fractions(words: list[dict], gap: float) -> list[tuple[float, str]]:
    """Join '1' + '3/4' printed close together ('1 3/4'); a column gap is wider than `gap` points, so the
    count '36' and the bolt '3/4' beside it stay apart. Returns (x of the start, text)."""
    out: list[list] = []
    for w in words:
        if (out and re.fullmatch(r"\d+/\d+", w["text"]) and re.fullmatch(r"\d+", out[-1][2])
                and w["x0"] - out[-1][1] <= gap):
            out[-1] = [out[-1][0], w["x1"], f"{out[-1][2]} {w['text']}"]
        else:
            out.append([w["x0"], w["x1"], w["text"]])
    return [(x0, t) for x0, _x1, t in out]


def chart_rows(cells: list[tuple[float, str]]):
    """Split one printed line into its 7-column blocks; a line that is not whole blocks gives nothing."""
    texts = [t for _, t in cells]
    if len(texts) % 7 or not texts:
        return []
    blocks = [texts[i:i + 7] for i in range(0, len(texts), 7)]
    return blocks if all(b[0] in SIZES for b in blocks) else []


def parse_usafastener(path, sid: str):
    import pdfplumber  # noqa: PLC0415 (only extraction needs it)

    out = []
    with pdfplumber.open(str(path)) as pdf:
        for pi, page in enumerate(pdf.pages):
            m = re.search(r"ASME B16\.47 Series ([AB])", page.extract_text() or "")
            if not m:
                continue
            series, classes = m.group(1), []
            lines: dict[int, list[dict]] = {}
            for w in page.extract_words(x_tolerance=1.0, keep_blank_chars=False):
                lines.setdefault(round(w["top"] / 3), []).append(w)
            for y in sorted(lines):
                ws = sorted(lines[y], key=lambda w: w["x0"])
                text = " ".join(w["text"] for w in ws)
                heads = [int(c) for c in re.findall(r"Class (\d+)", text)]
                if heads:
                    classes = heads
                    continue
                for cls, b in zip(classes, chart_rows(merge_fractions(ws, 4.0))):
                    out += _cells(sid, series, b[0], cls, (_count(b[4]), b[4]), (inch_label(b[5]), b[5]),
                                  (inch_label(b[6]), b[6]), f"page {pi + 1}, class {cls}")
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    manifest = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    rows = []
    for s in manifest["sources"]:
        n = 0
        for fd in s["files"]:
            f = pathlib.Path(argv[1]) / fd["file"]
            if sha256_file(f) != fd["sha256"]:
                raise SystemExit(f"{f}: sha256 {sha256_file(f)} differs from sources.json {fd['sha256']}")
            if s["id"] == "usafastener":
                obs = parse_usafastener(f, s["id"])
            else:
                html = f.read_text(encoding="utf-8", errors="replace")
                obs = (parse_texasflange(html, s["id"], fd["series"], fd["cls"]) if s["id"] == "texasflange"
                       else parse_wermac(html, s["id"], fd["series"]))
            rows += obs
            n += len(obs)
        print(f"{s['id']}: {n} observations from {len(s['files'])} file(s)")

    def key(o):
        series, nps, cls = o["key"].split("|")
        return (o["source"], series, int(cls), int(nps), o["field"])
    rows.sort(key=key)
    with open(argv[2], "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} observations to {argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
