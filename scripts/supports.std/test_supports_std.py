"""Tests for the standard-detail support datasets and the automatic selection.

Run all dataset tests:  python -I scripts/run_tests.py
Set SUPPORT_DETAILS_PDF=<path of the PDF> to also read the document again (about 30 s); it is not in the repository.
"""
from __future__ import annotations

import os
import pathlib
import re
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import choose  # noqa: E402
import generate  # noqa: E402
import strokes  # noqa: E402

NAMES = ["support.saddle-std", "support.leg-std", "support.lug-std", "support.skirt-chair-std"]


def printed(row):
    return dict(p.split(" ", 1) for p in row["srcValue"].split(", "))


class Reading(unittest.TestCase):
    def test_feet_and_inches(self):
        # 2'-10" = 34 in = 863.6 mm; 1'-3-1/2" = 15.5 in = 393.7 mm; 3/8" = 9.525 mm; 1 1/4 = 31.75 mm
        for text, mm in (("2'-10\"", 863.6), ("1'-3-1/2\"", 393.7), ('3/8"', 9.525), ('1 1/4"', 31.75)):
            self.assertEqual(generate.mm(text), mm)

    def test_characters(self):
        # every outline is recognised as itself when drawn 5 units high somewhere on a page
        page = type("Page", (), {"lines": [], "curves": []})()
        reader = strokes.Reader(page)
        for ch, _ in reader.glyphs:
            drawn = [[(100 + 5 * x, 200 + 5 * y) for x, y in s] for s in
                     next(s for c, s in __import__("json").loads(strokes.GLYPHS.read_text()) if c == ch)]
            self.assertEqual(reader.match(strokes.bbox([p for s in drawn for p in s]), drawn), ch)

    def test_unknown_shape_raises(self):
        reader = strokes.Reader(type("Page", (), {"lines": [], "curves": []})())
        star = [[(0, 0), (5, 5)], [(5, 0), (0, 5)], [(0, 2.5), (5, 2.5)], [(2.5, 0), (2.5, 5)]]
        with self.assertRaises(ValueError):
            reader.match((0, 0, 5, 5), star)

    def test_reread(self):
        pdf = os.environ.get("SUPPORT_DETAILS_PDF")
        if not pdf:
            self.skipTest("SUPPORT_DETAILS_PDF not set")
        with tempfile.TemporaryDirectory() as tmp:
            generate.main(pdf, tmp)
            for n in NAMES:
                self.assertEqual((pathlib.Path(tmp) / f"{n}.json").read_text(), (ROOT / "datasets" / f"{n}.json").read_text())


class Data(unittest.TestCase):
    def test_millimetres_match_printed(self):
        fields = {"support.saddle-std": {"od": "odMm", "A": "baseLengthMm"},
                  "support.skirt-chair-std": {"bolt": "boltMm", "A": "boltToEdgeMm", "B": "ringWidthMm", "C": "skirtToBoltMm",
                                              "E": "gussetThkMm", "H": "heightMm", "T1": "baseRingThkMm", "T2": "topPlateThkMm"}}
        more = {"small": {"D": "baseThkMm", "E": "webThkMm", "H": "baseWidthMm"}}
        big = {"C": "wearThkMm", "D": "baseThkMm", "F": "baseWidthMm", "G": "ribWidthMm", "H": "wearWidthMm", "J": "webThkMm"}
        for name, cols in fields.items():
            for r in choose.table(name):
                p = printed(r)
                for k, c in {**cols, **(more.get(r["form"], big) if "saddle" in name else {})}.items():
                    if k in p:
                        self.assertEqual(generate.mm(p[k]), r[c], (r["key"], k))

    def test_sizes_never_shrink(self):
        for form in ("concrete", "steel", "small"):
            rows = [r for r in choose.table("support.saddle-std") if r["form"] == form]
            for a, b in zip(rows, rows[1:]):
                for c in ("odMm", "baseLengthMm", "baseWidthMm", "baseThkMm", "webThkMm", "innerRibCount"):
                    self.assertLessEqual(a[c], b[c], (b["key"], c))

    def test_saddle_base_spans_120_degrees(self):
        # the outer plate faces, 1/2 in inside the base ends, sit at the ends of the 120 degree arc: 2 R sin 60
        for r in choose.table("support.saddle-std"):
            if r["form"] != "small" and r["odIn"] >= 30:
                self.assertLess(abs((r["baseLengthMm"] - 25.4) / (r["odMm"] * 0.8660) - 1), 0.02, r["key"])

    def test_leg_sections_exist(self):
        known = {r["designation"] for r in choose.table("section.us")}
        for r in choose.table("support.leg-std"):
            self.assertIn(r["section"], known)
            self.assertTrue(re.fullmatch(r"(L\d)X\dX\d/\d|W\dX\d\d", r["section"]))


class Choice(unittest.TestCase):
    def test_saddle_mass(self):
        # OD 1000, no wear plate, base 851.425 x 200 x 10, plates 10, no inner ribs, ribs 110 - 10 = 100 wide, gap 100.
        # half span (851.425 - 25.4)/2 = 413.0; R 500: rise = 500 - sqrt(250000 - 170569) = 218.17
        # under the arc 2(500*413.01 - (413.01*281.83 + 250000*asin(0.82603))/2)
        #   = 2(206506.3 - (116400.2 + 243032.0)/2) = 53580 mm2; web 826.025*100 + 53580 = 136183 mm2 x 10
        # ribs 2*(100 + 218.17)*100*10 = 636340; base 1702850; total 3701020 mm3 x 7.85e-6 = 29.05 kg
        row = dict(wearThkMm=0, baseLengthMm=851.425, baseWidthMm=200, baseThkMm=10, webThkMm=10, innerRibCount=0,
                   innerRibThkMm=None, ribWidthMm=110, wearWidthMm=0)
        self.assertAlmostEqual(choose.saddle_kg(row, 1000, gap=100)[0], 29.05, delta=0.03)

    def test_3200_id_5000_long(self):
        # The maintainer's example: must not get a thin web. 276 kN on each saddle full of water with 12 mm plate.
        load = choose.full_of_water_kg(3200, 5000, 12) * choose.G / 2000
        self.assertAlmostEqual(load, 276, delta=2)
        s = choose.saddle(3224, load)
        self.assertEqual((s["key"], s["row"]["webThkMm"], s["row"]["baseThkMm"]), ("concrete|132", 15.875, 15.875))
        # The load-rated table's own saddle for this vessel weighs 338 kg by its printed mass: an independent check.
        rated = next(r for r in choose.table("support.saddle") if r["key"] == "3200|630")
        self.assertLess(abs(choose.saddle_kg(s["row"], 3224)[0] / rated["publishedKg"] - 1), 0.05)

    def test_heavy_or_large_vessel_steps_up(self):
        self.assertEqual(choose.saddle(3232, 983)["key"], "3200|1200")
        self.assertIn("more than", choose.saddle(3232, 983)["why"])
        self.assertEqual(choose.saddle(4000, 500)["from"], "support.saddle")
        self.assertIsNone(choose.saddle(5000, 500))

    def test_legs(self):
        self.assertEqual(choose.leg(1200, 10, 1000)["row"]["section"], "L3X3X3/8")
        self.assertEqual(choose.leg(3000, 136, 1500)["key"], "pipe|160")
        self.assertIsNone(choose.leg(3000, 300, 1500))

    def test_lugs(self):
        self.assertEqual([choose.lug(k)["key"] for k in (20, 25, 40, 41, 600)],
                         ["lug|A", "lug|A", "lug|B", "short|63", "short|630"])
        self.assertIsNone(choose.lug(700))

    def test_chair_follows_the_rated_bolts(self):
        # 3000 mm skirt, 4000 / 2000 kN: 24 bolts M42 in support.skirt-base -> 1-3/4 in (44.45 mm)
        c = choose.chair(3000, 4000, 2000)
        self.assertEqual((c["key"], c["boltCount"]), ("B|1-3/4", 24))
        # 800 mm skirt, 320 / 125 kN: a light base with 4 bolts M24 -> 1 in, no top plate
        c = choose.chair(800, 320, 125)
        self.assertEqual((c["key"], c["boltCount"]), ("A|1", 4))
        self.assertIsNone(choose.chair(7000, 320, 125))


if __name__ == "__main__":
    unittest.main()
