"""Tests for bolting.b1647 (hand-derived values in comments).  Run:  python -I scripts/run_tests.py"""
from __future__ import annotations

import json
import math
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "lib"))


def _load(name: str):
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"bolting_b1647_{name}", HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


extract, generate = _load("extract"), _load("generate")


def rows_of(series: str) -> dict:
    d = json.loads((ROOT / "datasets" / f"bolting.b1647{series}.json").read_text(encoding="utf-8"))
    return {(r[0], r[1]): dict(zip(d["columns"], r)) for r in d["rows"]}


class Reading(unittest.TestCase):
    def test_bolt_is_an_eighth_smaller_than_its_hole(self):
        # 1.38 is 1-3/8 (1.375) to two decimals; less 1/8 = 1-1/4. 0.88 = 7/8 -> 3/4.
        self.assertEqual(extract.dia_from_hole("1.38"), "1-1/4")
        self.assertEqual(extract.dia_from_hole("0.88"), "3/4")
        self.assertIsNone(extract.dia_from_hole("1.45"))

    def test_length_from_whole_mm(self):
        # 8-3/4 in = 222.25 mm printed 222; 9 in = 228.6 printed 228; 23-3/4 in = 603.25 printed 603
        self.assertEqual(extract.length_from_mm("222"), "8-3/4")
        self.assertEqual(extract.length_from_mm("228"), "9")
        self.assertEqual(extract.length_from_mm("603"), "23-3/4")
        self.assertIsNone(extract.length_from_mm("…"))

    def test_fraction_joins_its_whole_number_only_when_printed_close(self):
        w = [{"x0": 0, "x1": 10, "text": "36"}, {"x0": 40, "x1": 50, "text": "3/4"},
             {"x0": 80, "x1": 85, "text": "5"}, {"x0": 87, "x1": 97, "text": "1/2"}]
        self.assertEqual([t for _, t in extract.merge_fractions(w, 4)], ["36", "3/4", "5 1/2"])

    def test_row_printed_one_column_right_of_its_heading(self):
        # hole column holds a stud length (14.13 in): no flange has such a hole, so the row is shifted
        self.assertEqual(extract.realign(["26", "x", "14.13", "1.75", "28"], 2), ["x", "14.13", "1.75", "28"])
        self.assertEqual(extract.realign(["26", "x", "1.75", "28"], 2), ["26", "x", "1.75", "28"])


class Voting(unittest.TestCase):
    P = {"a": 1, "b": 2, "c": 3}

    def test_length_window_is_the_wider_of_a_quarter_inch_and_six_percent(self):
        # 6 % of 24-1/2 = 1.47 in: 23-3/4 agrees. 6 % of 7-3/4 = 0.465 in: 7-1/4 (0.5 away) does not.
        self.assertEqual(generate.vote_length({"a": "24-1/2", "b": "23-3/4"}, self.P)["value"], "24-1/2")
        v = generate.vote_length({"a": "7-3/4", "b": "7", "c": "7-1/4"}, self.P)
        self.assertEqual((v["value"], v["agree"]), ("7-1/4", ["b", "c"]))

    def test_one_source_is_not_enough(self):
        obs = [{"source": "a", "key": "B|26|75", "field": f, "value": v} for f, v in
               (("count", "36"), ("dia", "5/8"), ("length", "4-1/2"))]
        rows, review, _, _ = generate.build(obs, self.P, {"5/8": ("1-1/16", "39/64")}, "")
        self.assertEqual((rows["B"], len(review)), ([], 3))


class Datasets(unittest.TestCase):
    def test_known_rows(self):
        # all three sources print these. 36 in Class 150 Series A: 32 studs 1-1/2 in; 11-1/4 in the longest of
        # 11, 11 and 11-1/4. mm = in x 25.4: 38.1 and 285.75
        a = rows_of("a")[("36", 150)]
        self.assertEqual((a["count"], a["boltDiaMm"], a["studLenMm"]), (32, 38.1, 285.75))
        # Series B: 44 studs 7/8 in (22.225 mm), smaller and more of them than Series A
        b = rows_of("b")[("36", 150)]
        self.assertEqual((b["count"], b["boltDiaMm"]), (44, 22.225))

    def test_size_range_and_heavier_classes(self):
        for s, classes in (("a", (150, 300, 400, 600, 900)), ("b", (150, 300, 400, 600, 900))):
            rows = rows_of(s)
            self.assertEqual({k[1] for k in rows}, set(classes))
            for (nps, cls), r in rows.items():
                self.assertIn(int(nps), range(26, 61, 2))
                self.assertEqual(r["count"] % 4, 0)
                self.assertGreater(r["studLenMm"], 2 * r["nutHMm"], (nps, cls))
                self.assertTrue(r["verifiedBy"].startswith("script:"))

    def test_bolt_area_grows_with_the_flange(self):
        # total bolt area carries the flange's pressure load ~ size^2, so for a class it never falls by more
        # than a stud count step (one lighter pattern) from one size to the next
        for s in "ab":
            rows = rows_of(s)
            for cls in (150, 300, 600):
                area = [rows[(str(n), cls)]["count"] * math.pi / 4 * rows[(str(n), cls)]["boltDiaMm"] ** 2
                        for n in range(26, 61, 2) if (str(n), cls) in rows]
                for x, y in zip(area, area[1:]):
                    self.assertGreater(y, 0.55 * x, (s, cls))

    def test_generate_reproduces_the_committed_files(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = pathlib.Path(t)
            (tmp / "datasets").mkdir()
            (tmp / "verification").mkdir()
            review = (HERE / "REVIEW.md").read_text(encoding="utf-8")
            subprocess.run([sys.executable, "-I", str(HERE / "generate.py"), str(tmp)], check=True, capture_output=True)
            self.assertEqual((HERE / "REVIEW.md").read_text(encoding="utf-8"), review)
            for s in "ab":
                for folder in ("datasets", "verification"):
                    f = f"{folder}/bolting.b1647{s}.json"
                    self.assertEqual((tmp / f).read_text(encoding="utf-8"), (ROOT / f).read_text(encoding="utf-8"), f)


if __name__ == "__main__":
    unittest.main()
