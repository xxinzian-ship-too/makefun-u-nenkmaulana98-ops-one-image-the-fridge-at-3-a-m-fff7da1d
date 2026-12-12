#!/usr/bin/env python3
# Fridge at 3 a.m.: one 1024x1024 PNG, standard library only.
"""One Image: The Fridge at 3 A.M.

Draws ONE 1024x1024 PNG with nothing but the Python standard library
(a hand-rolled rasteriser + PNG encoder via zlib/struct) and writes it to
entry.png inside $MAKEFUN_OUTPUT_DIR (default /output).

The joke, readable at thumbnail size: at 3 a.m. the milk carton is on
night-guard duty. Its flashlight beam has just caught the cake — slice
already missing, cherry on its head, tiptoeing away on little legs —
frozen mid-escape while the leftovers' dance party stops dead behind it.
"""
import math
import os
import struct
import sys
import zlib
from pathlib import Path

W = H = 1024
SS = 2                      # supersample factor, box-downsampled at the end
CW, CH = W * SS, H * SS

# Palette: deep-night fridge blues against one warm flashlight beam.
NIGHT   = (13, 20, 44)
WALL    = (38, 54, 92)
WALL_D  = (27, 40, 72)
SHELF   = (120, 150, 190)
SHELF_D = (84, 112, 152)
BEAM    = (255, 214, 110)
CREAM   = (250, 246, 235)
INK     = (22, 26, 40)
RED     = (214, 48, 64)
PINK    = (248, 168, 188)
CHOCO   = (110, 66, 44)
GREEN   = (86, 168, 92)
ORANGE  = (242, 140, 40)
YELLOW  = (250, 200, 60)
PURPLE  = (140, 110, 210)
TEAL    = (70, 180, 190)


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    def _set(self, x, y, color, alpha=1.0):
        if 0 <= x < CW and 0 <= y < CH:
            i = (y * CW + x) * 3
            if alpha >= 1.0:
                self.px[i:i + 3] = bytes(color)
            else:
                for k in range(3):
                    self.px[i + k] = int(self.px[i + k] * (1 - alpha) + color[k] * alpha)

    def fill(self, color):
        self.px[:] = bytes(color) * (CW * CH)

    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        for y in range(int(y0 * SS), int(y1 * SS)):
            for x in range(int(x0 * SS), int(x1 * SS)):
                self._set(x, y, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        for y in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            for x in range(int((cx - rx) * SS), int((cx + rx) * SS) + 1):
                if ((x / SS - cx) / rx) ** 2 + ((y / SS - cy) / ry) ** 2 <= 1.0:
                    self._set(x, y, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def polygon(self, pts, color, alpha=1.0):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            nodes = []
            for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) / (y1 - y0) * (x1 - x0))
            nodes.sort()
            for a, b in zip(nodes[::2], nodes[1::2]):
                for x in range(int(a * SS), int(b * SS) + 1):
                    self._set(x, yy, color, alpha)

    def line(self, x0, y0, x1, y1, width, color, alpha=1.0):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) * SS))
        for s in range(steps + 1):
            t = s / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, width / 2, color, alpha)

    def ring(self, cx, cy, r, width, color, alpha=1.0):
        for y in range(int((cy - r - width) * SS), int((cy + r + width) * SS) + 1):
            for x in range(int((cx - r - width) * SS), int((cx + r + width) * SS) + 1):
                d = math.hypot(x / SS - cx, y / SS - cy)
                if abs(d - r) <= width / 2:
                    self._set(x, y, color, alpha)

    def downsample(self):
        out = bytearray(W * H * 3)
        for y in range(H):
            for x in range(W):
                i = (y * W + x) * 3
                for k in range(3):
                    total = 0
                    for dy in range(SS):
                        base = ((y * SS + dy) * CW + x * SS) * 3 + k
                        total += self.px[base] + self.px[base + 3]
                    out[i + k] = total // (SS * SS)
        return bytes(out)


def eyes(c, cx, cy, gap, r, look_dx, look_dy=0, wide=1.0):
    for s in (-1, 1):
        ex = cx + s * gap
        c.ellipse(ex, cy, r, r * wide, CREAM)
        c.circle(ex + look_dx, cy + look_dy, r * 0.45, INK)
        c.circle(ex + look_dx + r * 0.15, cy + look_dy - r * 0.15, r * 0.14, CREAM)


def mouth_o(c, cx, cy, r):
    c.ellipse(cx, cy, r * 0.75, r, INK)
    c.ellipse(cx, cy + r * 0.35, r * 0.45, r * 0.4, RED)


# Tiny 5x7 bitmap font, only the glyphs the one speech bubble needs.
FONT = {
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    " ": ["00000"] * 7,
}


def text(c, x, y, s, scale, color):
    for ch in s:
        glyph = FONT[ch]
        for row, bits in enumerate(glyph):
            for col, bit in enumerate(bits):
                if bit == "1":
                    c.rect(x + col * scale, y + row * scale,
                           x + (col + 1) * scale, y + (row + 1) * scale, color)
        x += 6 * scale


def draw(c: Canvas):
    c.fill(NIGHT)
    # Fridge interior: walls, a cold glow at the top, three shelves.
    c.rect(48, 40, 976, 984, WALL)
    c.rect(48, 40, 976, 150, WALL_D)
    c.ellipse(512, 70, 330, 90, TEAL, alpha=0.18)
    c.rect(430, 52, 594, 78, CREAM)                    # fridge light
    c.ellipse(512, 65, 150, 60, BEAM, alpha=0.35)
    for shelf_y in (330, 640, 880):
        c.rect(64, shelf_y, 960, shelf_y + 18, SHELF)
        c.rect(64, shelf_y + 18, 960, shelf_y + 26, SHELF_D)
    c.rect(48, 40, 976, 984, INK, alpha=0.0)           # (frame drawn last)

    # Wall clock on the back wall: hands at 3:00.
    c.circle(880, 185, 52, CREAM)
    c.ring(880, 185, 52, 8, INK)
    c.line(880, 185, 880, 148, 9, INK)                 # minute hand up
    c.line(880, 185, 914, 185, 11, INK)                # hour hand on 3
    c.circle(880, 185, 7, RED)

    # ---- Top shelf: sleepy jars, one snoring "Z" bubbles ----
    for jx, body, lid in ((445, TEAL, INK), (562, GREEN, RED)):
        c.rect(jx, 238, jx + 86, 330, body)
        c.rect(jx - 4, 220, jx + 90, 242, lid)
        c.line(jx + 22, 292, jx + 38, 292, 6, INK)     # closed eyes
        c.line(jx + 50, 292, jx + 66, 292, 6, INK)
    for zx, zy, s in ((668, 262, 6), (694, 230, 8), (728, 192, 11)):
        text(c, zx, zy, "Z", s, CREAM)

    # A wedge of cheese on the top shelf, wide awake, watching.
    c.polygon([(726, 330), (852, 330), (852, 258)], YELLOW)
    c.circle(772, 318, 9, ORANGE)
    eyes(c, 812, 292, 16, 12, -5, 3)

    # ---- Middle shelf: the dance party, frozen ----
    # Pickle jar doing a kick, arms up.
    c.rect(618, 470, 716, 640, (52, 110, 70))
    c.rect(612, 448, 722, 474, RED)
    for px in (642, 672, 698):
        c.ellipse(px, 565, 13, 58, GREEN)
    eyes(c, 667, 522, 20, 15, -7)
    mouth_o(c, 667, 556, 11)
    c.line(620, 520, 566, 452, 13, GREEN)              # arm up
    c.line(714, 520, 762, 458, 13, GREEN)              # arm up
    c.line(648, 640, 632, 688, 13, GREEN)              # leg down
    c.line(690, 640, 742, 672, 13, GREEN)              # leg kicked out

    # Leftover tub with a party hat, mid-boogie.
    c.polygon([(782, 540), (926, 540), (906, 640), (802, 640)], TEAL)
    c.rect(774, 516, 934, 544, CREAM)
    c.polygon([(820, 516), (888, 516), (854, 430)], PINK)   # party hat
    c.circle(854, 428, 15, YELLOW)
    eyes(c, 854, 578, 22, 16, -8)
    mouth_o(c, 854, 612, 12)
    c.line(790, 580, 736, 624, 13, TEAL)
    c.line(918, 580, 962, 516, 13, TEAL)
    # Music notes hanging in the air where the song stopped.
    for nx, ny in ((580, 392), (800, 372), (922, 428)):
        c.ellipse(nx, ny, 17, 12, CREAM)
        c.line(nx + 15, ny - 2, nx + 15, ny - 52, 7, CREAM)
        c.polygon([(nx + 15, ny - 52), (nx + 42, ny - 40), (nx + 15, ny - 30)], CREAM)

    # ---- The cake, tiptoeing away with a slice already gone ----
    cake_x, cake_y = 430, 640                          # base centre on shelf
    c.line(cake_x - 55, cake_y, cake_x - 78, cake_y + 52, 15, CHOCO)   # leg back
    c.line(cake_x + 45, cake_y, cake_x + 88, cake_y + 40, 15, CHOCO)   # leg tiptoe
    c.ellipse(cake_x - 84, cake_y + 56, 24, 10, INK)                   # shoe
    c.ellipse(cake_x + 96, cake_y + 44, 24, 10, INK)                   # shoe
    c.ellipse(cake_x, cake_y - 6, 168, 26, CREAM)                      # plate
    c.rect(cake_x - 140, cake_y - 118, cake_x + 140, cake_y - 14, CHOCO)
    c.rect(cake_x - 140, cake_y - 150, cake_x + 140, cake_y - 112, PINK)  # frosting band
    for dx in (-120, -70, -20, 35, 90, 128):                            # frosting drips
        c.ellipse(cake_x + dx, cake_y - 106, 17, 22, PINK)
    # The missing slice: a pale wedge cut out of the right side.
    c.polygon([(cake_x + 140, cake_y - 150), (cake_x + 140, cake_y - 14),
               (cake_x + 86, cake_y - 82)], (240, 214, 170))
    c.line(cake_x + 86, cake_y - 82, cake_x + 140, cake_y - 150, 6, CHOCO)
    c.line(cake_x + 86, cake_y - 82, cake_x + 140, cake_y - 14, 6, CHOCO)
    for crumb_x, crumb_y in ((168, -30), (192, -58), (182, -96)):
        c.circle(cake_x + crumb_x, cake_y + crumb_y, 7, (240, 214, 170))
    c.circle(cake_x - 8, cake_y - 172, 30, RED)                         # cherry hat
    c.line(cake_x - 8, cake_y - 198, cake_x + 16, cake_y - 226, 7, GREEN)
    c.circle(cake_x - 18, cake_y - 182, 9, CREAM, alpha=0.85)
    eyes(c, cake_x - 62, cake_y - 72, 26, 21, -11)                      # eyes locked on milk
    mouth_o(c, cake_x - 62, cake_y - 32, 14)
    for sx, sy in ((-178, -150), (-196, -104), (150, -196)):            # sweat drops
        c.polygon([(cake_x + sx, cake_y + sy - 20), (cake_x + sx - 12, cake_y + sy + 12),
                   (cake_x + sx + 12, cake_y + sy + 12)], TEAL)
        c.circle(cake_x + sx, cake_y + sy + 10, 12, TEAL)

    # ---- The milk carton night guard, flashlight raised ----
    mx, my = 196, 640                                  # base centre on shelf
    c.line(mx - 34, my, mx - 44, my + 46, 16, INK)    # legs
    c.line(mx + 34, my, mx + 46, my + 46, 16, INK)
    c.ellipse(mx - 52, my + 50, 26, 11, INK)          # shoes
    c.ellipse(mx + 54, my + 50, 26, 11, INK)
    c.rect(mx - 82, my - 268, mx + 82, my, CREAM)      # carton body
    c.polygon([(mx - 82, my - 268), (mx + 82, my - 268),
               (mx + 40, my - 338), (mx - 40, my - 338)], (226, 234, 246))  # gable top
    c.rect(mx - 40, my - 352, mx + 40, my - 334, RED)  # sealed ridge
    c.rect(mx - 82, my - 120, mx + 82, my - 66, RED)   # label band
    c.circle(mx, my - 93, 17, CREAM)                   # badge on the band
    c.polygon([(mx, my - 106), (mx + 5, my - 96), (mx + 14, my - 95),
               (mx + 7, my - 89), (mx + 9, my - 80), (mx, my - 85),
               (mx - 9, my - 80), (mx - 7, my - 89), (mx - 14, my - 95),
               (mx - 5, my - 96)], YELLOW)             # badge star
    # Guard cap.
    c.ellipse(mx, my - 300, 74, 30, INK)
    c.rect(mx - 74, my - 312, mx + 74, my - 288, INK)
    c.ellipse(mx + 58, my - 286, 44, 12, INK)          # brim toward the cake
    c.circle(mx, my - 300, 11, YELLOW)
    eyes(c, mx + 8, my - 216, 27, 20, 12)              # stern stare right
    c.line(mx - 44, my - 252, mx - 4, my - 240, 10, INK)   # angry brows
    c.line(mx + 62, my - 252, mx + 22, my - 240, 10, INK)
    c.line(mx - 16, my - 162, mx + 34, my - 162, 9, INK)   # flat mouth
    # Arm holding the flashlight out toward the cake.
    c.line(mx + 78, my - 190, mx + 150, my - 122, 17, CREAM)
    c.polygon([(mx + 138, my - 148), (mx + 196, my - 140),
               (mx + 196, my - 98), (mx + 138, my - 98)], INK)    # torch body
    c.ellipse(mx + 196, my - 119, 12, 22, BEAM)        # lens

    # Flashlight beam over the scene (drawn late so it lights the culprits).
    c.polygon([(mx + 200, my - 138), (952, 420), (952, 664), (mx + 200, my - 100)],
              BEAM, alpha=0.34)

    # Speech bubble: the only words in the picture.
    c.ellipse(238, 248, 162, 76, CREAM)
    c.polygon([(196, 308), (252, 312), (214, 356)], CREAM)
    text(c, 112, 227, "FREEZE!", 6, INK)

    # ---- Bottom shelf: carrots peeking from the crisper drawer ----
    c.rect(120, 742, 560, 880, (52, 74, 118))
    c.rect(120, 742, 560, 776, SHELF)
    for cx in (210, 320, 430):
        c.polygon([(cx - 30, 742), (cx + 30, 742), (cx, 668)], ORANGE)
        c.line(cx, 672, cx - 20, 664, 9, GREEN)
        c.line(cx, 672, cx + 2, 660, 9, GREEN)
        c.line(cx, 672, cx + 24, 666, 9, GREEN)
        eyes(c, cx, 716, 13, 10, -4, -3)
    # A lone egg in the door rack, pretending to sleep.
    c.ellipse(760, 806, 58, 74, CREAM)
    c.line(728, 800, 748, 800, 7, INK)
    c.line(772, 800, 792, 800, 7, INK)
    c.ellipse(760, 834, 12, 8, PINK)

    # Fridge frame on top of everything.
    for x0, y0, x1, y1 in ((28, 20, 996, 44), (28, 980, 996, 1004),
                           (28, 20, 52, 1004), (972, 20, 996, 1004)):
        c.rect(x0, y0, x1, y1, (200, 214, 232))
    c.rect(28, 20, 996, 30, CREAM)


def encode_png(rgb: bytes) -> bytes:
    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3] for y in range(H))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)  # 8-bit RGB
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main() -> int:
    canvas = Canvas()
    draw(canvas)
    png = encode_png(canvas.downsample())
    if len(png) > 1024 * 1024:
        print(f"error: PNG is {len(png)} bytes, over the 1 MiB gate", file=sys.stderr)
        return 1
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "entry.png"
    tmp = out_dir / "entry.png.tmp"
    tmp.write_bytes(png)
    tmp.chmod(0o644)
    tmp.replace(target)
    if target.read_bytes() != png:
        print("error: written file does not match", file=sys.stderr)
        return 1
    print(f"wrote {target} ({W}x{H} PNG, {len(png)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
