# supports.pip: provenance

| dataset | what | picked by |
| --- | --- | --- |
| `support.saddle-pip` | saddles, 16-144 in OD, on concrete, on steel, and a small type | shell OD |
| `support.leg-pip` | angle and beam legs, 12-120 in OD | shell OD |
| `support.lug-pip` | two support lugs with top plate | load (`choose.py`) |
| `support.skirt-chair-pip` | skirt base ring and anchor chair, types A-D, 3/4-3 in bolts | anchor bolt size |

## Source

PIP VEFV1100, *Vessel/S&T Heat Exchanger Standard Details (U.S. Customary Units)*, Process Industry Practices, technical
revision October 2017, sheets VEFV1104 to VEFV1115. Read 2026-12-28 from the maintainer's copy, sha256 in `extract.py`.

**The document is copyrighted (PIP, Construction Industry Institute, The University of Texas at Austin) and its notice
limits copying to members and subscribers. Do not commit the PDF, its pages, drawings or notes.** Only dimensions are kept here, as
facts, converted to millimetres in our own table layout with our own descriptions. That is our reading, not legal advice.
The four datasets are separate files and can be removed without touching `support.saddle`, `support.lug`, `support.leg`
or `support.skirt-base`.

## How it is read

The sheets are CAD drawings without a text layer. `strokes.py` reads the pen strokes of the lettering against the
character outlines in `glyphs.json` and stops at any shape it does not know; `extract.py` finds each table cell from the
ruled lines and each single dimension from its place on the drawing. Checks:

- saddle, angle leg and skirt chair B/C/D sizes are printed on two or three sheets and must agree
  (`script:supports-pip-sheets-agree`); the small saddle, chair A, beam legs and lugs have one sheet
  (`script:supports-pip-one-sheet`);
- saddle and lug widths must add up as drawn, and saddle bases must span the 120 degree arc;
- `srcValue` holds the printed sizes and a test converts them again;
- the saddle picked for a 3200 ID x 5000 vessel weighs within 5 % of the independent `support.saddle` one.

No row has been checked by a person.

## Limits

- No load rating is printed. `choose.py` estimates one by comparing with the load-rated `support.*` tables, and moves to
  those tables when the load or the diameter is above it.
- Not printed, so not in the data: saddle height, leg length, base plate reach of the lugs, bolt count of skirts.
- `choose.py` uses 180 mm between the shell and the base plate, the value of `support.saddle`.
