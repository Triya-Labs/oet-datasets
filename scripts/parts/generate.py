#!/usr/bin/env python3
"""Generate the built-in parametric parts (Tonnage DATA-MODEL §6 Part JSON) from templates.

Usage: python -I scripts/parts/generate.py <templates dir> <rules.supports.json> <out parts dir> <REVIEW.md>
       (no arguments: the repository defaults)

The templates under scripts/parts/templates/ are the authored source. Every value that Tonnage's KERNEL §4
states as a rule is not typed in a template but read here from datasets/rules.supports.json:

  {"$rule": "<KEY>"}                     → the rule row's value
  {"$ruleFirst": "<PREFIX>"}             → the value of the first OD step row "<PREFIX> 1"
  {"$ruleSteps": {"prefix", "value"}}    → a step LookupTable's rows from the "<PREFIX> 1..n" rows
  {"$sinHalf": <number or $rule>}        → sin(x/2 degrees), 6 decimals (chord of an arc per diameter)
  {"$arc": {"value", "at"}}              → one saddle arc factor (`arc_factors`) at an angle
  {"$arcSteps": {"from", "to", "step"}}  → step rows key a → all saddle arc factors at a
  {"$size": "<part>.<name>"}             → the first row's value in support_sizes.py's table for that part
  {"$sizeSteps": "<part>"}               → that whole table as step rows (a steel section goes in the row's `sections`)
  {"$sinPi": n}, {"$baySteps": {from,to}}→ distance between neighbours of n legs on a circle, per diameter: sin(180°/n)

`$source` on an input says where its default comes from; it is stripped from the part and listed in REVIEW.md.
Deterministic; prints one line per part written.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import support_sizes  # noqa: E402

DEFAULTS = (ROOT / "scripts/parts/templates", ROOT / "datasets/rules.supports.json", ROOT / "parts",
            ROOT / "scripts/parts/REVIEW.md")

# Step keys are lower bounds ("largest key ≤ OD"); the rules give upper bounds ("OD ≤ odMaxMm"). A class
# starts just above the previous bound, so a step key is the previous bound + STEP_EPS mm.
STEP_EPS = 0.001


def load_rules(path: pathlib.Path) -> dict:
    d = json.loads(path.read_text())
    cols = d["columns"]
    rows = {r[cols.index("key")]: dict(zip(cols, r)) for r in d["rows"]}
    return {"version": d["version"], "rows": rows}


def rule(rules: dict, key: str):
    if key not in rules["rows"]:
        raise KeyError(f"rules.supports has no row {key!r}")
    return rules["rows"][key]["value"]


def step_rows(rules: dict, prefix: str) -> list[dict]:
    rows, i = [], 1
    while f"{prefix} {i}" in rules["rows"]:
        rows.append(rules["rows"][f"{prefix} {i}"])
        i += 1
    if not rows:
        raise KeyError(f"rules.supports has no rows {prefix!r} 1..n")
    for r in rows[:-1]:
        if r["odMaxMm"] is None:
            raise ValueError(f"{r['key']}: only the last step may be open-ended")
    return rows


def arc_factors(deg: float) -> dict[str, float]:
    """Saddle geometry per shell OD at a contact angle: chord between the horns, height from the bottom of the shell to
    the horns, and the mean height from that level to the shell over the chord."""
    a = math.radians(deg / 2)
    return {
        "k_chord": round(math.sin(a), 6),
        "k_horn": round((1 - math.cos(a)) / 2, 6),
        "k_mean": round(0.5 - (math.sin(a) * math.cos(a) + a) / (4 * math.sin(a)), 6),
    }


SIZES = support_sizes.sizes()


def resolve(value, rules: dict, sources: list[str]):
    """Replace placeholders in a template value; records the rule keys used in `sources`."""
    if isinstance(value, dict):
        if "$rule" in value:
            sources.append(f"rules.supports {value['$rule']}")
            return rule(rules, value["$rule"])
        if "$ruleFirst" in value:
            sources.append(f"rules.supports {value['$ruleFirst']} 1")
            return step_rows(rules, value["$ruleFirst"])[0]["value"]
        if "$ruleSteps" in value:
            spec = value["$ruleSteps"]
            rows = step_rows(rules, spec["prefix"])
            sources.append(f"rules.supports {spec['prefix']} 1..{len(rows)}")
            out, key = [], 0
            for r in rows:
                out.append({"key": key, "values": {spec["value"]: r["value"]}})
                if r["odMaxMm"] is not None:
                    key = round(r["odMaxMm"] + STEP_EPS, 6)
            return out
        if "$arc" in value:
            return arc_factors(resolve(value["$arc"]["at"], rules, sources))[value["$arc"]["value"]]
        if "$arcSteps" in value:
            s = value["$arcSteps"]
            return [{"key": a, "values": arc_factors(a)} for a in range(s["from"], s["to"] + 1, s["step"])]
        if "$sinPi" in value:
            return round(math.sin(math.pi / value["$sinPi"]), 6)
        if "$baySteps" in value:
            s = value["$baySteps"]
            return [{"key": n, "values": {"k_bay": round(math.sin(math.pi / n), 6)}} for n in range(s["from"], s["to"] + 1)]
        if "$size" in value:
            part, name = value["$size"].split(".")
            sources.append(f"support_sizes.py {part} table by shell OD")
            return SIZES[part][0]["values"][name]
        if "$sizeSteps" in value:
            out, key = [], 0
            for r in SIZES[value["$sizeSteps"]]:
                numbers = {k: v for k, v in r["values"].items() if not isinstance(v, str)}
                texts = {k: v for k, v in r["values"].items() if isinstance(v, str)}
                out.append({"key": key, "values": numbers, **({"sections": texts} if texts else {})})
                if r["odMaxMm"] is not None:
                    key = round(r["odMaxMm"] + STEP_EPS, 6)
            return out
        return {k: resolve(v, rules, sources) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v, rules, sources) for v in value]
    return value


PART_KEYS = ["id", "name", "version", "scope", "inputs", "sections", "tables", "primitives", "category", "tags", "note"]


def build(template: dict, rules: dict) -> tuple[dict, list[tuple[str, object, str]]]:
    """One part from one template, plus (input, default, source) rows for REVIEW.md."""
    review = []
    inputs = []
    for inp in template["inputs"]:
        sources: list[str] = []
        clean = {k: resolve(v, rules, sources) for k, v in inp.items() if k != "$source"}
        inputs.append(clean)
        review.append((clean["name"], clean["default"], inp.get("$source") or "; ".join(sources)))
    part = dict(template)
    part["inputs"] = inputs
    if "sections" in part:
        part["sections"] = resolve(part["sections"], rules, [])
        review += [(x["name"], x["default"], "support_sizes.py leg table by shell OD") for x in part["sections"]]
    if "tables" in part:
        part["tables"] = resolve(part["tables"], rules, [])
    part = {k: part[k] for k in PART_KEYS if k in part}
    return part, review


def main(argv: list[str]) -> int:
    tdir, rules_path, out_dir, review_path = (pathlib.Path(a) for a in argv) if argv else DEFAULTS
    rules = load_rules(rules_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Built-in parts: defaults to review",
        "",
        f"Generated by `scripts/parts/generate.py` from `scripts/parts/templates/` and `rules.supports` "
        f"{rules['version']}. Every input default and where it comes from. Defaults marked \"no public source\" "
        "or \"support_sizes.py\" are Tonnage's own estimating choices: the maintainer reviews them (needs-human issue), and users replace "
        "them by entering values or installing a pack.",
        "",
    ]
    written = 0
    for t in sorted(tdir.glob("*.json")):
        part, review = build(json.loads(t.read_text()), rules)
        name = part["id"].removeprefix("builtin.")
        if name != t.stem:
            raise ValueError(f"{t.name}: id {part['id']!r} does not match the file name")
        (out_dir / f"{name}.json").write_text(json.dumps(part, indent=2, ensure_ascii=False) + "\n")
        lines += [f"## {part['name']} (`{part['id']}` {part['version']})", "",
                  "| Input | Default | Source |", "| --- | --- | --- |"]
        lines += [f"| `{n}` | {json.dumps(v)} | {s} |" for n, v, s in review]
        lines.append("")
        print(f"{name}.json: {len(part['inputs'])} inputs, {len(part['primitives'])} primitives")
        written += 1
    review_path.write_text("\n".join(lines))
    print(f"{written} parts written to {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
