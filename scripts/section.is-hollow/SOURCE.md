# section.is-hollow — provenance

`datasets/section.is-hollow.json` lists hollow steel sections with their mass per metre: square and rectangular to
IS 4923:2017 ("SHS 100X100X5", "RHS 100X50X4") and round to IS 1161:2014 ("CHS 114.3X4.5"; outside diameter x wall, mm).

Source: APL Apollo, "Structural Product Profile", December 2020,
https://aplapollo.com/wp-content/uploads/2020/11/Structural_Product-Profile_Dec_2020.pdf (sha256 in `sources.json`),
retrieved 2026-12-27. Not redistributed; only the factual masses are extracted, with this attribution.

```
python -I scripts/section.is-hollow/extract.py <sources-dir> scripts/section.is-hollow/input/observations.csv
python -I scripts/section.is-hollow/generate.py
python -I scripts/run_tests.py
```

## Check on every row

A hollow section's mass follows from its dimensions, so the second source is arithmetic, not another print:

- square and rectangular: A = 2T(D + B - 2T) - (4 - pi)(ro^2 - ri^2) with corner radii ro = 2T, ri = T
- round: A = pi (D - T) T
- mass = 0.785 x A (cm2), steel 7850 kg/m3

A row is kept when the printed mass is within 0.6 % of that (plus print rounding) and also matches the area printed
beside it. All 633 rows read passed. `verifiedBy` is `script:section-is-hollow-geometry`; no row was checked by a person.

Not covered: hollow sections to EN 10219 / EN 10210 and American HSS sizes.
