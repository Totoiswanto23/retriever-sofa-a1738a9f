#!/usr/bin/env python3
"""Deny Everything: a golden retriever, an exploded sofa cushion.

The dog sits bolt upright and proud in the crater of the middle cushion,
white stuffing drifting over the sofa, the rug and its own head, eyes
sliding sideways, insisting it saw nothing. The burst seam, the fluff
everywhere and that face carry the whole joke.

Pure standard library (the grader's python3.13 has no Pillow): a small
scanline rasterizer paints flat shapes at twice final size, averages the
result down to 1024x1024, and encodes the PNG with zlib. Deterministic:
every puff of fluff sits at a fixed, hand-placed coordinate.
"""

import math
import os
import struct
import zlib

SS = 2  # supersampling; the shipped picture is 1024x1024
SIZE = 1024 * SS

WALL = (250, 231, 199)
WALL_SHADE = (240, 214, 176)
FLOOR = (178, 110, 66)
FLOOR_LINE = (150, 88, 50)
RUG = (196, 84, 72)
RUG_RING = (222, 128, 104)
SOFA = (35, 108, 112)
SOFA_LIGHT = (52, 132, 136)
SOFA_DARK = (24, 80, 86)
CUSHION = (66, 152, 154)
FLUFF = (255, 253, 248)
FLUFF_SHADE = (226, 224, 216)
DOG = (232, 166, 74)
DOG_DARK = (198, 124, 46)
DOG_LIGHT = (246, 198, 120)
CREAM = (255, 238, 205)
INK = (58, 38, 26)
NOSE = (44, 30, 28)
PINK = (238, 150, 140)
WOOD = (110, 68, 40)


def pts(pairs):
    return [(x * SS, y * SS) for x, y in pairs]


def rect_box(x0, y0, x1, y1):
    return [x0 * SS, y0 * SS, x1 * SS, y1 * SS]


class Canvas:
    """A tiny flat-shape painter over an RGB bytearray."""

    def __init__(self):
        self.pixels = bytearray(bytes(WALL) * (SIZE * SIZE))

    def run(self, y, x0, x1, colour):
        if y < 0 or y >= SIZE:
            return
        x0 = max(0, int(x0))
        x1 = min(SIZE, int(x1))
        if x1 <= x0:
            return
        start = (y * SIZE + x0) * 3
        self.pixels[start:start + (x1 - x0) * 3] = bytes(colour) * (x1 - x0)

    def rectangle(self, box, colour):
        for y in range(int(box[1]), int(box[3])):
            self.run(y, box[0], box[2], colour)

    def _oval_edges(self, box, y):
        cx = (box[0] + box[2]) / 2
        cy = (box[1] + box[3]) / 2
        rx = (box[2] - box[0]) / 2
        ry = (box[3] - box[1]) / 2
        t = (y + 0.5 - cy) / ry
        if abs(t) >= 1:
            return None
        dx = rx * math.sqrt(1 - t * t)
        return cx - dx, cx + dx

    def oval(self, box, fill=None, outline=None, width=1):
        if fill is not None:
            for y in range(int(box[1]), int(box[3])):
                edge = self._oval_edges(box, y)
                if edge:
                    self.run(y, edge[0], edge[1], fill)
        if outline is not None:
            inner = [box[0] + width, box[1] + width,
                     box[2] - width, box[3] - width]
            for y in range(int(box[1]), int(box[3])):
                outer = self._oval_edges(box, y)
                if not outer:
                    continue
                cut = None
                if inner[1] <= y < inner[3]:
                    cut = self._oval_edges(inner, y)
                if cut:
                    self.run(y, outer[0], cut[0], outline)
                    self.run(y, cut[1], outer[1], outline)
                else:
                    self.run(y, outer[0], outer[1], outline)

    def polygon(self, points, colour):
        ys = [p[1] for p in points]
        ring = list(zip(points, points[1:] + points[:1]))
        for y in range(int(min(ys)), int(max(ys))):
            hits = []
            for (x0, y0), (x1, y1) in ring:
                if (y0 <= y + 0.5 < y1) or (y1 <= y + 0.5 < y0):
                    hits.append(x0 + (y + 0.5 - y0) * (x1 - x0) / (y1 - y0))
            hits.sort()
            for i in range(0, len(hits) - 1, 2):
                self.run(y, hits[i], hits[i + 1], colour)

    def _dot(self, cx, cy, radius, colour):
        for y in range(int(cy - radius), int(cy + radius) + 1):
            t = (y + 0.5 - cy) / radius if radius else 1
            if abs(t) < 1:
                dx = radius * math.sqrt(1 - t * t)
                self.run(y, cx - dx, cx + dx, colour)

    def stroke(self, points, colour, width=1, closed=False):
        path = list(points)
        if closed:
            path.append(path[0])
        radius = width / 2
        for (x0, y0), (x1, y1) in zip(path, path[1:]):
            steps = max(1, int(math.hypot(x1 - x0, y1 - y0) / max(1, radius / 2)))
            for i in range(steps + 1):
                self._dot(x0 + (x1 - x0) * i / steps,
                          y0 + (y1 - y0) * i / steps, radius, colour)

    def arc(self, box, start_deg, end_deg, colour, width=1):
        cx = (box[0] + box[2]) / 2
        cy = (box[1] + box[3]) / 2
        rx = (box[2] - box[0]) / 2
        ry = (box[3] - box[1]) / 2
        sweep = (end_deg - start_deg) % 360 or 360
        steps = max(10, int(sweep * max(rx, ry) / 160))
        for i in range(steps + 1):
            angle = math.radians(start_deg + sweep * i / steps)
            self._dot(cx + rx * math.cos(angle), cy + ry * math.sin(angle),
                      width / 2, colour)

    def rounded(self, box, radius, fill, outline=None, width=1):
        """Rounded rectangle built from a cross of rectangles and corners."""
        x0, y0, x1, y1 = box
        r = radius * SS
        self.rectangle([x0 + r, y0, x1 - r, y1], fill)
        self.rectangle([x0, y0 + r, x1, y1 - r], fill)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.oval([cx - r, cy - r, cx + r, cy + r], fill=fill)
        if outline is not None:
            w = width
            self.stroke([(x0 + r, y0), (x1 - r, y0)], outline, w)
            self.stroke([(x0 + r, y1), (x1 - r, y1)], outline, w)
            self.stroke([(x0, y0 + r), (x0, y1 - r)], outline, w)
            self.stroke([(x1, y0 + r), (x1, y1 - r)], outline, w)
            self.arc([x0, y0, x0 + 2 * r, y0 + 2 * r], 180, 270, outline, w)
            self.arc([x1 - 2 * r, y0, x1, y0 + 2 * r], 270, 360, outline, w)
            self.arc([x1 - 2 * r, y1 - 2 * r, x1, y1], 0, 90, outline, w)
            self.arc([x0, y1 - 2 * r, x0 + 2 * r, y1], 90, 180, outline, w)


# A chunky 5x7 bitmap font, just the letters the denial needs.
FONT = {
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "N": ["#...#", "##..#", "##..#", "#.#.#", "#..##", "#..##", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    " ": ["....."] * 7,
}


def draw_text(canvas, text, cx, top, scale, colour):
    width = len(text) * 6 * scale - scale
    x = cx - width // 2
    for char in text:
        glyph = FONT[char]
        for row, line in enumerate(glyph):
            for col, cell in enumerate(line):
                if cell == "#":
                    canvas.rectangle(
                        rect_box(x + col * scale, top + row * scale,
                                 x + (col + 1) * scale, top + (row + 1) * scale),
                        colour)
        x += 6 * scale


def puff(canvas, cx, cy, r):
    """One cloud of cushion stuffing: overlapping white lobes, grey base."""
    canvas.oval(rect_box(cx - r, cy - r * 0.62, cx + r, cy + r * 0.72),
                fill=FLUFF_SHADE)
    for dx, dy, rr in ((-0.55, 0.05, 0.55), (0.0, -0.32, 0.68),
                       (0.55, 0.02, 0.55), (-0.25, 0.28, 0.5),
                       (0.3, 0.3, 0.48)):
        canvas.oval(rect_box(cx + (dx - rr) * r, cy + (dy - rr) * r,
                             cx + (dx + rr) * r, cy + (dy + rr) * r),
                    fill=FLUFF)


def draw_room(canvas):
    canvas.rectangle(rect_box(0, 800, 1024, 1024), FLOOR)
    for y in (852, 908, 964):
        canvas.stroke(pts([(0, y), (1024, y)]), FLOOR_LINE, 5 * SS)
    canvas.stroke(pts([(0, 800), (1024, 800)]), FLOOR_LINE, 7 * SS)
    # A picture frame knocked crooked by the blast, top left.
    frame = [(84, 96), (300, 70), (318, 238), (102, 264)]
    canvas.polygon(pts(frame), WOOD)
    canvas.polygon(pts([(104, 112), (286, 90), (300, 222), (118, 244)]), WALL_SHADE)
    canvas.oval(rect_box(150, 118, 220, 188), fill=(244, 190, 84))
    canvas.polygon(pts([(118, 240), (190, 176), (240, 216), (268, 190),
                        (300, 222)]), SOFA_LIGHT)
    canvas.stroke(pts(frame), INK, 6 * SS, closed=True)
    # Rug under the sofa.
    canvas.oval(rect_box(60, 812, 964, 1006), fill=RUG)
    canvas.oval(rect_box(104, 834, 920, 986), outline=RUG_RING, width=9 * SS)


def draw_sofa(canvas):
    # Legs first, then the big teal body of the sofa.
    for x in (150, 838):
        canvas.rectangle(rect_box(x, 806, x + 36, 884), WOOD)
    canvas.rounded(rect_box(104, 292, 920, 660), 70, SOFA, INK, 8 * SS)
    # Back cushions: the two outer ones survive, seams and all.
    for x0, x1 in ((150, 386), (638, 874)):
        canvas.rounded(rect_box(x0, 330, x1, 612), 46, SOFA_LIGHT, SOFA_DARK, 6 * SS)
        canvas.stroke(pts([((x0 + x1) // 2, 352), ((x0 + x1) // 2, 590)]),
                      SOFA_DARK, 5 * SS)
    # The middle back cushion is split down its seam, stuffing spilling out.
    canvas.rounded(rect_box(398, 330, 626, 612), 46, SOFA_LIGHT, SOFA_DARK, 6 * SS)
    tear = [(512, 338), (492, 420), (528, 486), (500, 560), (516, 606)]
    canvas.stroke(pts(tear), INK, 10 * SS)
    for cx, cy, r in ((512, 392, 44), (496, 478, 52), (524, 552, 46)):
        puff(canvas, cx, cy, r)
    # Seat base and the two intact seat cushions.
    canvas.rounded(rect_box(104, 606, 920, 826), 44, SOFA, INK, 8 * SS)
    for x0, x1 in ((168, 398), (626, 856)):
        canvas.rounded(rect_box(x0, 592, x1, 716), 38, CUSHION, SOFA_DARK, 6 * SS)
    # Arms, fat and unbothered.
    canvas.rounded(rect_box(58, 452, 216, 812), 66, SOFA, INK, 8 * SS)
    canvas.rounded(rect_box(808, 452, 966, 812), 66, SOFA, INK, 8 * SS)
    canvas.oval(rect_box(84, 466, 190, 560), fill=SOFA_LIGHT)
    canvas.oval(rect_box(834, 466, 940, 560), fill=SOFA_LIGHT)


def draw_explosion(canvas):
    """The crater: torn cushion flaps and the first ring of fluff."""
    # Two fabric flaps peeled back from the burst seam, jagged edges up.
    left_flap = [(398, 706), (404, 606), (452, 652), (470, 596),
                 (512, 664), (500, 716)]
    right_flap = [(626, 706), (620, 606), (572, 652), (554, 596),
                  (512, 664), (524, 716)]
    canvas.polygon(pts(left_flap), SOFA_DARK)
    canvas.polygon(pts(right_flap), SOFA_DARK)
    canvas.stroke(pts(left_flap), INK, 7 * SS, closed=True)
    canvas.stroke(pts(right_flap), INK, 7 * SS, closed=True)
    # Stitching torn loose along the seam, hanging in threads.
    for x, y in ((446, 640), (486, 622), (540, 622), (580, 640)):
        canvas.stroke(pts([(x, y), (x + 8, y + 34), (x - 4, y + 58)]),
                      CREAM, 5 * SS)
    # The mound the dog is enthroned on.
    for cx, cy, r in ((356, 706, 86), (452, 742, 104), (572, 742, 104),
                      (668, 706, 86), (512, 700, 96), (300, 756, 66),
                      (724, 756, 66)):
        puff(canvas, cx, cy, r)


def draw_dog(canvas):
    # Tail sweeping out to the right, tipped with cream, fluff caught in it.
    canvas.arc(rect_box(596, 600, 884, 838), -38, 78, DOG_DARK, 54 * SS)
    canvas.oval(rect_box(806, 646, 884, 724), fill=CREAM)
    puff(canvas, 742, 700, 40)
    # Sitting body, chest out like a statue of innocence.
    canvas.oval(rect_box(366, 424, 658, 788), fill=DOG)
    canvas.oval(rect_box(366, 424, 658, 788), outline=INK, width=7 * SS)
    canvas.oval(rect_box(438, 500, 586, 776), fill=CREAM)
    # Hind paws planted wide in the fluff.
    for box in ((322, 726, 466, 806), (558, 726, 702, 806)):
        canvas.oval(rect_box(*box), fill=DOG)
        canvas.oval(rect_box(*box), outline=INK, width=6 * SS)
    for x in (374, 408, 612, 646):
        canvas.stroke(pts([(x, 748), (x, 788)]), DOG_DARK, 7 * SS)
    # Front legs ramrod straight, paws together, on the record.
    for x0 in (452, 522):
        canvas.rounded(rect_box(x0, 586, x0 + 52, 792), 24, DOG, INK, 6 * SS)
        canvas.oval(rect_box(x0 - 8, 756, x0 + 60, 812), fill=DOG_LIGHT)
        canvas.oval(rect_box(x0 - 8, 756, x0 + 60, 812),
                    outline=INK, width=6 * SS)
    for x in (478, 548):
        canvas.stroke(pts([(x, 772), (x, 800)]), DOG_DARK, 6 * SS)

    # Floppy retriever ears, darker gold, framing the denial.
    canvas.oval(rect_box(348, 252, 452, 512), fill=DOG_DARK)
    canvas.oval(rect_box(572, 252, 676, 512), fill=DOG_DARK)
    canvas.oval(rect_box(348, 252, 452, 512), outline=INK, width=7 * SS)
    canvas.oval(rect_box(572, 252, 676, 512), outline=INK, width=7 * SS)
    # Head held high.
    canvas.oval(rect_box(376, 196, 648, 492), fill=DOG)
    canvas.oval(rect_box(376, 196, 648, 492), outline=INK, width=7 * SS)
    canvas.oval(rect_box(430, 216, 594, 300), fill=DOG_LIGHT)
    # Cream muzzle.
    canvas.oval(rect_box(436, 356, 588, 484), fill=CREAM)
    canvas.oval(rect_box(436, 356, 588, 484), outline=INK, width=5 * SS)
    # The nose, pointing at the ceiling of its own innocence.
    canvas.oval(rect_box(472, 368, 552, 424), fill=NOSE)
    canvas.oval(rect_box(488, 376, 518, 396), fill=(120, 96, 92))
    canvas.stroke(pts([(512, 424), (512, 446)]), INK, 6 * SS)
    # A flat, unbothered mouth with the tiniest smug curl at one end.
    canvas.stroke(pts([(466, 452), (512, 458), (552, 450)]), INK, 7 * SS)
    canvas.arc(rect_box(540, 430, 578, 462), 300, 60, INK, 6 * SS)
    # Raised innocent brows.
    canvas.arc(rect_box(420, 272, 492, 322), 200, 335, DOG_DARK, 10 * SS)
    canvas.arc(rect_box(532, 272, 604, 322), 205, 340, DOG_DARK, 10 * SS)
    # Eyes sliding hard sideways, away from the evidence.
    for cx in (456, 568):
        canvas.oval(rect_box(cx - 34, 306, cx + 34, 362), fill=FLUFF)
        canvas.oval(rect_box(cx - 34, 306, cx + 34, 362),
                    outline=INK, width=5 * SS)
        canvas.oval(rect_box(cx - 30, 316, cx - 2, 352), fill=INK)
        canvas.oval(rect_box(cx - 24, 320, cx - 12, 334), fill=FLUFF)
    # Blush: never done anything wrong in its life.
    canvas.oval(rect_box(398, 392, 452, 424), fill=PINK)
    canvas.oval(rect_box(572, 392, 626, 424), fill=PINK)
    # One incriminating tuft of stuffing, worn like a hat.
    puff(canvas, 572, 200, 46)
    puff(canvas, 402, 470, 30)


def draw_scatter(canvas):
    """Fluff absolutely everywhere: arms, floor, rug, mid-air."""
    # The burst seam itself: two torn fabric flaps rearing up beside the
    # dog, jagged edges and loose stitching, so the cushion's fate is
    # unmistakable even with the culprit sitting in the crater.
    left_tear = [(318, 712), (330, 566), (376, 626), (392, 552),
                 (420, 640), (404, 720)]
    right_tear = [(706, 712), (694, 566), (648, 626), (632, 552),
                  (604, 640), (620, 720)]
    for tear in (left_tear, right_tear):
        canvas.polygon(pts(tear), SOFA_DARK)
        canvas.stroke(pts(tear), INK, 7 * SS, closed=True)
    for x, y in ((356, 600), (668, 600), (398, 590), (626, 590)):
        canvas.stroke(pts([(x, y), (x + 10, y + 36), (x - 2, y + 62)]),
                      CREAM, 5 * SS)
    spots = [
        (140, 500, 46), (884, 500, 46), (238, 646, 52), (786, 646, 52),
        (180, 856, 62), (330, 902, 74), (512, 876, 66), (694, 902, 74),
        (844, 856, 62), (96, 760, 48), (928, 760, 48), (252, 792, 44),
        (772, 792, 44), (150, 350, 34), (874, 350, 34), (700, 250, 30),
        (322, 250, 30), (760, 420, 36), (264, 420, 36), (430, 930, 48),
        (600, 934, 48), (512, 800, 58), (392, 816, 52), (632, 816, 52),
    ]
    for cx, cy, r in spots:
        puff(canvas, cx, cy, r)
    # A few single feathers of stuffing still falling.
    for x, y in ((210, 180), (700, 140), (820, 260), (300, 140), (640, 330)):
        canvas.stroke(pts([(x - 16, y), (x, y + 12), (x + 16, y)]),
                      FLUFF_SHADE, 7 * SS)


def draw_speech(canvas):
    """The official statement."""
    canvas.polygon(pts([(700, 176), (636, 262), (762, 188)]), FLUFF)
    canvas.rounded(rect_box(628, 44, 986, 196), 44, FLUFF, INK, 7 * SS)
    canvas.stroke(pts([(700, 182), (644, 254)]), INK, 7 * SS)
    canvas.stroke(pts([(762, 188), (700, 182)]), INK, 7 * SS)
    draw_text(canvas, "I SAW", 807, 66, 6, INK)
    draw_text(canvas, "NOTHING.", 807, 124, 6, INK)


def shrink(pixels):
    """Average each 2x2 block down to the final 1024x1024 picture."""
    out = bytearray(1024 * 1024 * 3)
    stride = SIZE * 3
    for y in range(1024):
        top = (2 * y) * stride
        bottom = top + stride
        dest = y * 1024 * 3
        for x in range(1024):
            i = top + x * 6
            j = bottom + x * 6
            out[dest] = (pixels[i] + pixels[i + 3] +
                         pixels[j] + pixels[j + 3]) >> 2
            out[dest + 1] = (pixels[i + 1] + pixels[i + 4] +
                             pixels[j + 1] + pixels[j + 4]) >> 2
            out[dest + 2] = (pixels[i + 2] + pixels[i + 5] +
                             pixels[j + 2] + pixels[j + 5]) >> 2
            dest += 3
    return out


def encode_png(path, pixels):
    rows = b"".join(b"\x00" + bytes(pixels[y * 3072:(y + 1) * 3072])
                    for y in range(1024))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(rows, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as handle:
        handle.write(png)


def main():
    canvas = Canvas()
    draw_room(canvas)
    draw_sofa(canvas)
    draw_explosion(canvas)
    draw_dog(canvas)
    draw_scatter(canvas)
    draw_speech(canvas)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    encode_png(os.path.join(out_dir, "entry.png"), shrink(canvas.pixels))


if __name__ == "__main__":
    main()
