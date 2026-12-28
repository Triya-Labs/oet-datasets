"""Read lettering that a PDF draws as pen strokes (CAD text with no text layer).

The drawing lettering is a single-line CAD font: every character is one or a few polylines, the same shape each time.
Strokes that touch are joined into a character and matched to the outlines in glyphs.json (the font's characters,
scaled to height 1). A character that fits no outline raises, so nothing is guessed.
"""
from __future__ import annotations

import json
import math
import pathlib

GLYPHS = pathlib.Path(__file__).with_name("glyphs.json")
EXACT = 0.016     # mean distance to the outline, in character heights: the same shape up to the rounding in the PDF
MATCH = 0.031     # the furthest that is still accepted, for a character with no near rival
LINE = 8.4        # pt: longer strokes are table rules and drawing lines, not lettering
STEP = 0.06


def bbox(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def touch(a, b, gap=0.25):
    return a[0] <= b[2] + gap and b[0] <= a[2] + gap and a[1] <= b[3] + gap and b[1] <= a[3] + gap


def dots(strokes, squeeze=1.0):
    """Points along the strokes, moved to the origin and scaled so that the larger side is 1.
    squeeze narrows the shape, for lettering the draughtsman condensed to fit a cell."""
    x0, y0, x1, y1 = bbox([p for s in strokes for p in s])
    k = 1 / max(x1 - x0, y1 - y0, 0.1)
    out = []
    for s in strokes:
        pts = [((x - x0) * k * squeeze, (y - y0) * k) for x, y in s]
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            n = max(1, math.ceil(math.dist((ax, ay), (bx, by)) / STEP))
            out += [(ax + (bx - ax) * i / n, ay + (by - ay) * i / n) for i in range(n + 1)]
    return out


def distance(a, b):
    """Mean nearest-point distance, the worse of the two directions."""
    def one(p, q):
        return sum(min(math.dist(u, v) for v in q) for u in p) / len(p)
    return max(one(a, b), one(b, a))


class Reader:
    """Lettering of one page. turned is the angle of the text in degrees, anticlockwise; True is 90, text that runs up
    the page (positions are then (-y, x)). For lettering on an isometric view it is the matrix that straightens it."""

    def __init__(self, page, turned=False, line=LINE):
        self.long, self.short = [], []
        if not isinstance(turned, tuple):
            a = math.radians(90 if turned is True else turned)
            cos, sin = round(math.cos(a), 9), round(math.sin(a), 9)
            turned = (cos, -sin, sin, cos)
        a, b, c, d = turned
        for shape in list(page.curves) + list(page.lines):
            pts = [(a * x + b * y, c * x + d * y) for x, y in shape["pts"]]
            box = bbox(pts)
            (self.short if max(box[2] - box[0], box[3] - box[1]) < line else self.long).append((box, pts))
        self.outlines = json.loads(GLYPHS.read_text(encoding="utf-8"))
        self.glyphs = [(ch, dots(s)) for ch, s in self.outlines]
        self.cache = {}

    def rules(self):
        """Horizontal (y, x0, x1) and vertical (x, y0, y1) straight lines longer than lettering."""
        h, v = [], []
        for _, pts in self.long:
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                if abs(ay - by) < 0.3 and abs(ax - bx) > LINE:
                    h.append(((ay + by) / 2, min(ax, bx), max(ax, bx)))
                elif abs(ax - bx) < 0.3 and abs(ay - by) > LINE:
                    v.append(((ax + bx) / 2, min(ay, by), max(ay, by)))
        return h, v

    def characters(self, box):
        """Joined strokes wholly inside box, left to right within a line of text."""
        inside = [(b, s) for b, s in self.short
                  if b[0] >= box[0] and b[2] <= box[2] and b[1] >= box[1] and b[3] <= box[3]]
        # A fraction bar leans over its neighbours, so it stands alone.
        groups = [[(b, s)] for b, s in inside if len(s) == 2 and b[2] - b[0] > 2 and b[3] - b[1] > 5.5]
        rest = [t for t in inside if [t] not in groups]
        while rest:
            grown = [rest.pop()]
            for g in grown:
                near = [t for t in rest if touch(g[0], t[0])]
                rest = [t for t in rest if t not in near]
                grown += near
            groups.append(grown)
        out = []
        for g in groups:
            strokes = [s for _, s in g]
            out.append((bbox([p for s in strokes for p in s]), strokes))
        return out

    def match(self, box, strokes):
        w, h = box[2] - box[0], box[3] - box[1]
        if len(strokes) == 1 and len(strokes[0]) == 2 and h < 0.3:
            return "-"
        if len(strokes) == 1 and len(strokes[0]) == 2 and w > 2 and h > 5.5:
            return "/"
        if max(w, h) < 3.4:
            return "'"
        key = tuple(sorted(tuple((round(x - box[0], 1), round(y - box[1], 1)) for x, y in s) for s in strokes))
        if key not in self.cache:
            self.cache[key] = self.nearest(strokes, w / h if h else 9)
        d, ch = self.cache[key]
        if d > MATCH:
            raise ValueError(f"unknown character at {box}: nearest {ch!r} at {d:.3f}")
        return ch

    def nearest(self, strokes, slim):
        """(distance, character). An outline is also tried condensed to the width of the letter. A fair match counts
        only when every other character is at least twice as far away."""
        mine, best = dots(strokes), {}
        size = bbox(mine)[2:]
        for (ch, d), (_, s) in zip(self.glyphs, self.outlines):
            if len(s) != len(strokes):
                continue
            tries = [d] if math.dist(size, bbox(d)[2:]) < 0.12 else []
            x0, y0, x1, y1 = bbox([p for t in s for p in t])
            if x1 - x0 > 0.3 and y1 - y0 > 0.99 and 0.5 < slim / (x1 - x0) < 1:
                tries.append(dots(s, slim / (x1 - x0)))
            for t in tries:
                best[ch] = min(best.get(ch, 9.0), distance(mine, t))
        ranked = sorted((d, ch) for ch, d in best.items()) + [(9.0, "nothing")] * 2
        (d, ch), (rival, _) = ranked[:2]
        return (d if d <= EXACT or rival >= 2 * d else 9.0), ch

    def text(self, box):
        """The lettering inside box; lines joined with a space, two inch ticks written as one \"."""
        return " ".join(t for _, t in self.lines([(b, self.match(b, s)) for b, s in self.characters(box)]))

    def words(self):
        """[(box, text)] of every run of known characters on the page; other shapes are skipped. For finding labels."""
        chars = []
        for b, s in self.characters((-9999, -9999, 9999, 9999)):
            try:
                chars.append((b, self.match(b, s)))
            except ValueError:
                pass
        return self.lines(chars, split=9)

    @staticmethod
    def lines(chars, split=None):
        lines, small = [], []
        for b, ch in sorted(chars, key=lambda t: (t[0][1], t[0][0])):
            mid = (b[1] + b[3]) / 2
            row = next((r for r in lines if r[0] <= mid <= r[1]), None)
            if ch in "-'":
                small.append((b, ch))
            elif row is None:
                lines.append([b[1], b[3], [(b, ch)]])
            else:
                row[2].append((b, ch))
        letters = [(b, r) for r in lines for b, _ in r[2]]
        for b, ch in small:                             # a tick or dash belongs to the line of the letter next to it
            beside = [(max(a[0] - b[2], b[0] - a[2]), i) for i, (a, r) in enumerate(letters)
                      if r[0] - 1.5 <= (b[1] + b[3]) / 2 <= r[1] + 1.5]
            if beside:
                letters[min(beside)[1]][1][2].append((b, ch))
            else:
                lines.append([b[1] - 4, b[3] + 4, [(b, ch)]])
                letters.append((b, lines[-1]))
        out = []
        for _, _, row in lines:
            row.sort(key=lambda t: t[0][0])
            low = (min(b[1] for b, _ in row) + 2 * max(b[3] for b, _ in row)) / 3       # a tick down there is a full stop
            row = [(b, "." if ch == "'" and (b[1] + b[3]) / 2 > low else ch) for b, ch in row]
            tall = max(b[3] - b[1] for b, _ in row)
            s, last, box = "", None, None
            for b, ch in row:
                if split and last is not None and b[0] - last > split:
                    out.append((box, s.replace("''", '"')))
                    s, last, box = "", None, None
                if last is not None and b[0] - last > 0.75 * min(tall, 5.5) and ch not in "-'" and s[-1:] != "-":
                    s += " "
                s, last = s + ch, b[2]
                box = b if box is None else bbox([box[:2], box[2:], b[:2], b[2:]])
            out.append((box, s.replace("''", '"')))
        return out
