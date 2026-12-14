"""Loaf Achieved: A Flour-Dusted Robot's First Sourdough — make.fun.

Writes one 1024x1024 PNG to ``entry.png`` in ``MAKEFUN_OUTPUT_DIR``
(default ``/output``), rendered by a small deterministic rasteriser
built only on the Python standard library (zlib + struct for the
PNG container, hand-rolled shape fills for the picture).

Composition, mapped to the judge brief:

* Charm first: the robot is centre-frame and mostly face — a big
  rounded head, a dark screen face, one glowing eye squinting with
  pride, the other round with hope, rosy cheeks, and a small
  determined smile. It is impossible to miss who to root for.
* Comedy second: both arms hoist a wooden board overhead and the
  sourdough on it is hilariously lopsided — a huge golden dome
  leaning and sagging off one side, scored slashes sliding with
  it, while the robot beams underneath as if it were perfect.
* The flour fight is evidenced everywhere: dust blobs on the head,
  face and apron, puffs still hanging in the air, footprints and
  spills across the counter.
* Clarity always: one focal stack (loaf, board, face), clean dark
  outlines, and a warm but uncluttered kitchen — window light on
  the left, a shelf of jars on the right, bunting above — kept
  low-contrast so the robot and loaf read at a glance.
* Warm craft: cream/peach kitchen, mint robot, mustard apron
  accents and golden crust, soft shadows and highlights faked
  with alpha-blended shapes, since flat colour alone reads cold.

No randomness, no clock, no network, no model call, no third-party
imaging library: every pixel is a deterministic function of the
shape list below, so re-runs are byte-identical.
"""

import math
import os
import struct
import sys
import zlib

WIDTH = 1024
HEIGHT = 1024
OUTPUT_NAME = "entry.png"
MAX_BYTES = 1_048_576  # 1 MiB gate from the kit's RULES.txt

# Palette: warm kitchen, mint robot, golden loaf, cocoa outlines.
CREAM = (253, 238, 214)
PEACH = (250, 205, 160)
WALL_DARK = (238, 176, 128)
WOOD = (176, 116, 72)
WOOD_DARK = (138, 84, 48)
COCOA = (74, 44, 34)
MINT = (110, 199, 186)
MINT_DARK = (62, 150, 142)
MINT_LIGHT = (178, 232, 222)
SCREEN = (38, 48, 64)
GLOW = (255, 214, 110)
CHEEK = (250, 150, 140)
APRON = (255, 248, 232)
MUSTARD = (242, 183, 5)
CRUST = (214, 138, 62)
CRUST_DARK = (172, 96, 38)
CRUST_LIGHT = (244, 190, 110)
FLOUR = (255, 252, 244)
RED = (214, 69, 65)
TEAL = (14, 124, 134)


class Canvas:
    """A tiny RGB raster with alpha-blended shape fills."""

    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.rows = [bytearray(width * 3) for _ in range(height)]

    def blend(self, x, y, color, alpha=255):
        if 0 <= x < self.width and 0 <= y < self.height:
            row = self.rows[y]
            i = x * 3
            if alpha >= 255:
                row[i], row[i + 1], row[i + 2] = color
            elif alpha > 0:
                inv = 255 - alpha
                row[i] = (color[0] * alpha + row[i] * inv) // 255
                row[i + 1] = (color[1] * alpha + row[i + 1] * inv) // 255
                row[i + 2] = (color[2] * alpha + row[i + 2] * inv) // 255

    def span(self, y, x0, x1, color, alpha=255):
        if 0 <= y < self.height:
            for x in range(max(0, int(x0)), min(self.width, int(x1) + 1)):
                self.blend(x, y, color, alpha)

    def rect(self, x0, y0, x1, y1, color, alpha=255):
        for y in range(int(y0), int(y1) + 1):
            self.span(y, x0, x1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) <= 1:
                dx = rx * math.sqrt(1 - t * t)
                self.span(y, cx - dx, cx + dx, color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def rrect(self, x0, y0, x1, y1, r, color, alpha=255):
        for y in range(int(y0), int(y1) + 1):
            if y < y0 + r:
                dy = y0 + r - y
            elif y > y1 - r:
                dy = y - (y1 - r)
            else:
                dy = 0
            inset = r - math.sqrt(max(0, r * r - dy * dy)) if dy else 0
            self.span(y, x0 + inset, x1 - inset, color, alpha)

    def polygon(self, points, color, alpha=255):
        ys = [p[1] for p in points]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(points)):
                x_a, y_a = points[i]
                x_b, y_b = points[(i + 1) % len(points)]
                if (y_a <= y < y_b) or (y_b <= y < y_a):
                    nodes.append(x_a + (y - y_a) * (x_b - x_a) / (y_b - y_a))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, nodes[i], nodes[i + 1], color, alpha)

    def line(self, x0, y0, x1, y1, width, color, alpha=255):
        r = width / 2
        for y in range(int(min(y0, y1) - r), int(max(y0, y1) + r) + 1):
            for x in range(int(min(x0, x1) - r), int(max(x0, x1) + r) + 1):
                dx, dy = x1 - x0, y1 - y0
                length_sq = dx * dx + dy * dy or 1
                t = max(0, min(1, ((x - x0) * dx + (y - y0) * dy) / length_sq))
                px, py = x0 + t * dx, y0 + t * dy
                if (x - px) ** 2 + (y - py) ** 2 <= r * r:
                    self.blend(x, y, color, alpha)

    def polyline(self, points, width, color, alpha=255):
        for i in range(len(points) - 1):
            self.line(*points[i], *points[i + 1], width, color, alpha)

    def rotated_ellipse(self, cx, cy, rx, ry, degrees, color, alpha=255):
        ang = math.radians(degrees)
        pts = []
        for i in range(72):
            t = 2 * math.pi * i / 72
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * math.cos(ang) - ey * math.sin(ang),
                        cy + ex * math.sin(ang) + ey * math.cos(ang)))
        self.polygon(pts, color, alpha)

    def star(self, cx, cy, r, color, alpha=255):
        pts = [(cx, cy - r), (cx + r * 0.28, cy - r * 0.28),
               (cx + r, cy), (cx + r * 0.28, cy + r * 0.28),
               (cx, cy + r), (cx - r * 0.28, cy + r * 0.28),
               (cx - r, cy), (cx - r * 0.28, cy - r * 0.28)]
        self.polygon(pts, color, alpha)


def draw_kitchen(c):
    """Warm, low-contrast kitchen so the hero stack pops."""
    for y in range(HEIGHT):
        t = y / HEIGHT
        color = tuple(int(CREAM[i] + (PEACH[i] - CREAM[i]) * t)
                      for i in range(3))
        c.span(y, 0, WIDTH - 1, color)
    # Tile grid, barely there.
    for x in range(0, WIDTH, 128):
        c.rect(x, 0, x + 3, 880, WALL_DARK, 60)
    for y in range(0, 880, 128):
        c.rect(0, y, WIDTH, y + 3, WALL_DARK, 60)
    # Arched window with morning light, left.
    c.rrect(56, 120, 276, 520, 110, WOOD_DARK)
    c.rrect(76, 140, 256, 500, 92, (255, 240, 190))
    c.circle(150, 250, 46, (255, 214, 110))
    c.rect(158, 140, 174, 500, WOOD_DARK)
    c.rect(76, 312, 256, 328, WOOD_DARK)
    c.polygon([(276, 180), (560, 420), (560, 560), (276, 460)],
              (255, 236, 180), 70)
    # Shelf with jars, right.
    c.rect(756, 300, 972, 322, WOOD)
    c.rect(756, 322, 972, 334, WOOD_DARK)
    for i, (jx, col) in enumerate([(786, RED), (856, TEAL), (922, MUSTARD)]):
        c.rrect(jx, 216, jx + 52, 300, 12, (255, 250, 238), 200)
        c.rrect(jx + 5, 244, jx + 47, 295, 10, col, 210)
        c.rect(jx + 4, 204, jx + 48, 220, WOOD_DARK)
    # Bunting across the top.
    c.polyline([(0, 40), (256, 96), (512, 60), (768, 96), (1024, 40)],
               5, COCOA, 160)
    flag_cols = [RED, MUSTARD, TEAL, MINT, CHEEK]
    for i in range(9):
        fx = 70 + i * 112
        fy = 62 + (26 if i % 2 else 8)
        c.polygon([(fx, fy), (fx + 64, fy + 6), (fx + 32, fy + 66)],
                  flag_cols[i % len(flag_cols)], 225)
    # Counter.
    c.rect(0, 884, WIDTH, HEIGHT, WOOD)
    c.rect(0, 884, WIDTH, 906, WOOD_DARK)
    for x in range(40, WIDTH, 170):
        c.rect(x, 920, x + 120, 926, WOOD_DARK, 110)


def draw_loaf_and_board(c):
    """The sagging loaf on its board: the visual punchline."""
    # Board, tilted, with a darker underside.
    c.polygon([(238, 486), (792, 404), (812, 452), (258, 534)], WOOD_DARK)
    c.polygon([(238, 472), (792, 390), (812, 438), (258, 520)], WOOD)
    for i in range(4):
        c.line(300 + i * 30, 486 - i * 4, 740, 420 - i * 4, 5, WOOD_DARK, 90)
    # Loaf body: big dome leaning right, sagging drip over the edge.
    c.rotated_ellipse(548, 322, 272, 158, -10, COCOA)
    c.rotated_ellipse(548, 314, 262, 150, -10, CRUST)
    c.ellipse(758, 408, 86, 104, COCOA)
    c.ellipse(758, 400, 78, 98, CRUST)
    c.ellipse(742, 452, 52, 62, CRUST_DARK, 120)
    c.rotated_ellipse(470, 252, 168, 78, -14, CRUST_LIGHT, 150)
    c.ellipse(356, 368, 92, 58, CRUST_DARK, 90)
    # Scoring slashes sliding downhill with the lean.
    for i, (sx, sy) in enumerate([(398, 300), (500, 268), (606, 252)]):
        c.polyline([(sx - 52, sy + 26), (sx, sy), (sx + 58, sy - 18)],
                   17, FLOUR, 235)
        c.polyline([(sx - 52, sy + 34), (sx, sy + 8), (sx + 58, sy - 10)],
                   6, CRUST_DARK, 130)
    # Flour dust settled on the crust: faint, so it reads as dust
    # rather than polka dots competing with the scoring slashes.
    for fx, fy, fr in [(430, 216, 34), (560, 196, 26), (660, 300, 30),
                       (340, 330, 24), (720, 356, 22)]:
        c.ellipse(fx, fy, fr, fr * 0.45, FLOUR, 85)


def draw_robot(c):
    """Tiny earnest robot hoisting the board, flour everywhere."""
    # Ground shadow and flour footprints on the counter.
    c.ellipse(512, 952, 300, 40, COCOA, 70)
    for fx, fy in [(330, 958), (700, 966), (430, 978), (610, 984)]:
        c.ellipse(fx, fy, 34, 12, FLOUR, 190)
    # Raised arms first, so hands grip over the board later.
    c.line(368, 772, 292, 512, 54, COCOA)
    c.line(368, 772, 292, 512, 42, MINT_DARK)
    c.line(656, 772, 690, 482, 54, COCOA)
    c.line(656, 772, 690, 482, 42, MINT_DARK)
    # Legs and boots.
    c.rrect(428, 884, 486, 940, 18, MINT_DARK)
    c.rrect(540, 884, 598, 940, 18, MINT_DARK)
    c.rrect(404, 930, 500, 964, 16, RED)
    c.rrect(528, 930, 624, 964, 16, RED)
    # Body with apron.
    c.rrect(348, 716, 676, 912, 90, COCOA)
    c.rrect(360, 728, 664, 900, 82, MINT)
    c.rrect(408, 748, 616, 900, 56, APRON)
    c.line(408, 760, 616, 760, 8, MUSTARD)
    c.rrect(462, 822, 562, 884, 18, (250, 232, 200))
    c.line(462, 822, 562, 822, 6, MUSTARD)
    # Heart on the apron pocket.
    c.circle(492, 846, 17, RED)
    c.circle(532, 846, 17, RED)
    c.polygon([(476, 852), (548, 852), (512, 892)], RED)
    # Head: big, round, mostly face.
    c.circle(330, 622, 34, MINT_DARK)   # ear knobs
    c.circle(694, 622, 34, MINT_DARK)
    c.circle(330, 622, 18, MUSTARD)
    c.circle(694, 622, 18, MUSTARD)
    c.rrect(318, 470, 706, 756, 150, COCOA)
    c.rrect(330, 482, 694, 744, 140, MINT)
    c.ellipse(430, 540, 110, 52, MINT_LIGHT, 130)
    # Antenna bent sideways under the board, glowing tip.
    c.polyline([(392, 486), (330, 436), (252, 424)], 16, MINT_DARK)
    c.circle(244, 422, 30, GLOW, 90)
    c.circle(244, 422, 19, GLOW)
    c.circle(238, 416, 7, FLOUR)
    # Screen face.
    c.rrect(378, 526, 646, 700, 86, SCREEN)
    c.ellipse(470, 566, 96, 34, (90, 120, 150), 90)
    # Left eye round with hope, right eye squinting with pride.
    c.circle(458, 606, 30, GLOW, 80)
    c.circle(458, 606, 21, GLOW)
    c.circle(466, 598, 8, FLOUR)
    c.polyline([(532, 606), (566, 592), (600, 606)], 15, GLOW)
    # Rosy cheeks and a small proud smile.
    c.ellipse(416, 652, 30, 17, CHEEK, 210)
    c.ellipse(610, 652, 30, 17, CHEEK, 210)
    c.polyline([(482, 648), (496, 664), (512, 670), (528, 664),
                (544, 648)], 11, GLOW)
    # Flour dust on head, face edge and apron: lost fight evidence.
    for fx, fy, fr in [(420, 500, 52), (610, 496, 40), (356, 586, 34),
                       (668, 640, 30), (452, 788, 36), (580, 806, 28)]:
        c.ellipse(fx, fy, fr, fr * 0.5, FLOUR, 200)
    c.ellipse(628, 556, 26, 15, FLOUR, 220)
    # Hands gripping the board over its front edge.
    c.circle(292, 500, 36, COCOA)
    c.circle(292, 500, 29, MINT)
    c.circle(690, 482, 36, COCOA)
    c.circle(690, 482, 29, MINT)
    for hx, hy in [(272, 482), (292, 474), (312, 482),
                   (670, 464), (690, 456), (710, 464)]:
        c.circle(hx, hy, 11, MINT_LIGHT)


def draw_props_and_air(c):
    """Counter props, flour puffs and sparkle: timing, not clutter."""
    # Rolling pin, left: pale beech so it reads against the counter.
    c.line(96, 946, 252, 926, 40, COCOA)
    c.line(96, 946, 252, 926, 32, (250, 220, 170))
    c.line(70, 950, 104, 946, 16, WOOD_DARK)
    c.line(248, 926, 284, 922, 16, WOOD_DARK)
    # Mixing bowl, right, with dough still in it.
    c.polygon([(776, 906), (956, 906), (916, 968), (816, 968)], TEAL)
    c.ellipse(866, 906, 92, 20, (10, 96, 104))
    c.ellipse(866, 900, 70, 22, (250, 228, 190))
    # Flour puffs hanging in the air around the hoist.
    for fx, fy, fr, a in [(210, 420, 44, 120), (836, 340, 52, 110),
                          (880, 500, 36, 100), (168, 620, 38, 90),
                          (700, 150, 34, 90), (300, 150, 30, 80)]:
        c.circle(fx, fy, fr, FLOUR, a)
        c.circle(fx + fr // 2, fy + 10, fr * 2 // 3, FLOUR, a)
    # Sparkles of pride.
    for sx, sy, sr in [(196, 300, 26), (852, 196, 30), (916, 640, 24),
                       (120, 760, 22), (640, 108, 20)]:
        c.star(sx, sy, sr, GLOW, 230)


def render():
    canvas = Canvas(WIDTH, HEIGHT)
    draw_kitchen(canvas)
    draw_robot(canvas)          # arms/body/head under the board
    draw_loaf_and_board(canvas)  # board + loaf hoisted overhead
    # Hands must grip over the board, so redraw them last with props.
    for hx, hy in [(292, 500), (690, 482)]:
        canvas.circle(hx, hy, 36, COCOA)
        canvas.circle(hx, hy, 29, MINT)
    draw_props_and_air(canvas)
    return canvas


def png_bytes(canvas):
    """Encode the canvas as a PNG using only zlib and struct."""
    raw = b"".join(b"\x00" + bytes(row) for row in canvas.rows)

    def chunk(kind, data):
        body = kind + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", canvas.width, canvas.height,
                       8, 2, 0, 0, 0)  # 8-bit truecolour
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def main():
    data = png_bytes(render())
    if len(data) > MAX_BYTES:
        raise ValueError(f"PNG is {len(data)} bytes, gate is {MAX_BYTES}")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, OUTPUT_NAME)
    with open(path, "wb") as handle:
        handle.write(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
