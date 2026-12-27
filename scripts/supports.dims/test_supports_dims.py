"""Tests for the support dimension datasets (saddles, brackets, legs, skirt bases).

Run all dataset tests:  python -I scripts/run_tests.py
Set SUPPORTS_SOURCES=<dir with the pinned snapshots> to also re-run extract.py against them.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import extract  # noqa: E402
import generate  # noqa: E402

OBS = HERE / "input" / "observations.csv"
NAMES = ["support.saddle", "support.lug", "support.leg", "support.skirt-base"]


def table(name):
    d = json.loads((ROOT / "datasets" / f"{name}.json").read_text())
    return [dict(zip(d["columns"], r)) for r in d["rows"]]


def pick(rows, dn, load):
    """The selection rule in the dataset note."""
    return next(r for r in rows if r["dnMm"] >= dn and r["loadKn"] >= load)


class Reading(unittest.TestCase):
    def test_num(self):
        self.assertEqual(extract.num("17,0"), "17.0")
        self.assertEqual(extract.num("408>"), "408")
        self.assertEqual(extract.num("М42"), "42")
        self.assertEqual(extract.num("630 (63,0)"), "630")
        self.assertEqual(extract.num("-"), "")


class Shapes(unittest.TestCase):
    def test_saddle(self):
        # R 500, base 900 x 200 x 10, plates 10, span 800, gap 180, three ribs.
        # half span 400: rise 500 - 300 = 200. Area under the arc between the ribs:
        #   2(500*400 - (400*300 + 250000*asin 0.8)/2) = 2(200000 - (120000 + 231823.8)/2) = 48176.2 mm2
        # web 800*180 + 48176.2 = 192176.2 mm2 x 10; ribs (380 + 380 + 180) * 200 * 10 = 1880000 mm3
        # base 1800000 mm3. Total 1800000 + 1921762 + 1880000 = 5601762 mm3 x 7.85e-6 = 43.974 kg
        self.assertAlmostEqual(generate.saddle_kg(500, 900, 200, 10, 10, 800), 43.974, places=2)

    def test_lug(self):
        # l1 250, K 30: slope drops 220/tan30 = 381.05; gusset 250*460 - 220*381.05/2 = 73084.5 mm2, two at 10 mm
        # = 1461690 mm3; plate 250 x 270 x 12 = 810000 mm3; 2271690 x 7.85e-6 = 17.833 kg (printed 18.0)
        v = dict(l1=250, b1=270, h=460, h1=472, K=30, t=10)
        self.assertAlmostEqual(generate.lug_kg(v), 17.833, places=2)

    def test_pipe_leg(self):
        # 159 x 6: pi*153*6 = 2883.98 mm2 x 1570 = 4527855 mm3; plate 230 x 310 x 30 = 2139000 mm3 -> 52.33 kg
        v = dict(od=159, wall=6, a=230, b=310, base=30, hmax=1600)
        self.assertAlmostEqual(generate.leg_kg("pipe", v), 52.335, places=2)


class Data(unittest.TestCase):
    def test_regenerates(self):
        with tempfile.TemporaryDirectory() as tmp:
            generate.main(OBS, tmp, pathlib.Path(tmp) / "REVIEW.md")
            for n in NAMES:
                self.assertEqual((pathlib.Path(tmp) / f"{n}.json").read_text(),
                                 (ROOT / "datasets" / f"{n}.json").read_text(), n)
            self.assertEqual((pathlib.Path(tmp) / "REVIEW.md").read_text(), (HERE / "REVIEW.md").read_text())

    def test_extract(self):
        src = os.environ.get("SUPPORTS_SOURCES")
        if not src:
            self.skipTest("SUPPORTS_SOURCES not set")
        with tempfile.TemporaryDirectory() as tmp:
            extract.main(src, str(pathlib.Path(tmp) / "o.csv"))
            self.assertEqual((pathlib.Path(tmp) / "o.csv").read_text(), OBS.read_text())

    def test_saddle_3200_id_5000_long(self):
        # The maintainer's example. 3200 ID x 5000 T-T, 2:1 heads, 12 mm plate, full of water:
        # water pi/4*3.2^2*5 + 2*pi/24*3.2^3 = 40.21 + 8.58 = 48.79 t; steel 6.9 t; +10 % -> 61.3 t
        # -> just over 300 kN on each of two saddles.
        r = pick(table("support.saddle"), 3200, 301)
        self.assertEqual(r["key"], "3200|630")
        self.assertGreaterEqual(r["webRibThkMm"], 10)
        self.assertGreaterEqual(r["baseThkMm"], 16)

    def test_no_thin_large_saddle(self):
        for r in table("support.saddle"):
            if r["dnMm"] >= 2400:
                self.assertGreaterEqual(r["webRibThkMm"], 10, r["key"])
                self.assertGreaterEqual(r["baseThkMm"], 18, r["key"])

    def test_saddle_base_covers_ribs(self):
        for r in table("support.saddle"):
            if r["form"] != "bent":
                self.assertGreater(r["baseLengthMm"], r["outerRibSpanMm"], r["key"])
                self.assertLess(r["outerRibSpanMm"] / 2, r["radiusMm"])
                self.assertLess(abs(r["recomputedKg"] / r["publishedKg"] - 1), generate.MASS_TOL)

    def test_heavier_load_never_lighter(self):
        for name, group, load, mass in (("support.saddle", "dnMm", "loadKn", "publishedKg"),
                                        ("support.lug", "form", "loadKn", "publishedKg"),
                                        ("support.leg", "form", "loadKn", "publishedMaxKg")):
            last = {}
            for r in table(name):
                prev = last.get(r[group])
                if prev:
                    self.assertGreater(r[load], prev[load])
                    self.assertGreaterEqual(r[mass], prev[mass], (name, r["key"]))
                last[r[group]] = r

    def test_skirt_worked_examples(self):
        # Appendix 1 of the source works two examples for a 3000 mm column: loads 4.0 / 2.0 MN give
        # s1 12, s2 30, s3 30, M42 x 24; loads 6.3 / 3.2 MN give s1 16, s2 30, s3 30, M48 x 16.
        rows = {r["key"]: r for r in table("support.skirt-base")}
        got = [tuple(rows[k][c] for c in ("skirtThkMm", "baseRingThkMm", "chairPlateThkMm", "boltDiaMm", "boltCount"))
               for k in ("heavy|3000|4000|2000", "heavy|3000|6300|3200")]
        self.assertEqual(got, [(12, 30, 30, 42, 24), (16, 30, 30, 48, 16)])

    def test_us_software_reports(self):
        v = json.loads((ROOT / "verification" / "support.saddle.json").read_text())
        self.assertEqual(len(v["reports"]), 2)
        for r in v["reports"]:
            self.assertLess(abs(r["difference"]), 0.05, r["file"])
        self.assertLess(abs(v["reports"][0]["tablePairKgSameWearThickness"] / v["reports"][0]["pairKg"] - 1), 0.05)


if __name__ == "__main__":
    unittest.main()
