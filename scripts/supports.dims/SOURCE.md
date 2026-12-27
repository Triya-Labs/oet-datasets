# supports.dims: provenance

Four datasets of support dimensions by size and load, so that Tonnage's default supports have plate thicknesses and
weights found in real practice:

| dataset | what | picked by |
| --- | --- | --- |
| `support.saddle` | saddles for vessels 159-4000 mm | vessel diameter, load on one saddle |
| `support.lug` | side brackets, short and long reach, 6.3-630 kN each | load on one bracket |
| `support.leg` | pipe and angle legs, 10-160 kN each | load on one leg, leg height |
| `support.skirt-base` | skirt base ring, bolts, chairs, 400-6300 mm | skirt diameter, 4M/D + F |

## Sources (retrieved 2026-12-27)

| document | copy | sha256 |
| --- | --- | --- |
| OST 26-2091-93, Supports of horizontal vessels and apparatus. Construction (in force by letter of the state committee, 1993) | https://neftoenergomash.ru/gosty-i-snipy/ost-26-2091-93-opory-gorizontalnyh-sosudov-i-apparatov.-konstrukciya (primary) | `b4d184090fc9e8714aa63b5f812c62f053a94069005a9fd6c4d122ea0fed0a02` |
| OST 26-2091-93, Supports of horizontal vessels and apparatus. Construction (in force by letter of the state committee, 1993) | https://sarrz.ru/proektirovschiku/spravochnaya_informatsiya__gost_snipyi_pb/opory_gorizontalnyh_sosudov/konstrukcija_opor_sosudov.html (second copy) | `9dc0f3165654babe954b924d8d5d9bb913a35ad834de74560a6cd9a1f200c018` |
| GOST 26296-84, Overhung supports of suspended vertical vessels and apparatus. Basic dimensions (decree of the USSR State Committee for Standards No. 3436, 28 Sep 1984) | https://engenegr.ru/gost-26296-84 (primary) | `b8f0078e9f7507c5ccbbe5f2c7b0eae183362aa73a01bd6401b6214ce4fa9fa9` |
| GOST 26296-84, Overhung supports of suspended vertical vessels and apparatus. Basic dimensions (decree of the USSR State Committee for Standards No. 3436, 28 Sep 1984) | https://dnaop.com/html/76572/doc-%D0%93%D0%9E%D0%A1%D0%A2_26296-84 (second copy (separate OCR of the printed page)) | `e370c55dcfa4a6e839e661c986c698484aea26c0e777fae9bf6d3a8d526bf08d` |
| ATK 24.200.03-90, Leg supports of vertical apparatus. Types, construction and dimensions (order of the USSR Ministry of Heavy Machine Building VA-002-1-6288, 19 Jun 1990) | https://files.stroyinf.ru/Data2/1/4294847/4294847832.htm (primary) | `da9e9903a921c631a790ebf47ae26ea3a3c1a2afc49b65dbc6e09ba828338a40` |
| ATK 24.200.03-90, Leg supports of vertical apparatus. Types, construction and dimensions (order of the USSR Ministry of Heavy Machine Building VA-002-1-6288, 19 Jun 1990) | https://www.opengost.ru/iso/23_gosty_iso/23020_gost_iso/2302001_gost_iso/7697-atk-24.200.03-90-opory-stoyki-vertikalnyh-apparatov.-tipy-konstrukciya-i-razmery.html (second copy) | `15643e22c882a6314fca53e47e1225320082994214f64d9a2fa9636704d1f4e0` |
| ATK 24.200.04-90, Cylindrical and conical supports of vertical apparatus. Types and basic dimensions (order of the USSR Ministry of Heavy Machine Building AV-002-1-8993, 20 Sep 1990) | https://files.stroyinf.ru/Data1/8/8754/index.htm (primary) | `733c13494d55ef6d829a70e16d2627b4d4da04c2a0dbdeb7eea3d1cdc3451e2a` |
| ATK 24.200.04-90, Cylindrical and conical supports of vertical apparatus. Types and basic dimensions (order of the USSR Ministry of Heavy Machine Building AV-002-1-8993, 20 Sep 1990) | https://www.opengost.ru/iso/23_gosty_iso/23020_gost_iso/2302001_gost_iso/7706-atk-24.200.04-90-opory-cilindricheskie-i-konicheskie-vertikalnyh-apparatov.-tipy-i-razmery.html (second copy) | `ea97b30e2f4ad7f1c74da8f4d2c9b66ecdb0ab3b27d018872f19f226242d938d` |

All four were put in force by state bodies (USSR State Committee for Standards, USSR Ministry of Heavy Machine
Building, the successor state committee) and are published openly. Article 1259(6) of the Russian Civil Code excludes
official documents of state bodies from copyright (English text: https://www.fips.ru/en/documents/civil-code-of-the-russian-federation-4.php).
This is our reading, not legal advice; it is least clear for OST 26-2091-93, an industry standard
approved by letter. Only dimensions, loads and masses are taken; no text or drawing is copied. Page snapshots are not
redistributed.

## Pipeline

```
python -I scripts/supports.dims/extract.py <sources-dir> scripts/supports.dims/input/observations.csv
python -I scripts/supports.dims/generate.py scripts/supports.dims/input/observations.csv datasets scripts/supports.dims/REVIEW.md
python -I scripts/supports.dims/crosscheck.py <reports-dir> datasets/support.saddle.json verification/support.saddle.json
SUPPORTS_SOURCES=<sources-dir> python -I scripts/run_tests.py   # without the variable the re-extract test is skipped
```

## How rows are checked

1. Two public copies of each document are read and compared cell by cell. For saddles, legs and skirts the two copies
   very likely share one digitisation, so agreement there only rules out page errors. The bracket copy is a separate OCR.
2. The documents print a mass for saddles, brackets and legs. The mass is recomputed from the row's dimensions;
   agreement within 5 % (legs 15 %, their printed mass is a rounded-up maximum) gives `script:supports-mass-recompute`.
   This is independent of how the page was digitised. Saddle rows outside 5 % are left out.
3. Skirt bases have no printed mass: `script:supports-two-copies`, diameters in order, and the document's two worked
   examples reproduced from the table (test).
4. Saddle shape and level against two US vessel software reports (`verification/support.saddle.json`):

| report | saddle pair in report | same dimensions, this shape | table row, same wear plate |
| --- | --- | --- | --- |
| 1576 mm OD (http://files.engineering.com/files/abf84674-0e4e-453f-9033-e8121505d439/saddle.pdf) | 346 kg | 331 kg (-4.1%) | 341.4 |
| 4337 mm OD (https://www.codeware.com/prospects/bgr-tech/COMPRESS-PV-Report.pdf) | 3040 kg | 2954 kg (-2.8%) | outside the table |

No row has been checked by a person.

## Limits

- Rows are sized for the permitted load stated, in carbon steel, with the saddle 180 mm clear under the shell. A taller
  saddle needs a deeper web and ribs.
- No bracket with a top plate or a continuous top and bottom ring, and no legs above 160 kN or 1.6 m, are in these
  documents.

## Searched and not used

- JB/T 4712.1-4712.4-2007 / NB/T 47065-2018 (vessel supports): the copies online are marked "copyright, reproduction
  prohibited". Not read beyond the title pages.
- DIN 28080 (saddles), 28081 (legs), 28082 (skirts), 28083 (brackets): sold by DIN Media, no free edition found.
- EIL standards 7-12-0002 and 7-12-0006: no public copy with a clear right to use.
- Wessels reference catalogue (US): gives saddle, base ring and angle leg weights by tank diameter to 72 in, but no
  dimensions; light 125 psi tanks.
