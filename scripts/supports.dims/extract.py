#!/usr/bin/env python3
"""Read the pinned support-standard pages and write every table cell used to one CSV.

Usage: python -I scripts/supports.dims/extract.py <sources-dir> scripts/supports.dims/input/observations.csv

Output columns: item, key, field, primary, second. `primary` and `second` are the same cell in the two public
copies of the document (sources.json); `second` is empty where that copy has no readable number. Nothing is
typed by hand: tables are found by their size and header, columns by position in the printed table.
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
from htmltables import read_tables, sha256_file  # noqa: E402

NUM = re.compile(r"^-?\d+(?:\.\d+)?$")


def num(cell: str) -> str:
    """Printed number as text ('17,0' -> '17.0', '408>' -> '408'); '' when the cell is not one number."""
    t = re.sub(r"\(.*?\)", "", cell).replace(",", ".").strip(" <>*;")
    if t[:1] in ("M", "М"):
        t = t[1:]
    return t if NUM.match(t) else ""


def load(src: pathlib.Path):
    docs = {}
    for doc in json.loads((HERE / "sources.json").read_text())["documents"]:
        pages = []
        for f in doc["files"]:
            p = src / f["file"]
            if sha256_file(p) != f["sha256"]:
                sys.exit(f"{p.name}: sha256 differs from sources.json")
            pages.append(p.read_text(encoding="utf-8", errors="ignore"))
        docs[doc["id"]] = pages
    return docs


def saddles(html: str) -> dict:
    out = {}
    t = [x for x in read_tables(html) if x and x[0][0].startswith("Диаметр аппарата")]
    small = next(x for x in t if len(x[0]) == 21)
    mid = next(x for x in t if len(x[0]) == 20)
    mid3 = next(x for x in t if len(x[0]) == 16)
    big = next(x for x in t if len(x[0]) == 19)
    big3 = next(x for x in t if len(x[0]) == 15 and num(x[1][0]))

    def put(form, dn, cls, r, vals):
        for k, v in vals.items():
            out[("saddle", f"{form}|{dn}|{cls}|{r}", k)] = v

    for row in small[3:]:
        c = [num(x) for x in row]
        dn = c[0] or c[1]
        for cls, q, s1, s2, m in ((1, c[2], c[4], c[6], c[18]), (2, c[3], c[5], c[7], c[19])):
            if q and s1:
                put("bent", dn, cls, c[8], dict(load=q, web=s1, base=s2, L=c[9], l=c[11], B=c[12], hc=c[14], h=c[15],
                                                  A=c[16], kg=m, plateKg=c[20]))
    for row in mid[3:]:
        c = [num(x) for x in row]
        for cls, q, s1, s2, m in ((1, c[1], c[3], c[5], c[17]), (2, c[2], c[4], c[6], c[18])):
            put("three-rib", c[0], cls, c[7], dict(load=q, web=s1, base=s2, L=c[8], l=c[10], B=c[11], h=c[14], A=c[15],
                                                   kg=m, plateKg=c[19]))
    for row in mid3[1:]:
        c = [num(x) for x in row]
        put("three-rib", c[0], f"3-{c[1]}", c[4], dict(load=c[1], web=c[2], base=c[3], L=c[5], l=c[7], B=c[8], h=c[11],
                                                       A=c[12], kg=c[14], plateKg=c[15]))
    clean = {}
    for row in big3[1:]:
        c = [num(x) for x in row]
        clean[c[0]] = (c[10], c[11], c[12], c[14])
        put("five-rib", c[0], f"3-{c[1]}", c[4], dict(load=c[1], web=c[2], base=c[3], L=c[5], l=c[7], l1=c[8], h=c[9],
                                                      h1=c[10], A=c[11], kg=c[13], plateKg=c[14]))
    for row in big[3:]:
        c = [num(x) for x in row]
        tail = c[13:19]  # h1, A, A1, mass 1, mass 2, sliding plate mass
        if c[0] in clean:
            # The page puts the merged h1 cell in the wrong place on some rows. The execution 3 table prints the
            # same h1, A, A1 and plate mass for this diameter: take those out, the two masses are left in order.
            rest = list(tail)
            for v in clean[c[0]]:
                if v in rest:
                    rest.remove(v)
            m1, m2 = rest if len(rest) == 2 else ("", "")
            h1, a, _, plate = clean[c[0]]
        else:
            h1, a, _, m1, m2, plate = tail
        for cls, q, s1, s2, m in ((1, c[1], c[3], c[5], m1), (2, c[2], c[4], c[6], m2)):
            put("five-rib", c[0], cls, c[7], dict(load=q, web=s1, base=s2, L=c[8], l=c[10], l1=c[11], h=c[12], h1=h1,
                                                  A=a, kg=m, plateKg=plate))
    for tab in read_tables(html):
        if tab and tab[0][-1].startswith("Масса, кг") and tab[0][0] == "DВ":
            for row in tab[1:]:
                dn, s, r, w, kg = (num(x) for x in row)
                out[("wear", f"{dn}|{r}|{s}", "width")] = w
                out[("wear", f"{dn}|{r}|{s}", "kg")] = kg
    small_wear = next(x for x in read_tables(html) if x and len(x[0]) == 6 and x[0][-1].startswith("Масса, кг"))
    for row in small_wear[1:]:
        c = [num(x) for x in row]
        if not c[2]:
            continue  # second header row
        # Outside-diameter rows print S and R in the order R, S on this page; the larger number is the radius.
        s, r = sorted((c[2], c[3]), key=float)
        out[("wear", f"{c[0] or c[1]}|{r}|{s}", "width")] = c[4]
        out[("wear", f"{c[0] or c[1]}|{r}|{s}", "kg")] = c[5]
    return out


LUG = ["load", "l1", "b", "b1", "h", "h1", "K", "lF", "t", "d", "weld", "kg"]


def lugs_primary(html: str) -> dict:
    return _lug_tables(html, order=(1, 2))


def _lug_tables(html: str, order) -> dict:
    """The primary copy prints one HTML table per printed table: 11, 12, 12, 11, 4, 4 columns, seven to eleven rows."""
    out = {}
    tabs = read_tables(html)
    for form, idx, pad in (("short", order[0], 4), ("long", order[1], 5)):
        above = [""] * 12
        for row in tabs[idx]:
            r = [num(x) for x in row]
            if not r[0]:
                continue
            for i in range(6, 11):
                r[i] = r[i] or above[i]  # a blank is a merged cell continued
            above = r
            for name, v in zip(LUG[1:], r[1:]):
                out[("lug", f"{form}|{r[0]}", name)] = v
        for row in tabs[pad]:
            r = [num(x) for x in row]
            if r[0]:
                out[("lug", f"{form}|{r[0]}", "padW")] = r[1]
                out[("lug", f"{form}|{r[0]}", "padH")] = r[2]
    return out


def lugs_second(html: str) -> dict:
    """The second copy is a separate OCR. Its three 12-column tables are table 2 (two parts) and table 3."""
    out = {}
    twelve = [t for t in read_tables(html) if t and len(t[0]) == 12]
    form, last = "short", 0.0
    for tab in twelve:
        for row in tab:
            r = [num(x) for x in row]
            if not r[0]:
                continue
            if float(r[0]) < last:
                form = "long"
            last = float(r[0])
            for name, v in zip(LUG[1:], r[1:]):
                if v:
                    out[("lug", f"{form}|{r[0]}", name)] = v
    return out


def legs(html: str) -> dict:
    out = {}
    tabs = [t for t in read_tables(html) if t and t[0][0].startswith("Нагрузка на опору")]
    pipe = next(t for t in tabs if len(t[0]) == 11 and "b1" in t[0] and "b2" in t[0][5])
    angle = next(t for t in tabs if len(t[0]) == 11 and t is not pipe)
    mass = next(t for t in tabs if len(t[0]) == 6)
    for row in pipe[1:]:
        d, s = re.split(r"[^\d,]+", row[1])
        c = [num(x) for x in row]
        vals = dict(od=num(d), wall=num(s), a=c[2], b=c[3], hmax=c[7], base=c[8], hole=c[9])
        for k, v in vals.items():
            out[("leg", f"pipe|{c[0]}", k)] = v
    for row in angle[1:]:
        w, _, s = re.split(r"[^\d,]+", row[1])
        c = [num(x) for x in row]
        vals = dict(od=num(w), wall=num(s), a=c[2], b=c[3], hmax=c[6], base=c[7], lap=c[8], hole=c[9])
        for k, v in vals.items():
            out[("leg", f"angle|{c[0]}", k)] = v
    for row in mass[3:]:
        c = [num(x) for x in row]
        if not c[0]:
            continue  # last header row
        for form, v in (("pipe", c[3]), ("angle", c[4])):
            if v:
                out[("leg", f"{form}|{c[0]}", "kgMax")] = v
    return out


def skirts(html: str) -> dict:
    out = {}
    tabs = [t for t in read_tables(html) if t and t[0][0] == "D"]

    def load(text):
        m = re.search(r"\d+[.,]*\d*", text)
        return str(float(m.group().replace(",", ".").replace("..", ".")))

    for tab in tabs:
        cols = len(tab[0])
        if cols == 24 and tab[0][4] != "D4":  # table 1: two maximum loads, each s1 s2 + 2 x (s3 d bolt count)
            for row in tab[6:]:
                c = [num(x) for x in row]
                for at in (4, 14):
                    if not c[at]:
                        continue
                    for sub in (at + 2, at + 6):
                        if not c[sub + 2]:
                            continue
                        key = f"heavy|{c[0]}|{load(tab[1][at])}|{load(tab[3][sub])}"
                        vals = dict(D1=c[1], D2=c[2], D3=c[3], s1=c[at], s2=c[at + 1], s3=c[sub], hole=c[sub + 1],
                                    bolt=c[sub + 2], count=c[sub + 3])
                        for k, v in vals.items():
                            out[("skirt", key, k)] = v
        elif cols == 19:  # table 3: light skirts, three load pairs, no top plate
            for row in tab[5:]:
                c = [num(x) for x in row]
                for at in (4, 9, 14):
                    if c[at]:
                        key = f"light|{c[0]}|{load(tab[1][at])}|{load(tab[3][at])}"
                        vals = dict(D1=c[1], D2=c[2], D3=c[3], s1=c[at], s2=c[at + 1], hole=c[at + 2], bolt=c[at + 3],
                                    count=c[at + 4])
                        for k, v in vals.items():
                            out[("skirt", key, k)] = v
    return out


def main(src: str, dest: str) -> None:
    docs = load(pathlib.Path(src))
    readers = {"saddle": (saddles, saddles), "lug": (lugs_primary, lugs_second), "leg": (legs, legs),
               "skirt": (skirts, skirts)}
    rows = []
    for doc, (first, second) in readers.items():
        a, b = first(docs[doc][0]), second(docs[doc][1])
        rows += [[*k, v, b.get(k, "")] for k, v in a.items()]
        print(f"{doc}: {len(a)} cells, {sum(1 for k, v in a.items() if v and b.get(k) == v)} the same in both copies, "
              f"{sum(1 for k, v in a.items() if v and b.get(k) and b[k] != v)} different")
    with open(dest, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["item", "key", "field", "primary", "second"])
        w.writerows(rows)
    print(f"{dest}: {len(rows)} rows")


if __name__ == "__main__":
    main(*sys.argv[1:])
