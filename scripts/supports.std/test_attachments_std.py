"""Tests for the standard-detail attachment datasets (attach.*-std).

Run all dataset tests:  python -I scripts/run_tests.py
Set SUPPORT_DETAILS_PDF=<path of the PDF> to also read the document again (about 40 s); it is not in the repository.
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
import attachments  # noqa: E402
import choose  # noqa: E402
import generate  # noqa: E402

NAMES = ["pipe-support", "pipe-guide", "manway-davit", "column-davit", "manway-hinge", "skirt-opening", "insulation-ring",
         "locking-stud", "detail"]


def table(name):
    return choose.table(f"attach.{name}-std")


class Reading(unittest.TestCase):
    def test_sizes_in_a_label(self):
        self.assertEqual(attachments.sizes('-2-1/2" X 3/8" THK.'), ["2-1/2", "3/8"])
        self.assertEqual(attachments.sizes('PROVIDED FOR VESSELS 8\'-0" DIAMETER'), ["8'-0"])
        self.assertEqual(attachments.sizes('1 1/2" PLUS T'), ["1 1/2"])
        self.assertEqual(attachments.sizes('1O" RAD.'), ["10"])          # O and 0 are the same shape in this lettering

    def test_lost_fraction_bar_is_refused(self):
        with self.assertRaises(ValueError):
            attachments.sizes('1 4" THK. PLATE')

    def test_reread(self):
        pdf = os.environ.get("SUPPORT_DETAILS_PDF")
        if not pdf:
            self.skipTest("SUPPORT_DETAILS_PDF not set")
        with tempfile.TemporaryDirectory() as tmp:
            attachments.main(pdf, tmp)
            for n in NAMES:
                f = f"attach.{n}-std.json"
                self.assertEqual((pathlib.Path(tmp) / f).read_text(), (ROOT / "datasets" / f).read_text())


class Data(unittest.TestCase):
    def test_millimetres_match_printed(self):
        fields = {"locking-stud": {"A": "collarOdMm", "B": "collarLengthMm", "C": "counterboreDiaMm", "D": "counterboreDepthMm",
                                   "E": "leastWebMm"},
                  "manway-hinge": {"A": "pinDiaMm", "B": "tabThkMm", "C": "holeDiaMm", "D": "tabRadiusMm"},
                  "insulation-ring": {"insulation": "insulationMm", "wr": "ringWidthMm", "clip": "clipLengthMm"},
                  "skirt-opening": {"A": "accessWidthMm"}}
        for name, cols in fields.items():
            for r in table(name):
                printed = dict(p.split(" ", 1) for p in r["srcValue"].split(", "))
                for k, c in cols.items():
                    self.assertEqual(generate.mm(printed[k]), r[c], (name, r["key"], k))
        for r in table("detail"):
            if r["valueMm"] is not None:
                self.assertEqual(generate.mm(r["srcValue"]), r["valueMm"], r["key"])

    def test_pipes_and_sections_exist(self):
        pipes = {(r["nps"], r["schedule"]) for r in choose.table("pipe.b36")}
        sections = {r["designation"] for r in choose.table("section.us")}
        for r in table("manway-davit"):
            self.assertLessEqual({(r["armNps"], r["armSchedule"]), (r["sleeveNps"], r["sleeveSchedule"])}, pipes)
        for r in table("column-davit"):
            self.assertIn((r["nps"], r["schedule"]), pipes)
        used = {r["section"] for r in table("pipe-support")} | {r["clipSection"] for r in table("insulation-ring")}
        used |= {r["outerSection"] for r in table("pipe-guide")} - {None}
        self.assertLessEqual(used, sections)

    def test_arm_slides_in_sleeve(self):
        pipe = {(r["nps"], r["schedule"]): r for r in choose.table("pipe.b36")}
        for r in table("manway-davit"):
            sleeve = pipe[(r["sleeveNps"], r["sleeveSchedule"])]
            self.assertGreater(sleeve["odMm"] - 2 * sleeve["wallMm"], pipe[(r["armNps"], r["armSchedule"])]["odMm"], r["key"])

    def test_pipe_support_load(self):
        # 6 in sch 40: OD 168.275, wall 7.112, bore 154.051. Steel pi/4*(168.275^2 - 154.051^2) = 3601 mm2 -> 28.27 kg/m,
        # water 18639 mm2 -> 18.64 kg/m, together 46.91 kg/m. 157 ft = 47.854 m -> 2245 kg -> 22.01 kN
        r = next(r for r in table("pipe-support") if r["key"] == "1|6|12")
        self.assertAlmostEqual(r["loadKn"], 22.01, delta=0.02)
        self.assertEqual((r["massKg"], r["spanAM"]), (14.97, 47.9))         # 33 lb

    def test_pipe_support_mass_grows(self):
        rows = [r for r in table("pipe-support") if r["massKg"]]
        self.assertEqual(len(rows), 5 * (6 + 7 + 6))
        for a, b in zip(rows, rows[1:]):
            if (a["form"], a["nps"]) == (b["form"], b["nps"]):
                self.assertLess(a["massKg"], b["massKg"], b["key"])

    def test_misprinted_length_is_left_out(self):
        r = next(r for r in table("pipe-support") if r["key"] == attachments.MISPRINT)
        self.assertIsNone(r["spanBM"])
        self.assertIn("misprint", r["srcValue"])


class Choice(unittest.TestCase):
    def test_pipe_support(self):
        # 8 in sch 40 is 74.8 kg/m full; 30 m = 22 kN. Arm 330 mm -> 14 in. Form 1 carries 17 kN there, form 2 30 kN.
        s = choose.pipe_support("8", "40", 30, 330)
        self.assertEqual((s["key"], s["row"]["massKg"]), ("2|8|14", 23.13))
        self.assertEqual(choose.pipe_support("8", "40", 15, 330)["key"], "1|8|14")
        self.assertIsNone(choose.pipe_support("20", "40", 15, 330))

    def test_davit_opening_ring(self):
        self.assertEqual(choose.column_davit(600, 1500)["key"], "4")
        self.assertIsNone(choose.column_davit(1000, 1500))
        self.assertEqual([choose.skirt_opening(od)["key"] for od in (900, 1500, 3224)], ["48", "54", "96"])
        self.assertEqual(choose.insulation_ring("2", 100)["key"], "2|4")
        self.assertIsNone(choose.insulation_ring("2", 125))


if __name__ == "__main__":
    unittest.main()
