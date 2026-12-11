"""One Image: The Fridge at 3 A.M.

A program that draws, pixel by pixel with the Python standard library
only, one picture: the inside of a fridge at 3 a.m., where the food is
living its secret night life.

The joke, readable in two seconds at thumbnail size: the pickles are
playing poker. Three pickles sit around a jar lid used as a poker table,
cards and chips in the middle, one of them in sunglasses; a fourth pickle
leans over the near edge. Behind them a milk carton stands guard with a
little flashlight, and up on the top shelf a slice of cake with a big
bite taken out of it pretends it was never touched. A warm fridge bulb
glows against the dark blue night.

The image is rendered into an in-memory RGB canvas with small scanline
drawing helpers (rectangles, ellipses, polygons, glows) and written out
as a plain PNG by hand: PNG signature, IHDR, zlib-compressed IDAT with
one unfiltered scanline per row, IEND. No third-party libraries, no
network, no external assets -- every pixel is computed here.
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024
OUT = "/output/entry.png"


# ---------------------------------------------------------------------------
# Colour helpers
# ---------------------------------------------------------------------------

def hx(code):
    """'#rrggbb' -> (r, g, b) tuple."""
    code = code.lstrip("#")
    return (int(code[0:2], 16), int(code[2:4], 16), int(code[4:6], 16))


def mix(c1, c2, t):
    """Linear blend of two colours; t=0 gives c1, t=1 gives c2."""
    return (
        round(c1[0] + (c2[0] - c1[0]) * t),
        round(c1[1] + (c2[1] - c1[1]) * t),
        round(c1[2] + (c2[2] - c1[2]) * t),
    )


def shade(c, f):
    """Scale a colour toward black (f<1) or white (f>1, capped)."""
    if f <= 1.0:
        return (round(c[0] * f), round(c[1] * f), round(c[2] * f))
    return (
        min(255, round(c[0] + (255 - c[0]) * (f - 1.0))),
        min(255, round(c[1] + (255 - c[1]) * (f - 1.0))),
        min(255, round(c[2] + (255 - c[2]) * (f - 1.0))),
    )


# ---------------------------------------------------------------------------
# Canvas: a list of bytearray rows, drawn with scanline fills
# ---------------------------------------------------------------------------

class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.rows = [bytearray(w * 3) for _ in range(h)]

    def _seg(self, y, x0, x1, c):
        """Fill one horizontal run of row y with colour c."""
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w, int(x1))
        if x1 <= x0:
            return
        row = self.rows[y]
        row[x0 * 3:x1 * 3] = bytes(c) * (x1 - x0)

    def rect(self, x0, y0, x1, y1, c):
        for y in range(max(0, y0), min(self.h, y1)):
            self._seg(y, x0, x1, c)

    def vgrad(self, stops):
        """Vertical gradient; stops is a list of (y, colour) pairs."""
        for i in range(len(stops) - 1):
            y0, c0 = stops[i]
            y1, c1 = stops[i + 1]
            span = max(1, y1 - y0)
            for y in range(max(0, y0), min(self.h, y1)):
                t = (y - y0) / span
                self._seg(y, 0, self.w, mix(c0, c1, t))

    def vgrad_color(self, stops, y):
        """Colour of the vertical gradient at row y (for light blending)."""
        for i in range(len(stops) - 1):
            y0, c0 = stops[i]
            y1, c1 = stops[i + 1]
            if y0 <= y <= y1:
                return mix(c0, c1, (y - y0) / max(1, y1 - y0))
        return stops[-1][1]

    def _ellipse(self, cx, cy, rx, ry, c):
        for y in range(max(0, cy - ry), min(self.h, cy + ry + 1)):
            dy = (y - cy) / ry
            if abs(dy) > 1.0:
                continue
            dx = rx * math.sqrt(1.0 - dy * dy)
            self._seg(y, round(cx - dx), round(cx + dx) + 1, c)

    def ellipse(self, cx, cy, rx, ry, c, edge=None):
        """Filled ellipse; edge (optional) softens the rim by one pass."""
        if edge is not None:
            self._ellipse(cx, cy, rx + 2, ry + 2, edge)
        self._ellipse(cx, cy, rx, ry, c)

    def circle(self, cx, cy, r, c, edge=None):
        self.ellipse(cx, cy, r, r, c, edge=edge)

    def poly(self, pts, c):
        """Scanline-filled polygon (list of (x, y) points)."""
        n = len(pts)
        rows = {}
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            if y0 == y1:
                continue
            if y0 > y1:
                x0, y0, x1, y1 = x1, y1, x0, y0
            for y in range(max(0, int(y0)), min(self.h, int(y1) + 1)):
                t = (y + 0.5 - y0) / (y1 - y0)
                x = x0 + (x1 - x0) * t
                rows.setdefault(y, []).append(x)
        for y, xs in rows.items():
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._seg(y, round(xs[i]), round(xs[i + 1]) + 1, c)

    def poly_alpha(self, pts, c, alpha, bgfn):
        """Polygon blended over the background colour bgfn(y) at row y."""
        n = len(pts)
        rows = {}
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            if y0 == y1:
                continue
            if y0 > y1:
                x0, y0, x1, y1 = x1, y1, x0, y0
            for y in range(max(0, int(y0)), min(self.h, int(y1) + 1)):
                t = (y + 0.5 - y0) / (y1 - y0)
                x = x0 + (x1 - x0) * t
                rows.setdefault(y, []).append(x)
        for y, xs in rows.items():
            xs.sort()
            col = mix(bgfn(y), c, alpha)
            for i in range(0, len(xs) - 1, 2):
                self._seg(y, round(xs[i]), round(xs[i + 1]) + 1, col)

    def line(self, x0, y0, x1, y1, w, c):
        """Thick line drawn as a thin polygon."""
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * w / 2.0, dx / length * w / 2.0
        self.poly(
            [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
             (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], c)

    def rrect(self, x0, y0, x1, y1, r, c):
        """Filled rounded rectangle."""
        self.rect(x0 + r, y0, x1 - r, y1, c)
        self.rect(x0, y0 + r, x1, y1 - r, c)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self._ellipse(cx, cy, r, r, c)

    def glow(self, cx, cy, rx, ry, c_in, c_out, steps=26):
        """Soft radial glow: concentric ellipses, bright core to faint rim."""
        for i in range(steps, 0, -1):
            t = i / steps
            col = mix(c_out, c_in, 1.0 - t)
            self._ellipse(cx, cy, int(rx * t), int(ry * t), col)

    def smile(self, cx, cy, w, h, c, body):
        """A crescent smile: dark ellipse, top covered back with body."""
        self._ellipse(cx, cy, w, h, c)
        self._ellipse(cx, cy - int(h * 0.6), w, h, body)


# ---------------------------------------------------------------------------
# PNG writer (hand-rolled: signature, IHDR, zlib IDAT, IEND)
# ---------------------------------------------------------------------------

def _png_chunk(kind, data):
    out = struct.pack(">I", len(data)) + kind + data
    out += struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return out


def write_png(cv, path):
    raw = bytearray()
    for row in cv.rows:
        raw.append(0)  # filter type 0: none
        raw += row
    png = b"\x89PNG\r\n\x1a\n"
    png += _png_chunk(b"IHDR",
                      struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0))
    png += _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += _png_chunk(b"IEND", b"")
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------

WALL = [(0, hx("#0d1728")), (140, hx("#1e3049")), (560, hx("#16273e")),
        (1024, hx("#070e1a"))]
WALL_DARK = hx("#0b1424")
WALL_EDGE = hx("#2d405f")
SHELF_TOP = hx("#4d6188")
SHELF_FACE = hx("#1a2942")
SHELF_SHADOW = hx("#0a1220")
BULB_CORE = hx("#fff6d8")
BULB_HALO = hx("#ffd98a")
LIGHT_WARM = hx("#ffcf7d")
PICKLE = hx("#5fa846")
PICKLE_DARK = hx("#3f7d33")
PICKLE_LIGHT = hx("#8fd07a")
PICKLE_EDGE = hx("#2c4a26")
CARTON = hx("#eef3f1")
CARTON_SHADE = hx("#c3d2cd")
CARTON_RED = hx("#d23c2e")
FELT = hx("#1e4d2c")
FELT_LIT = hx("#2c5f38")
RIM = hx("#c9d1d9")
RIM_LIT = hx("#e8edf2")
CARD = hx("#f8f6f0")
CARD_RED = hx("#d23c2e")
CAKE_PINK = hx("#f2a7c3")
CAKE_CREAM = hx("#f7ead0")
CAKE_CHOC = hx("#6b4226")
PLATE = hx("#e9edf2")


# ---------------------------------------------------------------------------
# The room: fridge interior, shelves, bulb, light
# ---------------------------------------------------------------------------

def draw_room(cv):
    # Back wall: deep blue at the top and bottom, a little lighter where
    # the bulb will shine, so the night still reads as night.
    cv.vgrad(WALL)
    # Side walls, darker, with a thin lit edge where they meet the back.
    cv.rect(0, 0, 44, H, WALL_DARK)
    cv.rect(980, 0, W, H, WALL_DARK)
    cv.rect(44, 0, 47, H, WALL_EDGE)
    cv.rect(977, 0, 980, H, WALL_EDGE)
    # Ceiling strip.
    cv.rect(0, 0, W, 34, hx("#22344f"))
    cv.rect(0, 34, W, 37, hx("#182842"))


def draw_shelf(cv, y):
    """One glass-and-metal shelf board spanning the fridge."""
    cv.rect(0, y, W, y + 3, SHELF_TOP)
    cv.rect(0, y + 3, W, y + 13, SHELF_FACE)
    cv.rect(0, y + 13, W, y + 15, SHELF_SHADOW)


def draw_bulb(cv):
    # Warm halo spilling down the back wall, then the fixture and bulb.
    # The halo fades out to the wall colour at this height, so no ring
    # shows against the back wall.
    cv.glow(512, 92, 240, 240, hx("#fff3c4"), hx("#182c46"), steps=90)
    cv.rect(490, 34, 534, 56, hx("#33415e"))
    cv.rect(498, 56, 526, 64, hx("#22304a"))
    cv.circle(512, 92, 32, BULB_CORE, edge=BULB_HALO)
    cv.circle(512, 92, 20, hx("#fffbe8"))
    # Little screw base of the bulb.
    cv.rect(504, 58, 520, 66, hx("#8b95a1"))


def draw_light_cone(cv):
    """Warm cone of bulb light falling onto the poker table.

    Drawn before the bulb glow, in several nested passes with tiny
    alphas so the light feathers out instead of reading as a solid
    wedge: the brightest pass is the narrowest, the faintest the widest.
    """
    bgfn = lambda y: cv.vgrad_color(WALL, y)
    passes = [
        (0.020, 470, 554, 830, 194),
        (0.025, 482, 542, 780, 244),
        (0.030, 492, 532, 720, 304),
        (0.035, 500, 524, 660, 364),
    ]
    for alpha, tx0, tx1, bx, by in passes:
        cv.poly_alpha([(tx0, 108), (tx1, 108), (512 + bx, by),
                       (512 - bx, by)], hx("#ffc46a"), alpha, bgfn)


def draw_clock(cv):
    """A small round wall clock showing three o'clock."""
    cx, cy = 112, 116
    cv.circle(cx, cy, 34, hx("#22314a"))
    cv.circle(cx, cy, 29, hx("#f2f4f6"))
    for dx, dy in ((0, -22), (22, 0), (0, 22), (-22, 0)):
        cv.circle(cx + dx, cy + dy, 2, hx("#33415e"))
    # Hour hand points at 3, minute hand at 12.
    cv.line(cx, cy, cx + 17, cy, 4, hx("#1c2733"))
    cv.line(cx, cy, cx, cy - 20, 4, hx("#1c2733"))
    cv.circle(cx, cy, 3, hx("#1c2733"))


# ---------------------------------------------------------------------------
# Top shelf: the open pickle jar and the bitten cake
# ---------------------------------------------------------------------------

def draw_pickle_jar(cv):
    """An open glass jar the pickles escaped from, lid leaning beside it."""
    x0, y0, x1, y1 = 120, 208, 266, 330
    # Glass body, brine, and three pickles still inside.
    cv.rrect(x0, y0, x1, y1, 16, hx("#5f8296"))
    cv.rect(x0 + 8, y0 + 46, x1 - 8, y1 - 8, hx("#7ba08f"))
    for px in (152, 192, 232):
        cv.ellipse(px, 272, 17, 46, PICKLE_DARK, edge=PICKLE)
        cv.ellipse(px - 4, 258, 6, 22, PICKLE_LIGHT)
    # Rim and glass highlight.
    cv.ellipse(193, y0 + 2, 73, 10, hx("#49697c"))
    cv.rect(x0 + 12, y0 + 14, x0 + 20, y1 - 14, hx("#a8c6d4"))
    cv.rect(x1 - 20, y0 + 14, x1 - 12, y1 - 14, hx("#42606f"))
    # The lid, leaning against the jar.
    cv.poly([(282, 296), (330, 282), (336, 304), (288, 318)], RIM)
    cv.poly([(288, 304), (330, 292), (333, 300), (291, 312)],
            hx("#9aa4ae"))


def draw_cake(cv):
    """A slice of cake on a plate, with a big bite taken out of it.

    The bite is carved from the front corner with the wall colour behind
    it, and a few crumbs sit on the plate -- the cake pretends it was
    never touched, and nobody believes it.
    """
    cx, plate_y = 800, 330
    wall_at = lambda y: cv.vgrad_color(WALL, y)
    # Plate.
    cv.ellipse(cx, plate_y, 118, 20, PLATE, edge=hx("#c3ccd6"))
    cv.ellipse(cx, plate_y - 2, 100, 15, hx("#d5dbe2"))
    # The slice: chocolate base, cream middle, pink frosting on top.
    cv.poly([(722, 330), (880, 330), (880, 292), (736, 278)], CAKE_CHOC)
    cv.poly([(736, 278), (880, 292), (880, 262), (748, 250)], CAKE_CREAM)
    cv.poly([(748, 250), (880, 262), (880, 238), (762, 222)], CAKE_PINK)
    # Frosting drips along the top edge and a cherry on top.
    for dx in (770, 800, 830, 860):
        cv.circle(dx, 240, 7, CAKE_PINK)
    cv.circle(806, 214, 11, CARTON_RED, edge=hx("#8f1f16"))
    cv.circle(802, 210, 3, hx("#ff8a7a"))
    # The bite: two small scoops out of the cake's right edge only, so the
    # silhouette itself is notched -- a bite, not something on the plate.
    cv.circle(880, 292, 16, wall_at(292))
    cv.circle(874, 312, 9, wall_at(312))
    # Crumbs the cake left behind on the plate.
    for dx, dy, r in ((838, 326, 3), (848, 330, 2), (826, 330, 2),
                      (856, 324, 2)):
        cv.circle(dx, dy, r, CAKE_CHOC)


# ---------------------------------------------------------------------------
# The milk carton standing guard
# ---------------------------------------------------------------------------

def draw_milk_carton(cv):
    """A milk carton on guard duty, flashlight trained on the poker game."""
    x0, y0, x1, y1 = 112, 600, 208, 860
    cx = (x0 + x1) // 2
    # Gable top with a red band, then the body.
    cv.poly([(x0, y0 + 58), (x1, y0 + 58), (cx, y0)], CARTON)
    cv.poly([(x0, y0 + 58), (x1, y0 + 58), (x1, y0 + 40), (x0, y0 + 40)],
            CARTON_RED)
    cv.rect(cx - 14, y0 - 6, cx + 14, y0 + 4, hx("#c3d2cd"))
    cv.rrect(x0, y0 + 58, x1, y1, 10, CARTON)
    cv.rect(x1 - 18, y0 + 58, x1 - 8, y1 - 8, CARTON_SHADE)
    # A plain red oval label (no words, just a label) and a blue stripe.
    cv.ellipse(cx, y0 + 150, 26, 18, CARTON_RED)
    cv.rect(x0 + 10, y0 + 196, x1 - 10, y0 + 204, hx("#2e6fd2"))
    # Serious guard face: dot eyes, flat mouth.
    for ex in (cx - 20, cx + 20):
        cv.circle(ex, y0 + 96, 5, hx("#1c2733"))
    cv.line(cx - 14, y0 + 120, cx + 14, y0 + 120, 4, hx("#1c2733"))
    # Arm holding the flashlight, aimed at the table.
    cv.line(x1 - 6, y0 + 128, x1 + 30, y0 + 96, 13, CARTON)
    cv.poly([(x1 + 22, y0 + 84), (x1 + 52, y0 + 66), (x1 + 60, y0 + 82),
             (x1 + 30, y0 + 100)], hx("#3a4550"))
    cv.circle(x1 + 56, y0 + 74, 9, hx("#ffe9a8"), edge=hx("#3a4550"))
    # The flashlight beam, warm and a little wobbly, onto the table.
    bgfn = lambda y: cv.vgrad_color(WALL, y)
    cv.poly_alpha([(x1 + 56, y0 + 66), (x1 + 62, y0 + 84),
                   (468, 812), (392, 824)], hx("#ffe9a8"), 0.36, bgfn)
    cv.poly_alpha([(x1 + 58, y0 + 70), (x1 + 60, y0 + 80),
                   (448, 806), (408, 816)], hx("#fff3c4"), 0.50, bgfn)


# ---------------------------------------------------------------------------
# The pickles and their poker game
# ---------------------------------------------------------------------------

def draw_pickle(cv, cx, top, h, w, shades=False, look=0):
    """One pickle: capsule body, bumps, stripes, a face.

    look shifts the pupils sideways so the pickle watches the table.
    """
    cy = top + h // 2
    rx, ry = w // 2, h // 2
    # Body with a soft rim against the dark wall.
    cv.ellipse(cx, cy, rx, ry, PICKLE, edge=PICKLE_EDGE)
    # Darker lengthwise stripes.
    for sx in (cx - rx // 2, cx + rx // 2):
        cv.ellipse(sx, cy, 5, ry - 14, PICKLE_DARK)
    # Bumps along both sides.
    for i in range(5):
        by = top + 22 + i * (h - 44) // 4
        cv.circle(cx - rx + 2, by, 5, PICKLE_DARK)
        cv.circle(cx + rx - 2, by, 5, PICKLE_DARK)
    # A pale crescent highlight on the upper left.
    cv.ellipse(cx - 12, cy - 38, 13, 36, PICKLE_LIGHT)
    cv.ellipse(cx - 8, cy - 36, 13, 36, PICKLE)
    # Stem nub.
    cv.rect(cx - 4, top - 7, cx + 4, top + 2, hx("#4a3520"))
    # Face.
    fy = cy - ry // 3
    if shades:
        # Black sunglasses and a smug little smirk.
        for sx in (cx - 33, cx + 5):
            cv.rrect(sx, fy - 11, sx + 28, fy + 9, 6, hx("#14181d"))
        cv.line(cx - 5, fy - 2, cx + 5, fy - 2, 4, hx("#14181d"))
        cv.circle(cx - 26, fy - 7, 2, hx("#e8edf2"))
        cv.circle(cx + 12, fy - 7, 2, hx("#e8edf2"))
        cv.smile(cx + 6, fy + 30, 15, 8, hx("#1d3a1a"), PICKLE)
    else:
        for ex in (cx - 21, cx + 21):
            cv.circle(ex, fy, 10, hx("#f8f6f0"))
            cv.circle(ex + look, fy + 1, 5, hx("#14181d"))
            cv.circle(ex + look - 2, fy - 2, 2, hx("#ffffff"))
        cv.smile(cx, fy + 30, 16, 9, hx("#1d3a1a"), PICKLE)


def draw_table(cv):
    """The poker table: a jar lid, silver rim, green felt centre."""
    cx, cy, rx, ry = 512, 800, 235, 60
    cv.ellipse(cx, cy, rx, ry, RIM, edge=hx("#8b95a1"))
    cv.ellipse(cx, cy - 2, rx - 12, ry - 7, RIM_LIT)
    cv.ellipse(cx, cy, rx - 30, ry - 12, FELT)
    # A warm pool of bulb light in the middle of the felt.
    cv.ellipse(cx, cy, 130, 30, FELT_LIT)
    # Lid ridges: short radial ticks around the rim.
    for i in range(16):
        a = math.pi * i / 8.0
        x0 = cx + math.cos(a) * (rx - 28)
        y0 = cy + math.sin(a) * (ry - 11)
        x1 = cx + math.cos(a) * (rx - 4)
        y1 = cy + math.sin(a) * (ry - 2)
        cv.line(int(x0), int(y0), int(x1), int(y1), 3, hx("#9aa4ae"))


def _rotated_rect(cv, cx, cy, w, h, ang_deg, c):
    a = math.radians(ang_deg)
    ca, sa = math.cos(a), math.sin(a)
    pts = []
    for sx, sy in ((-w / 2, -h / 2), (w / 2, -h / 2),
                   (w / 2, h / 2), (-w / 2, h / 2)):
        pts.append((cx + sx * ca - sy * sa, cy + sx * sa + sy * ca))
    cv.poly(pts, c)
    return pts


def draw_card(cv, cx, cy, ang, face_up=True):
    """One playing card; face-up cards show a red diamond pip."""
    _rotated_rect(cv, cx, cy, 36, 50, ang, CARD)
    if face_up:
        a = math.radians(ang)
        px, py = cx, cy
        d = 11
        cv.poly([(px, py - d), (px + d, py), (px, py + d), (px - d, py)],
                CARD_RED)
        cv.circle(cx - 12, cy - 18, 3, CARD_RED)


def draw_chip_stack(cv, cx, cy, colours):
    """A stack of poker chips, bottom disc first."""
    for i, col in enumerate(colours):
        y = cy - i * 9
        cv.ellipse(cx, y, 26, 8, col)
        cv.ellipse(cx, y, 15, 4, shade(col, 0.7))


def draw_poker_game(cv):
    """Arms, cards and chips on the table, then the front pickle."""
    # Back pickle's arms resting on the table edge.
    cv.line(472, 758, 442, 792, 16, PICKLE)
    cv.line(552, 758, 582, 792, 16, PICKLE)
    # Left pickle's arm reaching in with its cards.
    cv.line(296, 742, 322, 768, 15, PICKLE)
    # Face-up cards and the pot in the middle of the table.
    draw_card(cv, 398, 778, -14)
    draw_card(cv, 436, 786, 10)
    draw_chip_stack(cv, 636, 792,
                    [hx("#d23c2e"), hx("#f2ead8"), hx("#2e6fd2"),
                     hx("#d23c2e"), hx("#f2ead8")])
    draw_chip_stack(cv, 356, 800,
                    [hx("#2e6fd2"), hx("#d23c2e"), hx("#f2ead8")])
    # Loose chips scattered on the felt.
    for cx, cy, col in ((700, 818, hx("#d23c2e")), (300, 812, hx("#f2ead8")),
                        (668, 826, hx("#2e6fd2"))):
        cv.ellipse(cx, cy, 20, 6, col)
        cv.ellipse(cx, cy, 11, 3, shade(col, 0.7))
    # The two cards the left pickle is holding, fanned.
    _rotated_rect(cv, 330, 748, 34, 48, -18, CARD)
    _rotated_rect(cv, 344, 742, 34, 48, 8, CARD)
    cv.circle(338, 736, 3, CARD_RED)
    # Fourth pickle leaning over the near edge, grinning at us. It starts
    # below the back pickle's chin, so the two stay separate pickles.
    draw_pickle(cv, 512, 745, 115, 110, look=0)


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------

def draw_floor(cv):
    """Dark shapes on the fridge floor below the poker shelf."""
    cv.rrect(96, 928, 150, H, 12, hx("#0c1626"))
    cv.rect(112, 906, 134, 932, hx("#0c1626"))
    cv.rrect(884, 950, 952, H, 10, hx("#0c1626"))
    cv.ellipse(918, 950, 34, 8, hx("#101d31"))


def draw_scene(cv):
    draw_room(cv)
    draw_light_cone(cv)
    draw_bulb(cv)
    # Top shelf and what lives on it.
    draw_shelf(cv, 330)
    draw_clock(cv)
    draw_pickle_jar(cv)
    draw_cake(cv)
    # Middle shelf: the guard, the players, the game.
    draw_shelf(cv, 860)
    draw_milk_carton(cv)
    draw_pickle(cv, 512, 650, 210, 100, look=2)
    draw_pickle(cv, 285, 650, 210, 96, look=6)
    draw_pickle(cv, 739, 650, 210, 96, shades=True)
    draw_table(cv)
    draw_poker_game(cv)
    draw_floor(cv)


def main():
    cv = Canvas(W, H)
    draw_scene(cv)
    write_png(cv, OUT)
    print("wrote " + OUT)


if __name__ == "__main__":
    main()
