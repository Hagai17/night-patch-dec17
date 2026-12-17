#!/usr/bin/env python3
"""Night Shift Operator - retro-futuristic mission patch.

Pure stdlib rasterizer: scanline fills on a 2x supersampled buffer,
box-downsampled to 1024x1024, encoded as PNG with zlib.
Deterministic: no clock, no randomness.
"""
import math
import os
import struct
import zlib

SS = 2
W = 1024 * SS
H = 1024 * SS

# ---- palette (bold, limited, mid-century screen print) ----
BG      = (7, 16, 34)      # near-black navy backdrop
NAVY    = (13, 32, 66)     # patch band
SKY     = (18, 52, 96)     # inner sky
SKY2    = (24, 70, 120)    # sky glow band
CREAM   = (244, 233, 208)
ORANGE  = (255, 107, 53)
RED     = (216, 54, 48)
MUSTARD = (242, 183, 64)
TEAL    = (46, 196, 182)
TEALD   = (18, 120, 116)
INK     = (10, 20, 40)     # visor / outlines


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)
        self.clip = None  # (cx, cy, r) in supersampled coords

    def fill_all(self, c):
        self.buf[:] = bytes(c) * (W * H)

    def hline(self, x0, x1, y, c):
        if y < 0 or y >= H:
            return
        if self.clip:
            cx, cy, r = self.clip
            dy = y - cy
            if abs(dy) > r:
                return
            dx = math.sqrt(r * r - dy * dy)
            x0 = max(x0, cx - dx)
            x1 = min(x1, cx + dx)
        x0 = max(0, int(math.ceil(x0)))
        x1 = min(W - 1, int(math.floor(x1)))
        if x1 < x0:
            return
        row = y * W * 3
        self.buf[row + x0 * 3: row + (x1 + 1) * 3] = bytes(c) * (x1 - x0 + 1)

    def circle(self, cx, cy, r, c):
        cx, cy, r = cx * SS, cy * SS, r * SS
        for y in range(int(cy - r), int(cy + r) + 1):
            dy = y - cy
            if abs(dy) > r:
                continue
            dx = math.sqrt(r * r - dy * dy)
            self.hline(cx - dx, cx + dx, y, c)

    def ring(self, cx, cy, r_out, r_in, c):
        # draw via scanlines: outer chord minus inner chord
        CX, CY, RO, RI = cx * SS, cy * SS, r_out * SS, r_in * SS
        for y in range(int(CY - RO), int(CY + RO) + 1):
            dy = y - CY
            if abs(dy) > RO:
                continue
            dxo = math.sqrt(RO * RO - dy * dy)
            if abs(dy) < RI:
                dxi = math.sqrt(RI * RI - dy * dy)
                self.hline(CX - dxo, CX - dxi, y, c)
                self.hline(CX + dxi, CX + dxo, y, c)
            else:
                self.hline(CX - dxo, CX + dxo, y, c)

    def poly(self, pts, c):
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(p)
            for i in range(n):
                x1, y1 = p[i]
                x2, y2 = p[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.hline(nodes[i], nodes[i + 1], y, c)

    def line(self, x1, y1, x2, y2, w, c):
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L * w / 2, dx / L * w / 2
        self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                   (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], c)
        self.circle(x1, y1, w / 2, c)
        self.circle(x2, y2, w / 2, c)

    def polyline(self, pts, w, c, close=False):
        seq = list(pts) + ([pts[0]] if close else [])
        for a, b in zip(seq, seq[1:]):
            self.line(a[0], a[1], b[0], b[1], w, c)

    def rrect(self, x, y, w, h, r, c):
        pts = []
        for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                           (x + r, y + h - r, 90), (x + r, y + r, 180)):
            for i in range(9):
                a = math.radians(a0 + i * 11.25)
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.poly(pts, c)

    def ellipse_pts(self, cx, cy, rx, ry, rot_deg, a0=0, a1=360, n=90):
        rot = math.radians(rot_deg)
        pts = []
        for i in range(n + 1):
            a = math.radians(a0 + (a1 - a0) * i / n)
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * math.cos(rot) - ey * math.sin(rot),
                        cy + ex * math.sin(rot) + ey * math.cos(rot)))
        return pts

    def star4(self, cx, cy, r, c, waist=0.22):
        pts = []
        for i in range(8):
            a = math.radians(-90 + i * 45)
            rr = r if i % 2 == 0 else r * waist
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        self.poly(pts, c)

    def downsample_png(self, path):
        out_w = out_h = 1024
        raw = bytearray()
        b = self.buf
        for y in range(out_h):
            raw.append(0)
            r0 = (2 * y) * W * 3
            r1 = (2 * y + 1) * W * 3
            for x in range(out_w):
                i = x * 6
                raw.append((b[r0 + i] + b[r0 + i + 3] + b[r1 + i] + b[r1 + i + 3]) >> 2)
                raw.append((b[r0 + i + 1] + b[r0 + i + 4] + b[r1 + i + 1] + b[r1 + i + 4]) >> 2)
                raw.append((b[r0 + i + 2] + b[r0 + i + 5] + b[r1 + i + 2] + b[r1 + i + 5]) >> 2)

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data +
                    struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", out_w, out_h, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
               + chunk(b"IEND", b""))
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(path, "wb") as f:
            f.write(png)


# ---- stroke font on a 4x6 grid (polylines, y down) ----
FONT = {
    'A': [[(0, 6), (2, 0), (4, 6)], [(0.7, 4), (3.3, 4)]],
    'B': [[(0, 0), (0, 6)], [(0, 0), (2.6, 0), (3.6, 1), (3.6, 2), (2.6, 3), (0, 3)],
          [(2.6, 3), (3.8, 4), (3.8, 5), (2.6, 6), (0, 6)]],
    'C': [[(4, 1), (2.8, 0), (1.2, 0), (0, 1.4), (0, 4.6), (1.2, 6), (2.8, 6), (4, 5)]],
    'D': [[(0, 0), (0, 6)], [(0, 0), (2.4, 0), (4, 1.8), (4, 4.2), (2.4, 6), (0, 6)]],
    'E': [[(4, 0), (0, 0), (0, 6), (4, 6)], [(0, 3), (3.2, 3)]],
    'F': [[(4, 0), (0, 0), (0, 6)], [(0, 3), (3.2, 3)]],
    'G': [[(4, 1), (2.8, 0), (1.2, 0), (0, 1.4), (0, 4.6), (1.2, 6), (3, 6), (4, 5), (4, 3.4), (2.4, 3.4)]],
    'H': [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    'I': [[(2, 0), (2, 6)], [(0.6, 0), (3.4, 0)], [(0.6, 6), (3.4, 6)]],
    'J': [[(4, 0), (4, 4.6), (3, 6), (1, 6), (0, 5)]],
    'K': [[(0, 0), (0, 6)], [(4, 0), (0.4, 3.2)], [(1.2, 2.4), (4, 6)]],
    'L': [[(0, 0), (0, 6), (4, 6)]],
    'M': [[(0, 6), (0, 0), (2, 3.4), (4, 0), (4, 6)]],
    'N': [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    'O': [[(1.2, 0), (2.8, 0), (4, 1.4), (4, 4.6), (2.8, 6), (1.2, 6), (0, 4.6), (0, 1.4), (1.2, 0)]],
    'P': [[(0, 6), (0, 0), (2.8, 0), (4, 1.2), (4, 2.6), (2.8, 3.8), (0, 3.8)]],
    'Q': [[(1.2, 0), (2.8, 0), (4, 1.4), (4, 4.6), (2.8, 6), (1.2, 6), (0, 4.6), (0, 1.4), (1.2, 0)],
          [(2.6, 4.2), (4.2, 6.2)]],
    'R': [[(0, 6), (0, 0), (2.8, 0), (4, 1.2), (4, 2.6), (2.8, 3.8), (0, 3.8)],
          [(2.2, 3.8), (4, 6)]],
    'S': [[(4, 1), (2.8, 0), (1.2, 0), (0, 1.2), (0.6, 2.6), (3.4, 3.4), (4, 4.8), (2.8, 6), (1.2, 6), (0, 5)]],
    'T': [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    'U': [[(0, 0), (0, 4.6), (1.2, 6), (2.8, 6), (4, 4.6), (4, 0)]],
    'V': [[(0, 0), (2, 6), (4, 0)]],
    'W': [[(0, 0), (1, 6), (2, 2.6), (3, 6), (4, 0)]],
    'X': [[(0, 0), (4, 6)], [(4, 0), (0, 6)]],
    'Y': [[(0, 0), (2, 2.8), (4, 0)], [(2, 2.8), (2, 6)]],
    'Z': [[(0, 0), (4, 0), (0, 6), (4, 6)]],
    '0': [[(1.2, 0), (2.8, 0), (4, 1.4), (4, 4.6), (2.8, 6), (1.2, 6), (0, 4.6), (0, 1.4), (1.2, 0)]],
    '1': [[(1, 1.2), (2.4, 0), (2.4, 6)], [(0.8, 6), (3.8, 6)]],
    '2': [[(0, 1.2), (1.2, 0), (2.8, 0), (4, 1.2), (4, 2.4), (0, 6), (4, 6)]],
    '3': [[(0.4, 0.6), (2.6, 0), (3.8, 1.2), (2.8, 2.8), (1.4, 3)], [(2.8, 2.8), (4, 4), (3.4, 5.6), (1.4, 6), (0.2, 5.2)]],
    '4': [[(2.8, 6), (2.8, 0), (0, 4.4), (4, 4.4)]],
    '5': [[(4, 0), (0.6, 0), (0.4, 2.6), (2.8, 2.4), (4, 3.8), (3.4, 5.6), (1.4, 6), (0, 5)]],
    '6': [[(3.8, 1), (2.4, 0), (0.8, 1.6), (0, 4), (1, 5.8), (2.8, 6), (4, 4.8), (3.6, 3.4), (1.8, 3), (0.2, 4)]],
    '7': [[(0, 0), (4, 0), (1.8, 6)]],
    '8': [[(1.4, 3), (0.4, 1.6), (1.2, 0), (2.8, 0), (3.6, 1.6), (2.6, 3), (3.8, 4.4), (3, 6), (1, 6), (0.2, 4.4), (1.4, 3)]],
    '9': [[(0.2, 5), (1.6, 6), (3.2, 4.4), (4, 2), (3, 0.2), (1.2, 0), (0, 1.2), (0.4, 2.6), (2.2, 3), (3.8, 2)]],
    '.': [[(2, 5.8), (2, 6)]],
    '/': [[(3.6, 0), (0.4, 6)]],
    '-': [[(0.4, 3), (3.6, 3)]],
    ' ': [],
}


def draw_text(cv, text, cx, cy, size, color, weight=None, tracking=1.35):
    """Straight centred text. size = cap height in px."""
    weight = weight or size * 0.16
    adv = size * (4.0 / 6.0) * tracking
    total = adv * len(text) - (adv - size * 4.0 / 6.0)
    x = cx - total / 2
    s = size / 6.0
    for ch in text:
        for stroke in FONT.get(ch, []):
            pts = [(x + gx * s, cy - size / 2 + gy * s) for gx, gy in stroke]
            if len(pts) == 1:
                cv.circle(pts[0][0], pts[0][1], weight / 2, color)
            else:
                cv.polyline(pts, weight, color)
        x += adv


def draw_arc_text(cv, text, cx, cy, radius, size, color, top=True, spread=None):
    """Text along a circular arc. Top: letters upright, reading L->R over the top.
    Bottom: letters upright toward centre, reading L->R under the bottom."""
    weight = size * 0.17
    s = size / 6.0
    adv_ang = (size * (4.0 / 6.0) * 1.32) / radius  # radians per char
    total = adv_ang * (len(text) - 1)
    if spread:
        total = math.radians(spread)
        adv_ang = total / max(1, len(text) - 1)
    for i, ch in enumerate(text):
        if top:
            ang = -math.pi / 2 - total / 2 + i * adv_ang
            rot = ang + math.pi / 2          # local +x = tangent, local -y = outward
        else:
            ang = math.pi / 2 + total / 2 - i * adv_ang
            rot = ang - math.pi / 2          # local -y = inward (toward centre)
        px = cx + radius * math.cos(ang)
        py = cy + radius * math.sin(ang)
        cosr, sinr = math.cos(rot), math.sin(rot)
        for stroke in FONT.get(ch, []):
            pts = []
            for gx, gy in stroke:
                lx = (gx - 2) * s
                ly = (gy - 3) * s
                pts.append((px + lx * cosr - ly * sinr,
                            py + lx * sinr + ly * cosr))
            if len(pts) == 1:
                cv.circle(pts[0][0], pts[0][1], weight / 2, color)
            else:
                cv.polyline(pts, weight, color)


def draw():
    cv = Canvas()
    cv.fill_all(BG)
    cx = cy = 512

    # faint halftone dots on the backdrop
    for gy in range(48, 1024, 64):
        for gx in range(48 + (32 if (gy // 64) % 2 else 0), 1024, 64):
            if math.hypot(gx - cx, gy - cy) > 500:
                cv.circle(gx, gy, 3, (20, 38, 70))

    # ---- patch shell ----
    cv.circle(cx, cy, 478, ORANGE)          # merrow edge
    # stitch dashes on the merrow edge
    for i in range(72):
        a = math.radians(i * 5)
        x1, y1 = cx + 462 * math.cos(a), cy + 462 * math.sin(a)
        x2, y2 = cx + 476 * math.cos(a), cy + 476 * math.sin(a)
        cv.line(x1, y1, x2, y2, 5, RED)
    cv.circle(cx, cy, 458, CREAM)
    cv.circle(cx, cy, 446, NAVY)            # lettering band
    cv.ring(cx, cy, 446, 440, MUSTARD)
    cv.ring(cx, cy, 356, 350, MUSTARD)

    # ---- inner scene (clipped) ----
    cv.clip = (cx * SS, cy * SS, 350 * SS)
    cv.circle(cx, cy, 350, SKY)
    # sky glow arcs
    cv.ring(cx, cy, 350, 300, SKY2)
    cv.ring(cx, cy, 300, 292, SKY)

    # retro sun: banded disc behind the robot
    sun_cx, sun_cy, sun_r = 512, 500, 238
    bands = [(MUSTARD, -238, -150), (ORANGE, -138, -60), (RED, -48, 22),
             (ORANGE, 34, 96), (MUSTARD, 108, 162)]
    for col, y0, y1 in bands:
        # horizontal slice of the sun disc
        pts = []
        steps = 40
        for i in range(steps + 1):
            yy = y0 + (y1 - y0) * i / steps
            xx = math.sqrt(max(0, sun_r ** 2 - yy ** 2))
            pts.append((sun_cx - xx, sun_cy + yy))
        for i in range(steps, -1, -1):
            yy = y0 + (y1 - y0) * i / steps
            xx = math.sqrt(max(0, sun_r ** 2 - yy ** 2))
            pts.append((sun_cx + xx, sun_cy + yy))
        cv.poly(pts, col)

    # stars
    stars = [(262, 412, 15), (712, 286, 16), (256, 452, 13), (764, 440, 18),
             (392, 238, 12), (640, 224, 13), (222, 590, 11), (800, 586, 12)]
    for sx, sy, sr in stars:
        cv.star4(sx, sy, sr, CREAM)
    for sx, sy in [(340, 380), (690, 372), (452, 262), (586, 252), (278, 528), (742, 524)]:
        cv.circle(sx, sy, 5, CREAM)

    # crescent moon, upper left
    cres = []
    for i in range(33):  # outer arc, left side
        a = math.radians(115 + i * (230 / 32))
        cres.append((300 + 50 * math.cos(a), 326 + 50 * math.sin(a)))
    for i in range(32, -1, -1):  # inner arc back up
        a = math.radians(115 + i * (230 / 32))
        cres.append((300 + 26 + 42 * math.cos(a), 326 - 12 + 42 * math.sin(a)))
    cv.poly(cres, MUSTARD)

    # orbit ring behind the robot + satellite
    orbit = cv.ellipse_pts(512, 512, 318, 108, -18)
    cv.polyline(orbit, 9, TEAL, close=True)
    sat = min(orbit, key=lambda p: (p[0]-742)**2 + (p[1]-408)**2)
    cv.circle(sat[0], sat[1], 18, CREAM)
    cv.circle(sat[0], sat[1], 10, RED)
    cv.circle(sat[0], sat[1], 4, CREAM)

    # ---- robot operator bust ----
    # shoulders / suit
    cv.poly([(512, 618), (386, 686), (348, 884), (676, 884), (638, 686)], TEALD)
    cv.poly([(512, 618), (428, 678), (402, 884), (622, 884), (596, 678)], TEAL)
    # chest plate
    cv.rrect(452, 716, 120, 96, 22, NAVY)
    cv.circle(496, 764, 26, MUSTARD)
    cv.circle(508, 754, 22, NAVY)
    cv.star4(540, 748, 11, CREAM)
    cv.rrect(466, 820, 92, 46, 23, NAVY)
    draw_text(cv, "07", 512, 844, 32, CREAM)
    # collar scarf
    cv.poly([(424, 648), (600, 648), (512, 716)], ORANGE)
    cv.poly([(462, 648), (562, 648), (512, 696)], RED)

    # neck + ear discs
    cv.rrect(486, 606, 52, 58, 10, MUSTARD)

    # helmet dome
    dome = []
    for i in range(41):
        a = math.radians(180 + i * 4.5)
        dome.append((512 + 132 * math.cos(a), 536 + 168 * math.sin(a)))
    dome += [(644, 620), (380, 620)]
    cv.poly(dome, CREAM)

    # antenna with star tip
    cv.line(512, 372, 512, 302, 8, INK)
    cv.star4(512, 278, 34, CREAM)
    cv.star4(512, 278, 20, MUSTARD)
    cv.circle(512, 278, 7, RED)
    # ear discs outside the dome
    for ex in (374, 650):
        cv.circle(ex, 528, 38, ORANGE)
        cv.circle(ex, 528, 21, NAVY)
        cv.circle(ex, 528, 9, TEAL)
    # retro stripe arcs across the dome
    for rr, col, ww in ((118, ORANGE, 13), (98, MUSTARD, 9)):
        arc = [(512 + rr * math.cos(math.radians(a)),
                536 + (rr + 34) * math.sin(math.radians(a)))
               for a in range(205, 336, 4)]
        cv.polyline(arc, ww, col)

    # visor
    cv.rrect(424, 452, 176, 128, 58, INK)
    # eyes: two glowing dots + smile arc
    cv.circle(478, 506, 15, TEAL)
    cv.circle(546, 506, 15, TEAL)
    cv.circle(478, 506, 6, CREAM)
    cv.circle(546, 506, 6, CREAM)
    smile = [(512 + 34 * math.cos(math.radians(a)), 522 + 30 * math.sin(math.radians(a)))
             for a in range(25, 156, 8)]
    cv.polyline(smile, 10, TEAL)
    # visor shine slash
    cv.line(452, 478, 492, 462, 9, (70, 110, 160))

    # raised waving arm (right side)
    cv.line(624, 724, 716, 620, 46, TEALD)
    cv.circle(724, 606, 34, CREAM)
    for fx, fy in [(700, 566), (730, 556), (756, 572)]:
        cv.line(724, 600, fx, fy, 17, CREAM)

    cv.line(412, 708, 352, 752, 44, TEALD)
    cv.circle(348, 756, 28, CREAM)
    cv.rrect(306, 714, 78, 68, 10, CREAM)          # mug body
    cv.rrect(306, 714, 78, 20, 10, ORANGE)         # mug band
    mug_ring = [(384 + 20 * math.cos(math.radians(a)), 750 + 20 * math.sin(math.radians(a)))
                for a in range(-80, 81, 10)]
    cv.polyline(mug_ring, 11, CREAM)               # handle
    cv.star4(345, 758, 13, RED)                    # mug emblem
    for sx in (328, 358):                          # steam curls
        steam = [(sx + 9 * math.sin(math.radians(a)), 700 - a * 0.32)
                 for a in range(0, 181, 15)]
        cv.polyline(steam, 7, TEAL)

    cv.clip = None

    # ---- lettering band ----
    draw_arc_text(cv, "NIGHT SHIFT", cx, cy, 398, 62, CREAM, top=True)
    draw_arc_text(cv, "OPERATOR", cx, cy, 398, 62, CREAM, top=False)
    # side stars separating top/bottom text
    cv.star4(cx - 398, cy, 26, ORANGE)
    cv.star4(cx + 398, cy, 26, ORANGE)

    return cv


def main():
    cv = draw()
    out = os.environ.get("ENTRY_OUTPUT", "/output/entry.png")
    cv.downsample_png(out)
    print("wrote", out)


if __name__ == "__main__":
    main()
