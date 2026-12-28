# supports.std: provenance

| dataset | what | picked by |
| --- | --- | --- |
| `support.saddle-std` | saddles, 16-144 in OD, on concrete, on steel, and a small type | shell OD |
| `support.leg-std` | angle and beam legs, 12-120 in OD | shell OD |
| `support.lug-std` | two support lugs with top plate | load (`choose.py`) |
| `support.skirt-chair-std` | skirt base ring and anchor chair, types A-D, 3/4-3 in bolts | anchor bolt size |
| `attach.pipe-support-std` | brackets for vertical pipes, with fabricated weight and load | pipe size, arm, load |
| `attach.pipe-guide-std` | pipe guides and their spacing | pipe size, arm |
| `attach.manway-davit-std`, `attach.manway-hinge-std` | cover davits and hinges, 20 and 24 in | manway size, class |
| `attach.column-davit-std` | davits at the top of a column | lifted load, reach |
| `attach.skirt-opening-std` | access openings and vents | vessel OD |
| `attach.insulation-ring-std` | insulation support rings, vertical vessels | insulation thickness |
| `attach.locking-stud-std` | locking stud collars, removable tubesheets | stud size |
| `attach.detail-std` | single dimensions that complete the tables above, and vortex breaker, ladder rung, grounding lug, nameplate bracket, fireproofing nuts | item name |

## Source

A published industry standard for vessel details in US customary units: its support sheets and its attachment sheets. The
document is not named here, at the maintainer's request. Read 2026-12-28 from the maintainer's copy; the sha256 in `extract.py`
identifies it.

**The document is copyrighted and its notice limits copying to members and subscribers of its publisher. Do not commit the
PDF, its pages, drawings or notes, or its name.** Only dimensions are kept here, as
facts, converted to millimetres in our own table layout with our own descriptions. That is our reading, not legal advice.
The datasets are separate files and can be removed without touching `support.saddle`, `support.lug`, `support.leg`
or `support.skirt-base`.

## How it is read

The sheets are CAD drawings without a text layer. `strokes.py` reads the pen strokes of the lettering against the
character outlines in `glyphs.json` and stops at any shape it does not know; `extract.py` finds each table cell from the
ruled lines and each single dimension from its place on the drawing. `attachments.py` does the same for the attachment
sheets. Checks:

- saddle, angle leg and skirt chair B/C/D sizes are printed on two or three sheets and must agree
  (`script:supports-std-sheets-agree`); the small saddle, chair A, beam legs and lugs have one sheet
  (`script:supports-std-one-sheet`);
- saddle and lug widths must add up as drawn, and saddle bases must span the 120 degree arc;
- `srcValue` holds the printed sizes and a test converts them again;
- the saddle picked for a 3200 ID x 5000 vessel weighs within 5 % of the independent `support.saddle` one.
- pipe supports: the printed pipe lengths for two schedules must give the same load on the bracket (they do, within the
  rounding to whole feet), and the printed weight must grow with the arm by the weight of the two channels;
- manway and column davits and skirt openings are printed on two sheets that must agree; davit arms must fit their sleeves;
- hinge holes must be the pin plus 1/16 in, stud counterbores the collar plus 1/8 in.

No row has been checked by a person.

Two readings of the source: form 1 brackets for 10 in "schedule 80" only fit the load with the 1/2 in extra strong wall, so
the row says XS; and the 31 ft printed for that pipe at 16 in arm is a misprint (33 ft at the longer 18 in), left out.

## Limits

- No load rating is printed. `choose.py` estimates one by comparing with the load-rated `support.*` tables, and moves to
  those tables when the load or the diameter is above it.
- Not printed, so not in the data: saddle height, leg length, base plate reach of the lugs, bolt count of skirts.
- `choose.py` uses 180 mm between the shell and the base plate, the value of `support.saddle`.
- Pipe supports for 20 in pipe and larger, pipe clamps, and manway davits for other sizes than 20 and 24 in are not in the source.
