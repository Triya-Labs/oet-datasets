# bolting.b1647 — provenance

`datasets/bolting.b1647a.json` (Series A) and `bolting.b1647b.json` (Series B) list the stud count, stud diameter and
raised-face stud length of ASME B16.47 flanges, NPS 26 to 60, class 150 to 900, with the heavy hex nut of that size.
They are **computed** datasets: dimensions only, same columns and mass formulas as `bolting.b165`
(`scripts/bolting.b165/SOURCE.md`). Two files, because a size and class has a different bolt pattern in each series.

```
python -I scripts/bolting.b1647/extract.py <sources-dir> scripts/bolting.b1647/input/observations.csv
python -I scripts/bolting.b1647/generate.py      # both datasets, verification files and REVIEW.md
python -I scripts/run_tests.py
```

`generate.py` needs only committed files. `extract.py` needs the snapshots listed in `sources.json` (URL and sha256 for
each file) in one folder.

## Sources (retrieved 2026-12-27)

| id | source | prints |
| --- | --- | --- |
| texasflange | Texas Flange, one page per series and class (https://texasflange.com/products/flange-dims-weights/) | holes, hole diameter, bolt length for a weld neck bolted to a blind; its note 2 makes the bolt 1/8 in smaller than the hole |
| wermac | wermac.org, stud bolts for B16.47 A and B (https://www.wermac.org/bolts/dims_studs_b16-47a_150_900.html, `...b_...`) | count, diameter in inches, length in whole mm |
| usafastener | USA Fastener (MW Components) flange charts, PDF | count, bolt diameter, length |

Nuts: ASME B18.2.2 heavy hex, the values `bolting.b165` keeps from three sources.

## Rules

- Count and diameter: at least two sources print the same value, and more agree than disagree.
- Length: the sources allow differently for the gasket and stud ends. Lengths within 1/4 in, or within 6 % of each other,
  agree; the longest agreeing one is kept and `srcValue` lists what each source prints. The choice moves the weight of a
  stud with its nuts by about 4 % at most.
- The Texas Flange Series B class 600 page prints its rows one column to the right of the headings; `extract.py` finds that
  by a "hole" larger than any B16.47 stud and moves the row back.
- Kept rows carry `verifiedBy: "script:bolting-b1647-crosscheck"`. No row was checked by a person.

## Left out

Class 75 (Series B): only Texas Flange prints it. Dissents and left-out cells are in `REVIEW.md`.
