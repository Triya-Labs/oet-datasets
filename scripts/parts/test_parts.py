"""Tests for the built-in parts generator and the committed parts/*.json.

Run all dataset tests:  python -I scripts/run_tests.py
(or this file:          python -I scripts/parts/test_parts.py)

Weights are tested where they are computed, in Tonnage (packages/core/test/parts/builtin.test.ts, hand-derived).
Here: the committed parts are exactly what the generator makes, rule values come from rules.supports, and every
part obeys the kernel's save-time rules (Tonnage KERNEL §15.1) so it loads without diagnostics.
"""
from __future__ import annotations

import json
import math
import pathlib
import re
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import generate  # noqa: E402
import support_sizes as sizes  # noqa: E402

PARTS = sorted((ROOT / "parts").glob("*.json"))
TEMPLATES = sorted((HERE / "templates").glob("*.json"))
RULES = generate.load_rules(ROOT / "datasets/rules.supports.json")

# Tonnage expression language (KERNEL §10): functions, if, PI.
FUNCTIONS = {"sqrt", "abs", "floor", "ceil", "round", "min", "max", "if"}
RESERVED = FUNCTIONS | {"PI"}
LABEL_PARAMS = {"basis", "schedule", "designation", "shape"}
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
NUMBER = re.compile(r"(?<![A-Za-z0-9_])\d+(\.\d+)?([eE][+-]?\d+)?")


def identifiers(expr: str) -> set[str]:
    return set(IDENT.findall(NUMBER.sub(" ", expr)))


def load(path: pathlib.Path) -> dict:
    return json.loads(path.read_text())


class Generated(unittest.TestCase):
    def test_committed_parts_match_the_generator(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "parts"
            review = pathlib.Path(tmp) / "REVIEW.md"
            generate.main([str(HERE / "templates"), str(ROOT / "datasets/rules.supports.json"), str(out), str(review)])
            made = {p.name: p.read_text() for p in out.glob("*.json")}
            self.assertEqual(sorted(made), [p.name for p in PARTS])
            for p in PARTS:
                self.assertEqual(made[p.name], p.read_text(), f"{p.name}: re-run scripts/parts/generate.py")
            self.assertEqual(review.read_text(), (HERE / "REVIEW.md").read_text(), "REVIEW.md is stale")

    def test_one_template_per_part(self):
        self.assertEqual([t.name for t in TEMPLATES], [p.name for p in PARTS])
        self.assertEqual(len(PARTS), 65)

    def test_every_default_has_a_stated_source(self):
        for t in TEMPLATES:
            for inp in load(t)["inputs"]:
                placeholder = isinstance(inp.get("default"), dict)
                self.assertTrue(placeholder or inp.get("$source"), f"{t.name} {inp['name']}: no $source")


class RuleValues(unittest.TestCase):
    """KERNEL §4 rules are read from rules.supports, never typed."""

    def defaults(self, name: str) -> dict:
        return {i["name"]: i["default"] for i in load(ROOT / "parts" / name)["inputs"]}

    def test_saddle_rules(self):
        d = self.defaults("saddle-set.json")
        r = RULES["rows"]
        self.assertEqual(d["n_saddles"], r["SADDLE COUNT"]["value"])
        self.assertEqual(d["arc"], r["SADDLE WEAR PLATE ARC"]["value"])
        # chord of a 120° arc per diameter = sin 60° = 0.866025; horn height = (1 - cos 60°)/2 = 0.25
        self.assertEqual((d["k_chord"], d["k_horn"]), (0.866025, 0.25))

    def test_saddle_arc_table(self):
        rows = {r["key"]: r["values"] for t in load(ROOT / "parts/saddle-set.json")["tables"]
                if t["name"] == "saddle_arcs" for r in t["rows"]}
        self.assertEqual(list(rows), list(range(90, 181, 5)))
        for arc, v in rows.items():
            half = math.radians(arc / 2)
            self.assertEqual(v["k_chord"], round(math.sin(half), 6))
            self.assertEqual(v["k_horn"], round((1 - math.cos(half)) / 2, 6))
            # mean height over the chord, by a midpoint sum of the circle (radius 0.5 per diameter)
            n, c = 20000, math.sin(half) / 2
            mean = sum(0.5 - math.sqrt(0.25 - (c * (2 * (i + 0.5) / n - 1)) ** 2) for i in range(n)) / n
            self.assertAlmostEqual(v["k_mean"], mean, places=5)
        # 180°: the chord is the diameter, the horn is at the centre line
        self.assertEqual((rows[180]["k_chord"], rows[180]["k_horn"]), (1.0, 0.5))

    def test_base_ring_rules(self):
        d = self.defaults("base-ring.json")
        self.assertEqual(d["k_w"], RULES["rows"]["SKIRT BASE RING WIDTH PER OD"]["value"])
        self.assertEqual(d["k_t"], RULES["rows"]["SKIRT BASE RING THICKNESS PER SKIRT T"]["value"])

    def test_anchor_chair_table_from_od_classes(self):
        # rules: OD ≤ 1000 → 4, ≤ 2000 → 8, ≤ 3000 → 12, else 16. Step keys are lower bounds just above each
        # upper bound, so OD 1000 still gets 4 and OD 1000.5 gets 8.
        part = load(ROOT / "parts/anchor-chairs.json")
        rows = part["tables"][0]["rows"]
        steps = [RULES["rows"][f"SKIRT ANCHOR CHAIRS {i}"] for i in range(1, 5)]
        self.assertEqual([r["values"]["n_chairs"] for r in rows], [s["value"] for s in steps])
        self.assertEqual([r["key"] for r in rows], [0] + [s["odMaxMm"] + generate.STEP_EPS for s in steps[:-1]])
        self.assertEqual(self.defaults("anchor-chairs.json")["n_chairs"], steps[0]["value"])


STEEL = 7850e-9      # kg/mm3


def weigh(name: str, skip: tuple[str, ...] = (), **entered) -> float:
    """Plate weight of one built-in part from its own expressions, kg (pipe primitives are not used here)."""
    part = load(ROOT / "parts" / name)
    v = {i["name"]: i["default"] for i in part["inputs"]}
    v |= {k: entered[k] for k in ("D", "arc", "t_shell") if k in entered}
    for t in part["tables"]:
        v |= [r["values"] for r in t["rows"] if r["key"] <= v[t["keyInput"]]][-1]
    v |= entered
    env = {"__builtins__": {}, "PI": math.pi, "max": max, "min": min, "sqrt": math.sqrt,
           "iff": lambda c, a, b: a if c else b, **v}

    def value(e):  # our own committed expressions
        return eval(re.sub(r"\bif\(", "iff(", e), env) if isinstance(e, str) else e  # noqa: S307

    kg = 0.0
    for p in part["primitives"]:
        if p["id"] in skip:
            continue
        q = p["params"]
        if p["kind"] == "plate-polygon":
            pts = [(value(x), value(y)) for x, y in q["points"]]
            area = abs(sum(a * d - c * b for (a, b), (c, d) in zip(pts, pts[1:] + pts[:1]))) / 2
        elif p["kind"] == "annulus":
            area = math.pi / 4 * (value(q["od"]) ** 2 - value(q["id"]) ** 2)
        else:
            area = value(q["w"]) * value(q["h"])
        kg += value(p["qty"]) * area * value(q["t"]) * STEEL
    return kg


class SupportSizes(unittest.TestCase):
    """Default sizes by shell OD come from the published support tables, and our shapes give the published masses."""

    def test_every_saddle_row_used_has_the_published_mass(self):
        """One saddle of the row's own sizes, without its wear plate, within 8 % of the printed mass."""
        for od, r in sizes.saddle_rows():
            with self.subTest(saddle=r["key"]):
                kg = weigh("saddle-set.json", skip=("wear",), D=od, n_saddles=1, **sizes.saddle_values(r))
                self.assertLess(abs(kg / r["publishedKg"] - 1), 0.08, f"{kg:.1f} against {r['publishedKg']} kg")

    def test_saddle_against_two_us_software_reports(self):
        for r in load(ROOT / "verification/support.saddle.json")["reports"]:
            with self.subTest(report=r["file"]):
                kg = weigh("saddle-set.json", D=2 * r["radius"], w_s=r["B"], t_p=r["web"], t_base=r["base"],
                           n_ribs=r["ribs"], h_gap=r["height"] - r["radius"] - r["base"], w_wear=r["wearW"],
                           t_wear=r["wear"], w_rib=r["B"], t_rib=r["web"])
                self.assertLess(abs(kg / r["pairKg"] - 1), 0.15, f"{kg:.0f} against {r['pairKg']} kg")

    def test_every_standard_saddle_against_its_own_drawing(self):
        """The part's shape (chord × mean height) against choose.saddle_kg, which follows the drawing plate by plate."""
        for r in sizes.std_saddle_rows():
            with self.subTest(saddle=r["key"]):
                bare, whole = sizes.choose.saddle_kg(r, r["odMm"])
                kg = weigh("saddle-set.json", D=r["odMm"], n_saddles=1)
                self.assertLess(abs(kg / whole - 1), 0.05, f"{kg:.1f} against {whole:.1f} kg")
                kg = weigh("saddle-set.json", skip=("wear",), D=r["odMm"], n_saddles=1)
                self.assertLess(abs(kg - bare), max(0.5, 0.05 * bare), f"{kg:.1f} against {bare:.1f} kg")

    def test_the_standard_details_are_the_defaults_in_their_range(self):
        # a 3200 ID x 12 drum: 126 in OD is 3200.4, so the 132 in row: 5/8 in web and base, 5 inner ribs of 1/2 in
        part = {t["name"]: t["rows"] for t in load(ROOT / "parts/saddle-set.json")["tables"]}
        at = lambda rows, od: [r["values"] for r in rows if r["key"] <= od][-1]  # noqa: E731
        v = at(part["saddle_sizes"], 3224)
        self.assertEqual((v["t_p"], v["t_base"], v["n_ribs"], v["t_rib"]), (15.875, 15.875, 7, 12.7))
        for r in sizes.std_saddle_rows():
            self.assertEqual(at(part["saddle_sizes"], r["odMm"]), sizes.std_saddle_values(r))
        legs = load(ROOT / "parts/leg-set.json")["tables"][0]["rows"]
        for r in sizes.rows("support.leg-std"):
            self.assertEqual(at(legs, r["odMaxMm"])["n_legs"], r["legCount"])
            self.assertEqual(at(legs, r["odMaxMm"])["NPS_leg"], 0)
            self.assertEqual([x["sections"] for x in legs if x["key"] <= r["odMaxMm"]][-1], {"section": r["section"]})
        lugs = load(ROOT / "parts/support-lugs.json")["tables"][0]["rows"]
        self.assertEqual([at(lugs, od)["w_base"] for od in (800, 1400, 1600)], [152.4, 152.4, 203.2])

    def test_every_default_lug_has_the_published_mass(self):
        """One bracket without its pad, within 8 % of the printed mass (the masses are rounded)."""
        for od in sizes.OD_CLASSES:
            if sizes.std_lug_row(od):
                continue            # standard details print no mass
            r = sizes.lug_row(od)
            kg = weigh("support-lugs.json", skip=("pad",), D=od, n_lugs=1)
            self.assertLess(abs(kg / r["publishedKg"] - 1), 0.08, f"OD {od}: {kg:.1f} against {r['publishedKg']} kg")

    def test_legs_carry_their_class(self):
        pipes = {n: (od, wall) for n, od, wall in sizes.pipes_sch40()}
        for od in [c for c in sizes.OD_CLASSES if c > 3048]:
            row, kn = sizes.leg_values(od), sizes.support_load_kn(od, sizes.count(od))
            d, wall = pipes[row["NPS_leg"]]
            kl_r = sizes.LEG_LENGTH / (math.hypot(d, d - 2 * wall) / 4)
            self.assertLessEqual(kn * 1000 / (math.pi * (d - wall) * wall), sizes.allowable_axial(2 * kl_r))
            self.assertLessEqual(kn * 1000 / row["a_base"] ** 2, sizes.BEARING)

    def test_full_weight_by_hand(self):
        # OD 2000, length 6000: shell pi/4 x 2^2 x 6 = 18.850 m3; two 2:1 heads 2 x pi/24 x 2^3 = 2.094 m3 -> 20 944 kg.
        # Steel: wall max(8, 10) = 10; 7850 x 1.3 x pi x 2 x (6 + 1) x 0.010 = 4488 kg.
        self.assertAlmostEqual(sizes.full_weight_kg(2000), 20943.95 + 4488.35, delta=1)

    def test_larger_vessels_never_get_lighter_supports(self):
        for name in ("saddle-set.json", "support-lugs.json"):
            kg = [weigh(name, D=od, t_shell=10) for od in range(600, 5001, 50)]
            for a, b in zip(kg, kg[1:]):
                self.assertGreaterEqual(b, a * 0.97, name)

    def test_no_plate_too_thin(self):
        """1/4 in web and 3/8 in base for the smallest vessels, 1/2 in web from 72 in up."""
        for row in sizes.saddle_table():
            self.assertGreaterEqual(row["values"]["t_p"], 12.7 if (row["odMaxMm"] or 1e9) > 1828.8 else 6.35)
            self.assertGreaterEqual(row["values"]["t_base"], 9.525)
        for od in sizes.OD_CLASSES:
            v = sizes.lug_values(od)
            self.assertGreaterEqual(min(v["t_base"], v["t_g"], v["t_top"]), 8)

    def test_bracket_arrangements_by_hand(self):
        # OD 800, standard bracket: l_base 195, top plate 50.8 x 152.4 x 19.05 = 1.157746 kg each.
        plain, top, rings = (weigh("support-lugs.json", D=800, t_shell=10, type=t) for t in (1, 2, 3))
        self.assertAlmostEqual(top - plain, 4 * 1.157746, places=4)
        # rings in place of 4 bottom plates (195 x 152.4 x 19.05 = 4.444104 kg) and 4 top plates:
        # bottom pi/4 (1190^2 - 800^2) x 19.05 = 91.145743 kg, top pi/4 (901.6^2 - 800^2) x 19.05 = 20.304459 kg
        bottom = math.pi / 4 * (1190 ** 2 - 800 ** 2) * 19.05 * STEEL
        upper = math.pi / 4 * (901.6 ** 2 - 800 ** 2) * 19.05 * STEEL
        self.assertAlmostEqual(rings, plain - 4 * 4.444104 + bottom + upper, places=4)

    def test_skirt_base_by_hand(self):
        # 1 in bolts, 8 of them, skirt OD 2000: ring OD 2000 + 2 x 95.25 = 2190.5, ID 2190.5 - 2 x 152.4 = 1885.7, t 12.7
        ring = math.pi / 4 * (2190.5 ** 2 - 1885.7 ** 2) * 12.7 * STEEL
        self.assertAlmostEqual(weigh("skirt-base.json", D=2000, type=1), ring, places=6)
        # gussets 95.25 x (117.475 + 22.225 = 139.7) x 9.525 = 0.994943 kg x 16
        self.assertAlmostEqual(weigh("skirt-base.json", D=2000, type=2), ring + 16 * 0.994943, places=3)
        # chairs: gussets 95.25 x 117.475 x 9.525 = 0.836657 x 16, top plates 127 x 95.25 x 22.225 = 2.110491 x 8
        self.assertAlmostEqual(weigh("skirt-base.json", D=2000, type=3), ring + 16 * 0.836657 + 8 * 2.110491, places=3)
        # top ring: pi/4 (2190.5^2 - 2000^2) x 22.225
        upper = math.pi / 4 * (2190.5 ** 2 - 2000 ** 2) * 22.225 * STEEL
        self.assertAlmostEqual(weigh("skirt-base.json", D=2000, type=4), ring + 16 * 0.836657 + upper, places=3)

    def test_skirt_sizes_by_bolt(self):
        rows = {t["name"]: t["rows"] for t in load(ROOT / "parts/skirt-base.json")["tables"]}["skirt_sizes"]
        at = lambda d: [r["values"] for r in rows if r["key"] <= d][-1]  # noqa: E731
        for r in sizes.rows("support.skirt-chair-std"):
            if r["form"] == "B":
                v = at(r["boltMm"])
                self.assertEqual((v["w_ring"], v["t_top"], v["l_top"]), (r["ringWidthMm"], r["topPlateThkMm"], r["topPlateLengthMm"]))
        self.assertEqual(at(24), at(25.4))              # M24 takes the 1 in row
        self.assertEqual(at(30), at(31.75))


class AttachmentSizes(unittest.TestCase):
    """Proportions of attachments and internals, by hand. Their weights are tested in Tonnage."""

    def test_trunnion_by_hand(self):
        # 6 in XS: 168.275 x 10.973; Z = pi/32 (168.275^4 - 146.329^4)/168.275 = 200 295 mm3; stub 150 long, load at 75
        # P = 60 x 200 295 / 75 = 160 236 N; two stubs / (1.5 x 9.81) = 21 778 kg -> 21 700
        row = sizes.trunnion_table()[0]
        self.assertEqual((row["odMaxMm"], row["values"]["NPS_tr"], row["values"]["L_tr"]), (21700, 6, 150))

    def test_beams_by_span(self):
        # span / 20 and span / 15, rounded up to a rolled depth: 3000 -> 150; 200. 5000 -> 250; 333 -> 350
        at = lambda kind, d: next(r for r in sizes.beam_table(kind) if (r["odMaxMm"] or 1e9) >= d)["values"]["section"]  # noqa: E731
        self.assertEqual((at("beam", 3000), at("heavy_beam", 3000)), ("ISMC 150", "ISMC 200"))
        self.assertEqual((at("beam", 5000), at("heavy_beam", 5000)), ("ISMB 250", "ISMB 350"))

    def test_formula_defaults(self):
        self.assertEqual(generate.formula_value("max(1, ceil(L/s) - 1)", {"L": 6000, "s": 2900}), 2)
        self.assertEqual(generate.formula_value("if(a <= 1, 0.5, 2)", {"a": 1}), 0.5)
        with self.assertRaises(NameError):
            generate.formula_value("below + 1", {})

    def test_lifting_lug_by_hand(self):
        # 10 000 kg on 2 lugs with 1.5: 73.575 kN each. Pin: sqrt(2000 x 73.575/(pi x 50)) = 30.61, x 1.25 = 38.26 -> 40
        # width 160, height 4.5 x 40 = 180, thickness 73 575/(100 x 40/1.25) = 22.99 -> 24
        d = {i["name"]: i["default"] for i in load(ROOT / "parts/lifting-lug.json")["inputs"]}
        self.assertEqual((d["P"], d["d_hole"], d["w"], d["h"], d["t"]), (73.575, 40, 160, 180, 24))


class KernelRules(unittest.TestCase):
    """Tonnage KERNEL §15.1 save-time checks, so each part loads with no diagnostics."""

    def test_parts(self):
        for path in PARTS:
            with self.subTest(part=path.name):
                part = load(path)
                self.assertTrue(part["id"].startswith("builtin."))
                self.assertEqual(part["scope"], "builtin")
                names = [i["name"] for i in part["inputs"]]
                self.assertEqual(len(names), len(set(names)), "input names unique")
                self.assertFalse(set(names) & RESERVED, "input names not reserved")
                for i in part["inputs"]:
                    if "formula" in i:
                        above = set(names[:names.index(i["name"])])
                        self.assertFalse(identifiers(i["formula"]) - above - RESERVED, f"{i['name']}: formula")
                        self.assertNotIn("binding", i)
                if any("formula" in i for i in part["inputs"]):
                    self.assertTrue(all(i.get("label") for i in part["inputs"]), "every input has a label")
                sections = [x["name"] for x in part.get("sections", [])]
                self.assertFalse(set(sections) & set(names), "a section has its own name")
                self.assertFalse(set(sections) & RESERVED)
                ids = [p["id"] for p in part["primitives"]]
                self.assertEqual(len(ids), len(set(ids)), "primitive ids unique")
                for p in part["primitives"]:
                    exprs = [(k, v) for k, v in p["params"].items() if isinstance(v, str) and k not in LABEL_PARAMS]
                    exprs += [("points", c) for pt in p["params"].get("points", []) for c in pt if isinstance(c, str)]
                    if isinstance(p["qty"], str):
                        exprs.append(("qty", p["qty"]))
                    for k, v in exprs:
                        unknown = identifiers(v) - set(names) - RESERVED
                        self.assertFalse(unknown, f"{p['id']}.{k} = {v!r}: unknown {unknown}")
                    for k in LABEL_PARAMS & set(p["params"]):
                        self.assertIsInstance(p["params"][k], str)
                tables = part.get("tables", [])
                self.assertEqual(len({t["name"] for t in tables}), len(tables))
                for t in tables:
                    self.assertIn(t["keyInput"], names)
                    self.assertNotIn("formula", next(i for i in part["inputs"] if i["name"] == t["keyInput"]))
                    keys = [r["key"] for r in t["rows"]]
                    self.assertEqual(keys, sorted(set(keys)), f"table {t['name']} strictly ascending")
                    for r in t["rows"]:
                        self.assertLessEqual(set(r["values"]), set(names) - {t["keyInput"]})
                        self.assertLessEqual(set(r.get("sections", {})), set(sections))


class Generator(unittest.TestCase):
    FAKE = {"version": "0", "rows": {
        "A": {"key": "A", "odMaxMm": None, "value": 7},
        "S 1": {"key": "S 1", "odMaxMm": 500, "value": 2},
        "S 2": {"key": "S 2", "odMaxMm": None, "value": 3},
    }}

    def test_placeholders(self):
        src: list[str] = []
        self.assertEqual(generate.resolve({"$rule": "A"}, self.FAKE, src), 7)
        self.assertEqual(generate.resolve({"$ruleFirst": "S"}, self.FAKE, src), 2)
        self.assertEqual(
            generate.resolve({"$ruleSteps": {"prefix": "S", "value": "n"}}, self.FAKE, src),
            [{"key": 0, "values": {"n": 2}}, {"key": 500.001, "values": {"n": 3}}],
        )
        self.assertEqual(generate.resolve({"$arc": {"value": "k_chord", "at": 60}}, self.FAKE, src), 0.5)  # sin 30°
        self.assertEqual(src, ["rules.supports A", "rules.supports S 1", "rules.supports S 1..2"])

    def test_missing_rule_fails_loudly(self):
        with self.assertRaises(KeyError):
            generate.resolve({"$rule": "NOPE"}, self.FAKE, [])
        with self.assertRaises(KeyError):
            generate.step_rows(self.FAKE, "NOPE")

    def test_strips_source_and_orders_keys(self):
        part, review = generate.build({
            "tags": [], "category": "support", "primitives": [], "inputs": [
                {"name": "x", "unit": "mm", "default": {"$rule": "A"}},
                {"name": "y", "unit": "mm", "default": 3, "$source": "here"}],
            "scope": "builtin", "version": "1.0.0", "name": "N", "id": "builtin.n"}, self.FAKE)
        self.assertEqual(list(part), ["id", "name", "version", "scope", "inputs", "primitives", "category", "tags"])
        self.assertEqual(part["inputs"][1], {"name": "y", "unit": "mm", "default": 3})
        self.assertEqual(review, [("x", 7, "rules.supports A"), ("y", 3, "here")])


if __name__ == "__main__":
    unittest.main()
