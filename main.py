"""One Image: The Fridge at 3 A.M. — make.fun program/v1 entry.

Draws one PNG (768x768) with a pure-stdlib rasterizer: a nervous tomato
caught in the fridge bulb's interrogation cone at 3 a.m., four shadowy foods
watching with glowing eyes, and a lone pickle jar below. No text in the
image; the joke is told by the food itself.

Writes $MAKEFUN_OUTPUT_DIR/entry.png (falls back to /output/entry.png).
Deterministic: same bytes on every run. Standard library only, no network.
"""
import math
import os
import struct
import zlib


# ---------------------------------------------------------------- canvas
class CV:
    """Tiny raster canvas. Logical size w x h; renders supersampled by ss
    and downsamples at the end for smooth edges."""

    def __init__(self, w, h, ss=2):
        self.w, self.h, self.ss = w, h, ss
        pw, ph = w * ss, h * ss
        self.pw, self.ph = pw, ph
        self.px = [bytearray(pw * 3) for _ in range(ph)]

    def _px(self, row, x, r, g, b, a256):
        i = x * 3
        ia = 256 - a256
        row[i] = (row[i] * ia + r * a256) >> 8
        row[i + 1] = (row[i + 1] * ia + g * a256) >> 8
        row[i + 2] = (row[i + 2] * ia + b * a256) >> 8

    def fill(self, col):
        r, g, b = col
        row = bytes([r, g, b]) * self.pw
        for y in range(self.ph):
            self.px[y][:] = row

    def vgrad(self, x0, y0, x1, y1, c0, c1):
        ss = self.ss
        x0, y0, x1, y1 = x0 * ss, y0 * ss, x1 * ss, y1 * ss
        x0 = max(0, int(x0)); y0 = max(0, int(y0))
        x1 = min(self.pw, int(x1)); y1 = min(self.ph, int(y1))
        if x1 <= x0 or y1 <= y0:
            return
        span = max(1, y1 - y0 - 1)
        for y in range(y0, y1):
            t = (y - y0) / span
            r = int(c0[0] + (c1[0] - c0[0]) * t)
            g = int(c0[1] + (c1[1] - c0[1]) * t)
            b = int(c0[2] + (c1[2] - c0[2]) * t)
            self.px[y][x0 * 3:x1 * 3] = bytes([r, g, b]) * (x1 - x0)

    def rect(self, x0, y0, x1, y1, col, a=1.0, rad=0):
        ss = self.ss
        x0, y0, x1, y1, rad = x0 * ss, y0 * ss, x1 * ss, y1 * ss, rad * ss
        a256 = int(max(0.0, min(1.0, a)) * 255)
        if a256 <= 0:
            return
        r, g, b = col
        x0i = max(0, int(math.floor(x0))); y0i = max(0, int(math.floor(y0)))
        x1i = min(self.pw, int(math.ceil(x1))); y1i = min(self.ph, int(math.ceil(y1)))
        if x1i <= x0i or y1i <= y0i:
            return
        rad = min(rad, (x1 - x0) / 2.0, (y1 - y0) / 2.0)
        if a256 >= 255 and rad <= 0:
            rowbytes = bytes([r, g, b]) * (x1i - x0i)
            for y in range(y0i, y1i):
                self.px[y][x0i * 3:x1i * 3] = rowbytes
            return
        rr = rad * rad
        cx0, cy0 = x0 + rad, y0 + rad
        cx1, cy1 = x1 - rad, y1 - rad
        for y in range(y0i, y1i):
            row = self.px[y]
            yc = y + 0.5
            dy = 0.0
            if yc < cy0:
                dy = cy0 - yc
            elif yc > cy1:
                dy = yc - cy1
            for x in range(x0i, x1i):
                xc = x + 0.5
                dx = 0.0
                if xc < cx0:
                    dx = cx0 - xc
                elif xc > cx1:
                    dx = xc - cx1
                if rad > 0 and dx * dx + dy * dy > rr:
                    continue
                self._px(row, x, r, g, b, a256)

    def ellipse(self, cx, cy, rx, ry, col, a=1.0):
        ss = self.ss
        cx, cy, rx, ry = cx * ss, cy * ss, rx * ss, ry * ss
        a256 = int(max(0.0, min(1.0, a)) * 255)
        if a256 <= 0 or rx <= 0 or ry <= 0:
            return
        r, g, b = col
        x0 = max(0, int(math.floor(cx - rx))); x1 = min(self.pw, int(math.ceil(cx + rx)))
        y0 = max(0, int(math.floor(cy - ry))); y1 = min(self.ph, int(math.ceil(cy + ry)))
        inv_rx2 = 1.0 / (rx * rx)
        inv_ry2 = 1.0 / (ry * ry)
        for y in range(y0, y1):
            row = self.px[y]
            dy = y + 0.5 - cy
            t = dy * dy * inv_ry2
            if t > 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t)
            xa = max(x0, int(math.ceil(cx - dx)))
            xb = min(x1, int(math.floor(cx + dx)) + 1)
            if a256 >= 255:
                row[xa * 3:xb * 3] = bytes([r, g, b]) * (xb - xa)
            else:
                for x in range(xa, xb):
                    self._px(row, x, r, g, b, a256)

    def circle(self, cx, cy, rad, col, a=1.0):
        self.ellipse(cx, cy, rad, rad, col, a)

    def poly(self, pts, col, a=1.0):
        ss = self.ss
        pts = [(x * ss, y * ss) for x, y in pts]
        a256 = int(max(0.0, min(1.0, a)) * 255)
        if a256 <= 0 or len(pts) < 3:
            return
        r, g, b = col
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        y0 = max(0, int(math.floor(min(ys)))); y1 = min(self.ph, int(math.ceil(max(ys))) + 1)
        n = len(pts)
        for y in range(y0, y1):
            yc = y + 0.5
            inter = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    t = (yc - y1p) / (y2p - y1p)
                    inter.append(x1 + t * (x2 - x1))
            inter.sort()
            row = self.px[y]
            for k in range(0, len(inter) - 1, 2):
                xa = max(0, int(math.ceil(inter[k])))
                xb = min(self.pw, int(math.floor(inter[k + 1])) + 1)
                if xb <= xa:
                    continue
                if a256 >= 255:
                    row[xa * 3:xb * 3] = bytes([r, g, b]) * (xb - xa)
                else:
                    for x in range(xa, xb):
                        self._px(row, x, r, g, b, a256)

    def line(self, x0, y0, x1, y1, w, col, a=1.0):
        ss = self.ss
        x0, y0, x1, y1, w = x0 * ss, y0 * ss, x1 * ss, y1 * ss, w * ss
        a256 = int(max(0.0, min(1.0, a)) * 255)
        if a256 <= 0:
            return
        r, g, b = col
        hw = w / 2.0
        bx0 = max(0, int(math.floor(min(x0, x1) - hw)))
        bx1 = min(self.pw, int(math.ceil(max(x0, x1) + hw)) + 1)
        by0 = max(0, int(math.floor(min(y0, y1) - hw)))
        by1 = min(self.ph, int(math.ceil(max(y0, y1) + hw)) + 1)
        dx = x1 - x0; dy = y1 - y0
        l2 = dx * dx + dy * dy
        if l2 == 0:
            self.circle(x0 / ss, y0 / ss, hw / ss, col, a)
            return
        for y in range(by0, by1):
            row = self.px[y]
            yc = y + 0.5
            for x in range(bx0, bx1):
                xc = x + 0.5
                t = ((xc - x0) * dx + (yc - y0) * dy) / l2
                t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
                px = x0 + t * dx; py = y0 + t * dy
                if (xc - px) ** 2 + (yc - py) ** 2 <= hw * hw:
                    self._px(row, x, r, g, b, a256)

    def downsample(self):
        ss = self.ss
        out = CV(self.w, self.h, ss=1)
        for y in range(self.h):
            orow = out.px[y]
            for x in range(self.w):
                sr = sg = sb = 0
                for dy in range(ss):
                    row = self.px[y * ss + dy]
                    base = x * ss * 3
                    for dx in range(ss):
                        i = base + dx * 3
                        sr += row[i]; sg += row[i + 1]; sb += row[i + 2]
                n = ss * ss
                i = x * 3
                orow[i] = sr // n; orow[i + 1] = sg // n; orow[i + 2] = sb // n
        return out

    def png_bytes(self):
        raw = bytearray()
        for y in range(self.ph):
            raw.append(0)
            raw += self.px[y]

        def chunk(typ, data):
            c = struct.pack(">I", len(data)) + typ + data
            c += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
            return c

        comp = zlib.compress(bytes(raw), 9)
        ihdr = struct.pack(">IIBBBBB", self.pw, self.ph, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


# ---------------------------------------------------------------- palette
INK = (12, 15, 30)
WALL_TOP = (74, 84, 112)
WALL_BOT = (30, 38, 62)
FRAME = (16, 20, 38)
SHELF = (168, 182, 205)
SHELF_EDGE = (205, 214, 230)
BULB = (255, 214, 130)
GLOW = (255, 196, 110)
DARK_FOOD = (22, 26, 44)


# ---------------------------------------------------------------- helpers
def eyes(cv, x, y, r, look=(0, 0)):
    """Two eyes centred at (x, y); look=(dx, dy) shifts the pupils."""
    for sx in (-1, 1):
        ex = x + sx * r * 1.15
        cv.circle(ex, y, r, (255, 255, 255))
        cv.circle(ex + look[0] * r * 0.45, y + look[1] * r * 0.45,
                  r * 0.52, (28, 22, 18))
        cv.circle(ex + look[0] * r * 0.45 - r * 0.18,
                  y + look[1] * r * 0.45 - r * 0.18, r * 0.16, (255, 255, 255))


def mouth_open(cv, x, y, rx, ry):
    cv.ellipse(x, y, rx, ry, (40, 20, 16))


def shadow(cv, x, y, rx, ry, a=0.30):
    cv.ellipse(x, y, rx, ry, (0, 0, 0), a=a)


def pickle_jar(cv, x, y, s, look=(0, 0)):
    """A jar of pickles standing on a shelf; (x, y) is its bottom centre."""
    w = s * 0.62
    shadow(cv, x, y + 2, w * 0.6, s * 0.07)
    cv.rect(x - w / 2, y - s, x + w / 2, y, (150, 190, 120), a=0.92, rad=s * 0.08)
    cv.rect(x - w / 2, y - s, x + w / 2, y - s * 0.86, (150, 90, 60), rad=s * 0.05)
    for dx, hh in ((-0.22, 0.62), (0.0, 0.72), (0.22, 0.58)):
        cv.ellipse(x + dx * w, y - s * (0.14 + hh / 2), w * 0.11, s * hh / 2,
                   (90, 150, 70))
    cv.rect(x - w / 2, y - s, x + w / 2, y - s * 0.94, (255, 255, 255), a=0.18)
    eyes(cv, x, y - s * 0.55, s * 0.05, look)


# ---------------------------------------------------------------- scene
def fridge_frame(cv):
    """Fridge interior: dark outside, glowing box, bulb, three shelves.
    Returns the three shelf-top y coordinates."""
    cv.fill(INK)
    cv.vgrad(0, 0, 768, 768, (14, 17, 34), (8, 10, 22))
    cv.rect(62, 52, 706, 726, FRAME, rad=26)
    cv.vgrad(84, 74, 684, 704, WALL_TOP, WALL_BOT)
    bx, by = 384, 108
    cv.poly([(bx - 150, by + 6), (bx + 150, by + 6),
             (bx + 260, 700), (bx - 260, 700)], GLOW, a=0.05)
    for rad, al in ((300, 0.05), (210, 0.07), (140, 0.10), (85, 0.16)):
        cv.circle(bx, by, rad, GLOW, a=al)
    cv.rect(bx - 34, by - 16, bx + 34, by + 4, (90, 96, 120), rad=6)
    cv.ellipse(bx, by + 10, 26, 20, BULB)
    cv.ellipse(bx, by + 8, 16, 12, (255, 240, 200))
    shelves = []
    for sy in (288, 478, 648):
        cv.rect(84, sy, 684, sy + 12, SHELF, rad=4)
        cv.rect(84, sy, 684, sy + 4, SHELF_EDGE, rad=2)
        cv.rect(84, sy + 12, 684, sy + 18, (0, 0, 0), a=0.35)
        shelves.append(sy)
    return shelves


def draw_scene(cv):
    """3 a.m. interrogation: a nervous tomato under the bulb's cone,
    four shadowy foods watching with glowing eyes, one pickle jar below."""
    sh = fridge_frame(cv)
    # interrogation cone from the bulb onto the tomato
    cv.poly([(384, 118), (272, 478), (496, 478)], (255, 210, 120), a=0.13)
    cv.poly([(384, 118), (312, 478), (456, 478)], (255, 222, 145), a=0.12)
    # light pool on the shelf under the tomato
    cv.ellipse(384, sh[1] + 4, 130, 14, (255, 214, 130), a=0.35)
    # shadowy watchers: dark silhouettes, only eyes visible
    for x, s in ((148, 118), (620, 118)):
        cv.rect(x - 30, sh[1] - s, x + 30, sh[1], DARK_FOOD, rad=8)
        eyes(cv, x, sh[1] - s * 0.60, 10, look=(0, 0))
    for x in (218, 550):
        cv.rect(x - 26, sh[0] - 92, x + 26, sh[0], DARK_FOOD, rad=8)
        eyes(cv, x, sh[0] - 56, 9, look=(0, 1))
    # the tomato: big, nervous sideways glance, worried little "o" mouth
    s = 186
    x, y = 384, sh[1]
    shadow(cv, x, y + 2, s * 0.48, s * 0.07)
    cv.circle(x, y - s * 0.5, s * 0.48, (215, 50, 45))
    cv.circle(x - s * 0.14, y - s * 0.62, s * 0.30, (232, 84, 74))
    cv.line(x, y - s * 0.95, x, y - s * 1.08, max(2, s * 0.04), (70, 120, 60))
    cv.ellipse(x - s * 0.12, y - s * 0.96, s * 0.14, s * 0.06, (70, 130, 70))
    cv.ellipse(x + s * 0.12, y - s * 0.96, s * 0.14, s * 0.06, (70, 130, 70))
    eyes(cv, x, y - s * 0.55, s * 0.065, look=(1, -1))
    mouth_open(cv, x, y - s * 0.40, s * 0.06, s * 0.08)
    # nervous sweat drops
    cv.ellipse(x + s * 0.52, y - s * 0.66, 7, 11, (190, 220, 245))
    cv.ellipse(x - s * 0.55, y - s * 0.52, 5, 8, (190, 220, 245))
    # a lone pickle jar watching from the bottom shelf
    pickle_jar(cv, 384, sh[2], 96, look=(0, -1))


# ---------------------------------------------------------------- entrypoint
def output_dir():
    """Directory the entry PNG goes to (grader env var, else /output)."""
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    return out_dir


def main():
    out_dir = output_dir()
    os.makedirs(out_dir, exist_ok=True)
    cv = CV(768, 768, ss=2)
    draw_scene(cv)
    final = cv.downsample()
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(final.png_bytes())


if __name__ == "__main__":
    main()
