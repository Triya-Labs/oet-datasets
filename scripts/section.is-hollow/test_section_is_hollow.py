"""Tests for section.is-hollow (hand-derived values in comments).  Run:  python -I scripts/run_tests.py"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "lib"))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"section_is_hollow_{name}", HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


extract, generate = _load("extract"), _load("generate")


class Geometry(unittest.TestCase):
    def test_square_with_rounded_corners(self):
        # 100 x 100 x 5: 2 x 5 x (200 - 10) = 1900 mm2; corners (4 - pi) x (10^2 - 5^2) = 0.858407 x 75 = 64.38;
        # A = 1835.62 mm2 = 18.356 cm2; mass = 0.785 x 18.356 = 14.41 kg/m
        self.assertAlmostEqual(generate.mass("SHS", 100, 100, 5), 14.41, places=2)

    def test_round(self):
        # 114.3 x 4.5: pi x 109.8 x 4.5 = 1552.26 mm2 = 15.523 cm2; x 0.785 = 12.19 kg/m
        self.assertAlmostEqual(generate.mass("CHS", 114.3, 0, 4.5), 12.19, places=2)


class Reading(unittest.TestCase):
    def test_two_sizes_side_by_side(self):
        got = extract.boxes("75X50X2.0 3.72 4.74 37.16 19.91 120X60X3.6 9.51 12.11 220.75", "p")
        self.assertEqual([(o["shape"], o["a"], o["b"], o["t"], o["massText"]) for o in got],
                         [("RHS", "75", "50", "2", "3.72"), ("RHS", "120", "60", "3.6", "9.51")])

    def test_round_rows(self):
        got = extract.rounds("60.30 4.00 5.55 7.07 2148 28.17 9.34 114.30 4.50 12.19 15.52 8709 234.32", "p")
        self.assertEqual([(o["a"], o["t"], o["massText"]) for o in got], [("60.3", "4", "5.55"), ("114.3", "4.5", "12.19")])


class Rule(unittest.TestCase):
    def row(self, kg, area="18.36"):
        return {"shape": "SHS", "a": "100", "b": "100", "t": "5", "massText": kg, "areaText": area, "where": "p"}

    def test_keeps_only_masses_that_match_dimensions_and_area(self):
        self.assertEqual(len(generate.build([self.row("14.41")], "")[0]), 1)
        for bad in ([self.row("14.70")], [self.row("14.41", "19.36")], [self.row("14.41"), self.row("14.40")]):
            rows, _, review = generate.build(bad, "")
            self.assertEqual((rows, len(review)), ([], 1))


class Dataset(unittest.TestCase):
    def test_common_sizes(self):
        d = json.loads((ROOT / "datasets" / "section.is-hollow.json").read_text(encoding="utf-8"))
        by = {r[0]: dict(zip(d["columns"], r)) for r in d["rows"]}
        self.assertEqual(by["SHS 100X100X5"]["kgPerM"], 14.41)
        self.assertEqual(by["CHS 114.3X4.5"]["kgPerM"], 12.19)
        self.assertIn("RHS 100X50X4", by)
        self.assertEqual({r["series"] for r in by.values()}, set(generate.SERIES.values()))
        self.assertGreater(len(by), 600)

    def test_generate_reproduces_the_committed_files(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = pathlib.Path(t)
            for folder in ("datasets", "verification"):
                (tmp / folder).mkdir()
            subprocess.run([sys.executable, "-I", str(HERE / "generate.py"), str(tmp)], check=True, capture_output=True)
            for folder in ("datasets", "verification"):
                f = f"{folder}/section.is-hollow.json"
                self.assertEqual((tmp / f).read_text(encoding="utf-8"), (ROOT / f).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
