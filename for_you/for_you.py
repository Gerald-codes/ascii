#!/usr/bin/env python3
"""
For You — grid-locked ASCII love animation (Python + pygame + numpy)

  1) envelope "FOR YOU" -> big cursor clicks the heart -> it burns away ->
     a tulip bouquet sprouts, grows and blooms, with light rays
  2) "here's another gift" -> bow unties -> walls fall -> confetti -> teddy "I LOVE YOU"

Install once:   pip install pygame numpy
Run:            python for_you.py
Options:        --to Ana   --scene both|flowers|teddy   --auto   --glow 0..1   --size 720x1280
                --msg / --msg2  optional captions under the flowers / teddy (off by default)
                --record frames   full 1080x1920 PNG frames at 30 fps for making a video
Keys:           click / Space = open & replay,  F = fullscreen,  Esc = quit
"""
import argparse
import math
import os
import random

import numpy as np
import pygame

# ============================== settings ==============================
ap = argparse.ArgumentParser()
ap.add_argument("--to", default="you")
ap.add_argument("--msg", default="", help="optional caption under the flowers")
ap.add_argument("--mid", default="here's another gift ♥")
ap.add_argument("--msg2", default="", help="optional caption under the teddy")
ap.add_argument("--scene", default="both", choices=["both", "flowers", "teddy"])
ap.add_argument("--auto", action="store_true", help="skip 'click to open'")
ap.add_argument("--size", default="", help="window size, e.g. 720x1280 (default: fits your screen, 9:16)")
ap.add_argument("--glow", type=float, default=.45, help="glow strength 0..1 (0 = crispest)")
ap.add_argument("--record", default="", help="folder to save PNG frames (30 fps)")
ap.add_argument("--seconds", type=float, default=23, help="length when recording")
ARGS = ap.parse_args()

DENS = 28                                   # rows per scene unit
DY = 1.0 / DENS
DX = 0.5 * DY
COLS = 2 * math.ceil(1.5 / DX)
ROWS = 2 * math.ceil(1.32 / DY)
N = COLS * ROWS
BG = (0, 0, 0)
rng = np.random.default_rng()

# ============================== glyphs ==============================
CHARS = [" "]
_CODE = {" ": 0}


def code(s):
    """string -> array of glyph codes"""
    out = []
    for ch in s:
        if ch not in _CODE:
            _CODE[ch] = len(CHARS)
            CHARS.append(ch)
        out.append(_CODE[ch])
    return np.array(out, np.int32)


SCR = code("@#%&$*+=?!/\\<>~")
FLAME = code("*#%&@^")
ASH = code("(()){}[]<>:;'")
CONF = code("*+o.~'^")
RAMP = code(" .:-=+*%&8$@")
PAL = np.array([[255, 120, 170], [255, 220, 120], [140, 200, 255], [200, 150, 255],
                [255, 255, 255], [120, 240, 200], [255, 160, 90]], np.float32)
WHITE = np.array([255, 255, 255], np.float32)


def rand_codes(pool, n):
    return pool[rng.integers(0, len(pool), n)]


# ============================== helpers ==============================
def clamp(v, a=0.0, b=1.0):
    return np.minimum(np.maximum(v, a), b)


def mix(c1, c2, t):
    c1 = np.asarray(c1, np.float32); c2 = np.asarray(c2, np.float32)
    t = np.asarray(t, np.float32)
    if t.ndim == 1:
        t = t[:, None]
    return c1 + (c2 - c1) * t


def ease(t):
    t = clamp(t)
    return np.where(t < .5, 4 * t ** 3, 1 - (-2 * t + 2) ** 3 / 2)


def ease_out(t):
    return 1 - (1 - clamp(t)) ** 3


def ease_in(t):
    return clamp(t) ** 3


def smooth(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def ell(x, y, cx, cy, rx, ry):
    return ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2


def heart_in(x, y, cx, cy, s):
    X, Y = (x - cx) / s, -(y - cy) / s
    q = X * X + Y * Y - 1
    return q ** 3 - X * X * Y ** 3 <= 0


def seg_dist(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    t = clamp(((px - ax) * vx + (py - ay) * vy) / (vx * vx + vy * vy))
    return np.hypot(px - ax - vx * t, py - ay - vy * t)


FONT5 = {"I": ["###", ".#.", ".#.", ".#.", "###"], "L": ["#..", "#..", "#..", "#..", "###"],
         "O": ["###", "#.#", "#.#", "#.#", "###"], "V": ["#.#", "#.#", "#.#", "#.#", ".#."],
         "E": ["###", "#..", "##.", "#..", "###"], "Y": ["#.#", "#.#", ".#.", ".#.", ".#."],
         "U": ["#.#", "#.#", "#.#", "#.#", "###"], "F": ["###", "#..", "##.", "#..", "#.."],
         "R": ["##.", "#.#", "##.", "#.#", "#.#"], " ": ["...", "...", "...", "...", "..."]}


def text_mask(x, y, text, cx, cy, pw, ph):
    """Chunky 3x5 pixel text, snapped to the character grid."""
    lines = text.split("|")
    gap = 1.6
    total_h = (len(lines) * 5 + (len(lines) - 1) * gap) * ph
    out = np.zeros(np.shape(x), bool)
    for li, s in enumerate(lines):
        bm = np.zeros((5, len(s) * 4), bool)
        for k, ch in enumerate(s):
            g = FONT5.get(ch, FONT5[" "])
            for r in range(5):
                for c in range(3):
                    bm[r, k * 4 + c] = g[r][c] == "#"
        w = (len(s) * 4 - 1) * pw
        left = math.floor((cx - w / 2) / DX + .5) * DX
        top = math.floor((cy - total_h / 2 + li * (5 + gap) * ph) / DY + .5) * DY
        inb = (y >= top) & (y < top + 5 * ph) & (x >= left) & (x < left + w)
        col = np.clip(np.floor((x - left) / pw).astype(int), 0, bm.shape[1] - 1)
        row = np.clip(np.floor((y - top) / ph).astype(int), 0, 4)
        out |= inb & bm[row, col]
    return out


# ============================== grid ==============================
_ii, _jj = np.meshgrid(np.arange(COLS), np.arange(ROWS))
XS = ((_ii.ravel() - COLS / 2 + .5) * DX).astype(np.float32)
YS = ((_jj.ravel() - ROWS / 2 + .5) * DY).astype(np.float32)
R1 = rng.random(N).astype(np.float32)
R2 = rng.random(N).astype(np.float32)
ALLK = np.arange(N)


def cell_at(x, y):
    i = np.floor(np.asarray(x) / DX + COLS / 2).astype(int)
    j = np.floor(np.asarray(y) / DY + ROWS / 2).astype(int)
    ok = (i >= 0) & (j >= 0) & (i < COLS) & (j < ROWS)
    return np.where(ok, j * COLS + i, -1)


def region(x0, x1, y0, y1):
    return np.nonzero((XS >= x0) & (XS <= x1) & (YS >= y0) & (YS <= y1))[0]


# frame buffer (premultiplied brightness)
BCH = np.zeros(N, np.int32)
BRGB = np.zeros((N, 3), np.float32)
BA = np.zeros(N, np.float32)


def clear_buf():
    BA[:] = 0
    BRGB[:] = 0


def put(k, ch, c, a):
    k = np.asarray(k)
    if k.size == 0:
        return
    a = np.broadcast_to(np.asarray(a, np.float32), k.shape).astype(np.float32)
    ch = np.broadcast_to(np.asarray(ch), k.shape)
    c = np.broadcast_to(np.asarray(c, np.float32), k.shape + (3,))
    m = (k >= 0) & (a > .02)
    if not m.any():
        return
    k, ch, c, a = k[m], ch[m], c[m], np.minimum(a[m], 1)
    oa = BA[k]
    sel = (oa == 0) | (a >= oa * .6)
    BCH[k[sel]] = ch[sel]
    BRGB[k] = c * a[:, None] + BRGB[k] * (1 - a[:, None])
    BA[k] = a + oa * (1 - a)


# ============================== static shapes ==============================
class Shape:
    def __init__(self, k, ch, c, p=None, base=None, bch=None, rib=None):
        self.k = np.asarray(k, int)
        self.n = len(self.k)
        self.ch = np.asarray(ch, np.int32)
        self.c = np.asarray(c, np.float32).reshape(-1, 3)
        self.p = np.zeros(self.n, int) if p is None else np.asarray(p, int)
        self.base = base
        self.bch = bch
        self.rib = np.zeros(self.n, bool) if rib is None else rib
        self.x, self.y = XS[self.k], YS[self.k]
        self.r, self.r2 = R1[self.k], R2[self.k]
        self.look = np.full(N, -1, int)
        self.look[self.k] = np.arange(self.n)


def pick(pool_codes, r):
    return pool_codes[(r * len(pool_codes)).astype(int) % len(pool_codes)]


# idle heart
def _idle():
    k = region(-.4, .4, -.45, .35)
    x, y, r = XS[k], YS[k], R1[k]
    m = heart_in(x, y, 0, -.02, .3)
    inner = heart_in(x, y, 0, -.02, .25)
    c = np.where(inner[:, None], [235, 60, 100], [175, 35, 70])
    return Shape(k[m], pick(code("&@#8%"), r[m]), c[m])


IDLE = _idle()

# envelope
EL, ER, ET, EB = -.85, .85, -.45, .65
EH = EB - ET
APEX = ET + EH * .52
EHX, EHY, EHS = 0.0, ET + EH * .43, .14
ENV_OY = 0.0


def _envelope():
    k = region(EL, ER, ET, EB)
    x, y, r = XS[k], YS[k], R1[k]
    n = len(k)
    ch = np.zeros(n, np.int32); c = np.zeros((n, 3), np.float32); p = np.zeros(n, int); keep = np.ones(n, bool)
    done = np.zeros(n, bool)

    def assign(m, chv, cv, pv=0):
        m = m & ~done
        ch[m] = chv[m] if np.ndim(chv) else chv
        c[m] = cv[m] if np.ndim(cv) == 2 else cv
        p[m] = pv
        done[m] = True

    tb = (y - ET < DY) | (EB - y < DY)
    mcol = np.floor((x - EL) / DX).astype(int) % 7
    border_c = np.where((mcol < 3)[:, None], [240, 238, 255], np.where((mcol < 5)[:, None], [110, 140, 255], [255, 150, 190]))
    assign(tb, code("/")[0], border_c)
    assign((x - EL < DX * 1.5) | (ER - x < DX * 1.5), code("/")[0], [205, 145, 100])
    hm = heart_in(x, y, EHX, EHY, EHS)
    hi = ell(x, y, EHX - .06, EHY - .05, .05, .04) <= 1
    assign(hm, np.where(hi, code("*")[0], code("=")[0]), np.where(hi[:, None], [255, 245, 252], [255, 110, 200]), 1)
    gap = (seg_dist(x, y, EL, ET, 0, APEX) < .03) | (seg_dist(x, y, ER, ET, 0, APEX) < .03)
    gap |= text_mask(x, y, "FOR YOU", 0, ET + EH * .78, DX * 2, DY)
    keep &= ~(gap & ~done)
    done |= gap
    kk = .78 + .22 * r
    flap = y < APEX - np.abs(x) * (APEX - ET) / .85
    base = np.where(flap[:, None], [255, 178, 112], [245, 158, 95]) * kk[:, None]
    assign(np.ones(n, bool), pick(code("&@#8%$&@"), r), base)
    return Shape(k[keep], ch[keep], c[keep], p[keep])


ENV = _envelope()

# gift box
GB = dict(L=-.46, R=.46, T=.06, B=.75)
LID = dict(L=-.52, R=.52, T=-.1, B=.06)
RIB = np.array([215, 220, 255], np.float32)
BOW_Y = -.2


def _box():
    k = region(GB["L"], GB["R"], GB["T"], GB["B"])
    x, y, r = XS[k], YS[k], R1[k]
    p = np.where(x < -.153, 2, np.where(x > .153, 3, 4))
    edge = (x - GB["L"] < DX * 1.5) | (GB["R"] - x < DX * 1.5) | (GB["B"] - y < DY)
    kk = (.85 + .15 * r)[:, None]
    c = np.where(edge[:, None], [180, 60, 120], np.array([228, 100, 158]) * kk).astype(np.float32)
    ch = np.where(edge, code("#")[0], code("=")[0])
    hm = heart_in(x, y, 0, .42, .13)
    c[hm] = [205, 55, 118]; ch[hm] = code("#")[0]
    rib = (np.abs(x) < .06) & ~hm
    base = c.copy(); bch = ch.copy()
    c[rib] = RIB; ch[rib] = code("=")[0]
    return Shape(k, ch, c, p, base, bch, rib)


def _lid():
    k = region(LID["L"], LID["R"], LID["T"], LID["B"] - 1e-6)
    x, r = XS[k], R1[k]
    base = np.stack([245 * (.9 + .1 * r), np.full_like(r, 135), np.full_like(r, 185)], -1)
    rib = np.abs(x) < .06
    c = np.where(rib[:, None], RIB, base)
    return Shape(k, np.full(len(k), code("=")[0]), c, None, base, np.full(len(k), code("=")[0]), rib)


def _bow():
    k = region(-.45, .45, -.5, -.09)
    x, y, r = XS[k], YS[k], R1[k]

    def loop(cx, cy, ang):
        dx, dy = x - cx, y - cy
        cs, sn = math.cos(ang), math.sin(ang)
        return ((dx * cs + dy * sn) / .22) ** 2 + ((-dx * sn + dy * cs) / .12) ** 2

    knot = ell(x, y, 0, -.16, .065, .055) <= 1
    d = np.minimum(loop(-.19, -.29, .55), loop(.19, -.29, -.55))
    ring = (d <= 1) & (d >= .28)
    tails = (y < LID["T"]) & ((seg_dist(x, y, 0, -.15, -.13, -.1) < .03) | (seg_dist(x, y, 0, -.15, .13, -.1) < .03))
    m = knot | ring | tails
    kk = (.85 + .15 * r)
    c = np.stack([205 * kk, 205 * kk, np.full_like(kk, 255)], -1)
    c[knot] = [240, 235, 255]
    ch = np.where(knot, code("@")[0], code("=")[0])
    return Shape(k[m], ch[m], c[m])


BOX, LIDS, BOW = _box(), _lid(), _bow()

# teddy — layered ellipses, each cell's colour picked by lighting on that part
PALC = {"indigo": [82, 64, 210], "violet": [132, 104, 255], "shadow": [44, 34, 118], "lavender": [188, 176, 255],
        "silver": [218, 218, 240], "gray": [150, 150, 180], "white": [252, 252, 255], "blue": [112, 152, 255],
        "rose": [255, 118, 152], "plum": [198, 92, 178], "pink": [255, 172, 208], "ink": [8, 8, 20],
        "red": [245, 48, 56], "ruby": [205, 24, 52], "wine": [145, 20, 42], "scarlet": [255, 74, 46]}
DENSE, SOFT = "==\\=", "\\\\=\\"
T_HEART = dict(x=0.0, y=.17, w=.44, h=.36)


def _teddy():
    k = region(-.95, .95, -.9, .92)
    x, y, r, r2 = XS[k], YS[k], R1[k], R2[k]
    n = len(k)
    ch = np.zeros(n, np.int32); c = np.zeros((n, 3), np.float32); p = np.zeros(n, int)
    done = np.zeros(n, bool)
    row = (np.floor(y / DY).astype(int) % 2)
    layers = []

    def E(cx, cy, rx, ry, pal, ang=0.0, glyphs=SOFT):
        layers.append((cx, cy, rx, ry, pal, ang, glyphs))

    dark = ["indigo", "indigo", "violet", "shadow"]; fur = ["violet", "violet", "indigo", "lavender"]
    shiny = ["silver", "gray", "white", "blue"]; paw = ["rose", "plum", "pink", "silver"]
    E(0, .33, .54, .49, dark, 0, DENSE)
    E(-.34, .43, .27, .30, fur, -.37, DENSE); E(.34, .43, .27, .30, fur, .37, DENSE)
    E(-.46, .68, .39, .22, paw, .29, DENSE); E(.46, .68, .39, .22, paw, -.29, DENSE)
    pads = ["plum", "pink", "blue", "silver"]
    E(-.48, .71, .28, .135, pads, .29, DENSE); E(.48, .71, .28, .135, pads, -.29, DENSE)
    E(-.44, .18, .34, .16, paw, -.49); E(.44, .18, .34, .16, paw, .49)
    E(-.37, -.7, .17, .2, fur, -.30, DENSE); E(.37, -.7, .17, .2, fur, .30, DENSE)
    E(-.37, -.7, .103, .12, ["plum", "rose", "pink"], -.30, "o"); E(.37, -.7, .103, .12, ["plum", "rose", "pink"], .30, "o")
    E(0, -.46, .46, .36, fur, 0, DENSE)
    E(0, -.33, .28, .18, dark, 0, DENSE)
    E(-.145, -.405, .043, .063, ["ink"], 0, "@"); E(.145, -.405, .043, .063, ["ink"], 0, "@")
    E(-.14, -.432, .021, .025, ["white"], 0, "@"); E(.15, -.432, .021, .025, ["white"], 0, "@")
    E(0, -.27, .185, .116, shiny, 0, DENSE)
    E(0, -.31, .082, .058, ["red", "ruby", "wine"], 0, DENSE)
    E(0, -.218, .073, .035, ["shadow"], 0, "o")
    E(-.34, .36, .185, .23, shiny, -.28, DENSE); E(.34, .36, .185, .23, shiny, .28, DENSE)

    # heart (top layer) + text
    X = (x - T_HEART["x"]) / T_HEART["w"] * 1.14
    Y = -(y - T_HEART["y"]) / T_HEART["h"] * 1.12 + .14
    q = X * X + Y * Y - 1
    hm = q ** 3 - X * X * Y ** 3 <= 0
    tm = hm & text_mask(x, y, "I LOVE YOU", 0, T_HEART["y"] + .02, DX, DY)
    ch[tm] = code("@")[0]; c[tm] = PALC["white"]; p[tm] = 1; done |= tm
    hp = np.array([PALC[nm] for nm in ["wine", "ruby", "ruby", "red"]], np.float32)
    hs = clamp(.62 - .5 * (x - T_HEART["x"]) / T_HEART["w"] * .4 - .5 * (y - T_HEART["y"]) / T_HEART["h"] * .5, 0, .999)
    hs = clamp(hs + (r2 - .5) * .18, 0, .999)
    m = hm & ~done
    hc = hp[(hs * 4).astype(int)] * (.78 + .3 * hs)[:, None]
    hg = code("~~=~")
    ch[m] = hg[(row * 2 + (r >= .85))[m] % 4]; c[m] = hc[m]; p[m] = 1; done |= m

    for cx, cy, rx, ry, pal, ang, glyphs in reversed(layers):
        cs, sn = math.cos(ang), math.sin(ang)
        dx, dy = x - cx, y - cy
        lx, ly = dx * cs + dy * sn, -dx * sn + dy * cs
        d = (lx / rx) ** 2 + (ly / ry) ** 2
        m = (d <= 1) & ~done
        if not m.any():
            continue
        pl = sorted((PALC[nm] for nm in pal), key=lambda cc: .3 * cc[0] + .59 * cc[1] + .11 * cc[2])
        pl = np.array(pl, np.float32)
        nx, ny = (x - cx) / rx, (y - cy) / ry
        nz = np.sqrt(np.clip(1 - nx * nx - ny * ny, 0, None))
        sh = clamp(.5 + .55 * (-.45 * nx - .55 * ny + .7 * nz - .35), 0, .999)
        sh = clamp(sh + (r2 - .5) * .18, 0, .999)
        col = pl[(sh * len(pl)).astype(int)] * (.78 + .3 * sh)[:, None]
        if glyphs != "@":
            col = np.where((d > .82)[:, None], col * .6, col)
        gc = code(glyphs)
        g = gc[0] if len(gc) == 1 else None
        if g is None:
            g = gc[(row * 2 + (r >= .85)) % len(gc)]
            ch[m] = g[m]
        else:
            ch[m] = g
        c[m] = col[m]
        done |= m
    return Shape(k[done], ch[done], c[done], p[done])


TEDDY = _teddy()

# ============================== tulip bouquet (grows + blooms) ==============================
# head x, head y, colour, bundle offset, stagger
TULIPS = [
    (0.00, -1.02, (232, 38, 52), 0.000, .00),
    (-.38, -.84, (236, 182, 58), -.018, .30),
    (.39, -.86, (240, 104, 172), .018, .15),
    (-.53, -.55, (238, 236, 246), -.032, .55),
    (-.11, -.58, (156, 84, 240), -.006, .40),
    (.34, -.55, (252, 132, 40), .030, .65),
]
HEAD_R = .175
B_TOP, B_BOT = .30, 1.04
LEAVES = [  # base, control, tip
    ((-.02, .42), (-.30, .20), (-.58, -.18)),
    ((.02, .40), (.30, .18), (.56, -.10)),
    ((-.01, .52), (-.25, .40), (-.40, .10)),
    ((.01, .55), (.28, .45), (.44, .16)),
]
BQ = region(-.85, .85, -1.25, 1.06)
BQX, BQY, BQR = XS[BQ], YS[BQ], R1[BQ]
T_SPROUT, T_BUNDLE, T_STEM, T_LEAF, T_BUD, T_BLOOM = 4.3, 4.45, 4.9, 5.15, 5.6, 5.8


def bezier(p0, p1, p2, s):
    s = s[:, None]
    return (1 - s) ** 2 * np.array(p0) + 2 * (1 - s) * s * np.array(p1) + s ** 2 * np.array(p2)


SAMP = np.linspace(0, 1, 56)


def curve_dist(x, y, pts):
    """min distance from cells to a sampled curve, and curve parameter there."""
    d = np.hypot(x[:, None] - pts[None, :, 0], y[:, None] - pts[None, :, 1])
    j = d.argmin(1)
    return d[np.arange(len(x)), j], SAMP[j]


def ramp_char(lum):
    idx = np.clip(np.rint(np.nan_to_num(lum) * (len(RAMP) - 1)), 1, len(RAMP) - 1).astype(int)
    return RAMP[idx]


def render_bouquet(t, fade=1.0, out_t=None):
    x, y = BQX, BQY
    n = len(x)
    ch = np.zeros(n, np.int32); col = np.zeros((n, 3), np.float32); on = np.zeros(n, bool)
    glow = np.zeros(n, np.float32)

    def paint(m, chv, cv, g=None):
        ch[m] = chv[m] if np.ndim(chv) else chv
        col[m] = cv[m] if np.ndim(cv) == 2 else cv
        on[m] = True
        if g is not None:
            glow[m] = g[m]

    # sprout + bundle of stems (grows upward from the bottom)
    gb = clamp((t - T_BUNDLE) / .55)
    sprout = clamp((t - T_SPROUT) / .4)
    if sprout > 0:
        top = B_BOT - (B_BOT - B_TOP) * float(gb) - .05 * float(sprout)
        m = (y >= top) & (y <= B_BOT) & (np.abs(x) < .075 * (.5 + .5 * float(clamp(gb * 3))))
        shade = .7 + .3 * np.sin(x * 140 + 1.3)
        c = np.stack([40 * shade, 150 * shade, 55 * shade], -1)
        paint(m, code("|")[0], c, np.clip(1 - (y - top) / .06, 0, 1))
        # ribbon tie round the bundle
        tie = m & (np.abs(y - .74) < DY * .9) & (gb > .99)
        paint(tie, code("=")[0], np.full((n, 3), [255, 120, 170], np.float32))

    heads = []
    for i, (hx, hy, hc, off, dly) in enumerate(TULIPS):
        sway = .012 * math.sin(t * 1.3 + i * 1.7) * float(clamp((t - T_BLOOM) / 1.0))
        hx = hx + sway
        p0 = (off, B_TOP); p2 = (hx, hy + HEAD_R * .85); p1 = (hx * .25 + off, B_TOP - .3)
        gs = float(clamp((t - (T_STEM + dly * .35)) / .7))
        if gs > 0:
            pts = bezier(p0, p1, p2, SAMP)
            box = (x > min(p0[0], p2[0], p1[0]) - .04) & (x < max(p0[0], p2[0], p1[0]) + .04) & (y > p2[1] - .04) & (y < p0[1] + .04)
            d = np.full(n, 9.0); s = np.zeros(n)
            if box.any():
                d[box], s[box] = curve_dist(x[box], y[box], pts)
            m = box & (d < .018) & (s <= gs)
            shade = .75 + .25 * np.cos(s * 9 + i)
            paint(m, code("|")[0], np.stack([45 * shade, 165 * shade, 60 * shade], -1),
                  np.clip(1 - (gs - s) / .08, 0, 1) * (gs < 1))
        bud = float(clamp((t - (T_STEM + dly * .35 + .7)) / .3))
        opn = float(smooth((t - (T_BLOOM + dly * .6)) / 1.1))
        if bud > 0:
            heads.append((hx, hy, hc, bud, opn))

    # leaves (unfurl from the bundle)
    for li, (a0, a1, a2) in enumerate(LEAVES):
        gl = float(clamp((t - (T_LEAF + li * .12)) / .6))
        if gl <= 0:
            continue
        pts = bezier(a0, a1, a2, SAMP)
        box = (x > min(a0[0], a2[0]) - .1) & (x < max(a0[0], a2[0]) + .1) & (y > a2[1] - .1) & (y < a0[1] + .1)
        if not box.any():
            continue
        d = np.full(n, 9.0); s = np.zeros(n)
        d[box], s[box] = curve_dist(x[box], y[box], pts)
        w = .058 * np.maximum(np.sin(np.pi * np.clip(s, 0, 1)), 0) ** .65 * (1 - .35 * s)
        m = box & (d < w) & (s <= gl)
        across = np.clip(d / np.maximum(w, 1e-6), 0, 1)
        lum = .45 + .45 * (1 - across) * (.8 + .2 * np.sin(s * 20))
        c = np.stack([35 + 40 * lum, 110 + 120 * lum, 45 + 40 * lum], -1)
        rib = across < .18
        paint(m, np.where(rib, code("-")[0], ramp_char(lum)), np.where(rib[:, None], [170, 240, 160], c))

    # tulip heads: 6 tepals (3 inner behind, 3 outer in front), closed egg -> open
    for hx, hy, hc, bud, opn in heads:
        r = HEAD_R * (.35 + .65 * bud)
        hc = np.array(hc, np.float32)
        u, v = (x - hx) / r, (y - hy) / r
        hb = (np.abs(u) < 2.2) & (v > -2.2) & (v < 1.3)
        if not hb.any():
            continue
        du, dv = u, .95 - v                         # from the petal base, up = +
        tepals = [  # angle (lean), length, width, brightness   (back -> front)
            (0.0, 1.66 + .08 * opn, .40, .50),
            (-(.08 + .2 * opn), 1.62, .40, .60), ((.08 + .2 * opn), 1.62, .40, .60),
            (-(.2 + .34 * opn), 1.7, .48, .85), ((.2 + .34 * opn), 1.7, .48, .85),
            (0.0, 1.66 - .06 * opn, .50, 1.0),
        ]
        for ang, ln, wd, br in tepals:
            sa, ca = math.sin(ang), math.cos(ang)
            along = du * sa + dv * ca
            acr = du * ca - dv * sa
            pv = along / ln
            # closed tulips curve in at the top (egg); open ones flare
            hw = wd * np.maximum(np.sin(np.pi * np.clip(pv, 0, 1)), 0) ** .62 * (1 + .25 * opn * pv) * (1 - (1 - opn) * .25 * pv ** 3)
            m = hb & (pv > 0) & (pv < 1) & (np.abs(acr) < hw)
            if not m.any():
                continue
            rim = np.clip((np.abs(acr) / np.maximum(hw, 1e-6) - .55) / .25, 0, 1)
            base_dark = smooth(pv / .45)
            vein = .88 + .12 * np.cos(acr * 22)
            lum = (.28 + .72 * base_dark) * vein * br
            c = hc[None] * lum[:, None]
            c = c + (np.minimum(hc * 1.25 + 40, 255) - c) * (.55 * rim * br)[:, None]
            c = c + (255 - c) * (.25 * np.clip((pv - .85) / .15, 0, 1) * opn)[:, None]
            L = np.clip(lum * (1 + .3 * rim), 0, 1)
            chv = ramp_char(.12 + .88 * L)
            # dark seam along the petal edge so overlapping petals read separately
            seam = np.abs(acr) / np.maximum(hw, 1e-6) > .8
            c = np.where(seam[:, None], c * .4, c)
            chv = np.where(seam, ramp_char(np.full(len(chv), .3)), chv)
            paint(m, chv, c)

    k = BQ[on]
    ch, col, glow = ch[on], col[on], glow[on]
    col = col + (255 - col) * (glow * .7)[:, None]
    a = np.full(len(k), fade, np.float32)
    if out_t is not None:
        o = 1 - clamp((t - (out_t + BQR[on] * .8)) / .25)
        scr = (o < 1) & (o > 0)
        ch = np.where(scr, rand_codes(SCR, len(k)), ch)
        a = a * o
    put(k, ch, col, a)


# rays behind the bouquet
RAY_C = (0.0, -.72)
_rdx, _rdy = XS - RAY_C[0], YS - RAY_C[1]
RR = np.hypot(_rdx, _rdy)
RA = np.arctan2(_rdy, _rdx)
_sa = np.abs(np.sin(RA))
RCH = np.where(_sa < .38, code("-")[0], np.where(_sa > .92, code("|")[0],
               np.where(np.sin(RA) * np.cos(RA) > 0, code("\\")[0], code("/")[0])))
RAYK = np.nonzero((RR > .55) & (RR < 1.6))[0]


def draw_rays(t, lv):
    if lv <= .01:
        return
    k = RAYK
    s = np.cos(RA[k] * 12 + .25 * math.sin(t * .6))
    m = s > .92
    k, s = k[m], s[m]
    r = RR[k]
    A = (s - .92) / .08 * (1 - (r - .55) / 1.05) * (.55 + .45 * np.sin(r * 13 - t * 4.5)) * lv
    A *= (.35 + .65 * np.abs(np.cos(RA[k]))) * np.where(YS[k] < RAY_C[1], 1, .5)
    put(k, RCH[k], [95, 150, 255], A)


# ============================== particles ==============================
sparks = []      # [x, y, vx, vy, age, life, ph]
conf = []        # [x, y, vx, vy, colour idx, glyph code, ph]
conf_loop = False


def spawn_confetti(n, x, y):
    for _ in range(n):
        conf.append([x + random.uniform(-.2, .2), y, random.uniform(-1.4, 1.4), -random.uniform(1, 2.6),
                     random.randrange(len(PAL)), int(rand_codes(CONF, 1)[0]), random.uniform(0, 6.28)])


def update_particles(dt, T):
    global sparks, conf
    for s in sparks:
        s[4] += dt
        s[0] += (s[2] + .05 * math.sin(T * 6 + s[6])) * dt
        s[1] += s[3] * dt
    sparks = [s for s in sparks if s[4] < s[5]]
    for q in conf:
        q[3] = min(q[3] + 1.6 * dt, .32)
        q[2] *= .97 ** (dt * 60)
        q[0] += (q[2] + .06 * math.sin(q[6] + q[1] * 5)) * dt
        q[1] += q[3] * dt
        if q[1] > 1.3 and conf_loop:
            q[1] = -1.3; q[0] = random.uniform(-1.45, 1.45); q[2] = 0
    conf = [q for q in conf if q[1] <= 1.3]


def draw_particles(T):
    if sparks:
        a = np.array(sparks, np.float32)
        f = a[:, 4] / a[:, 5]
        chs = np.where(f < .3, code("*")[0], np.where(f < .7, code("'")[0], code(".")[0]))
        put(cell_at(a[:, 0], a[:, 1]), chs, mix([255, 230, 130], [255, 70, 20], f), 1 - f)
    if conf:
        a = np.array(conf, np.float32)
        put(cell_at(a[:, 0], a[:, 1]), a[:, 5].astype(np.int32), PAL[a[:, 4].astype(int)],
            .55 + .45 * np.abs(np.sin(T * 4 + a[:, 6])))


# ============================== scenes ==============================
def appear(t, at, dur=.35):
    return clamp((t - at) / dur)


def scrambled(c, v):
    return mix(np.full_like(c, 255), c, v)


def noise2(x, y):
    return .5 * np.sin(x * 9.1 + y * 3.7) + .5 * np.sin(-x * 4.3 + y * 10.9)


BURN0 = 3.85
ENV_BT = BURN0 + np.hypot(ENV.x - EHX, ENV.y - EHY) * 1.8 + noise2(ENV.x, ENV.y) * .22 + ENV.r * .06
ENV_AP = .15 + np.hypot(ENV.x, ENV.y) * .5 + ENV.r * .75
HEART_D = np.hypot(XS - EHX, YS - EHY)
ARROW = ["X", "XX", "X.X", "X..X", "X...X", "X....X", "X.....X", "X..XXXX", "X.X.X", "XX..X", "X....X", ".....X"]


def draw_cursor(tx, ty, a, pressed):
    i0 = int(math.floor(tx / DX + COLS / 2)); j0 = int(math.floor(ty / DY + ROWS / 2)) + (1 if pressed else 0)
    ks, chs, cs = [], [], []
    for pj, row in enumerate(ARROW):
        for pi, ch in enumerate(row):
            if ch not in "X.":
                continue
            for d in range(2):
                i, j = i0 + pi * 2 + d, j0 + pj
                if 0 <= i < COLS and 0 <= j < ROWS:
                    ks.append(j * COLS + i)
                    chs.append(code("#" if ch == "X" else "=")[0])
                    cs.append([240, 230, 255] if ch == "X" else ([110, 70, 230] if pressed else [150, 100, 255]))
    if ks:
        put(np.array(ks), np.array(chs), np.array(cs, np.float32), a)


def render_idle(T, fade=1.0):
    pulse = abs(math.sin(T * 2.4)) ** 6
    v = appear(T, IDLE.r * .8)
    m = v > 0
    c = mix(IDLE.c, [255, 200, 220], pulse * .35)
    ch = np.where(v < 1, rand_codes(SCR, IDLE.n), IDLE.ch)
    c = np.where((v < 1)[:, None], scrambled(c, v), c)
    put(IDLE.k[m], ch[m], c[m], (v * fade * (.8 + .2 * pulse))[m])


def render_letter(t, final, T):
    out_t = None if final else 9.4
    if STATE["from_idle"] and t < .5:
        render_idle(T, 1 - t / .5)
    rays_out = 1.0 if final else 1 - float(clamp((t - out_t) / .6))
    draw_rays(t, float(clamp((t - 6.3) / 1.2)) * rays_out)
    # envelope
    v = appear(t, ENV_AP)
    u = t - ENV_BT
    m = (v > 0) & (u < 1.8)
    if m.any():
        idx = np.nonzero(m)[0]
        vv, uu, r2 = v[idx], u[idx], ENV.r2[idx]
        ch = ENV.ch[idx].copy(); c = ENV.c[idx].copy(); a = vv.copy()
        hp = ENV.p[idx] == 1
        if hp.any():
            pulse = .15 * abs(math.sin(t * 2.2)) ** 4 if t < BURN0 else 0
            flash = max(0.0, 1 - abs(t - 3.75) / .35) if 3.6 < t < 4.1 else 0
            c[hp] = mix(c[hp], WHITE, max(pulse, flash * .8))
        sc = vv < 1
        ch[sc] = rand_codes(SCR, sc.sum()); c[sc] = scrambled(c[sc], vv[sc])
        pre = (uu >= -.3) & (uu < 0)
        c[pre] = mix(c[pre], [255, 150, 60], .75 * (uu[pre] + .3) / .3)
        fl = (uu >= 0) & (uu < .3)
        if fl.any():
            ch[fl] = rand_codes(FLAME, fl.sum())
            c[fl] = mix([255, 240, 150], [255, 110, 30], uu[fl] / .3)
            a[fl] = .75 + .25 * rng.random(fl.sum())
            for j in np.nonzero(fl)[0]:
                if len(sparks) < 140 and random.random() < .012:
                    kx, ky = ENV.x[idx[j]], ENV.y[idx[j]]
                    sparks.append([kx, ky, random.uniform(-.08, .08), -random.uniform(.25, .7), 0, random.uniform(.7, 1.5), random.uniform(0, 6.28)])
        ash = uu >= .3
        if ash.any():
            e = (uu[ash] - .3) / 1.5
            ch[ash] = ASH[(r2[ash] * len(ASH)).astype(int) % len(ASH)]
            c[ash] = mix([235, 120, 50], [120, 40, 20], e)
            a[ash] = (1 - e) ** 1.5 * .85
        put(ENV.k[idx], ch, c, a)
    # tulip bouquet grows out of the ash
    if t > T_SPROUT:
        render_bouquet(t, 1.0, out_t)
    # ripple on click
    if 3.62 < t < 4.3:
        p = (t - 3.62) / .68
        rad = .62 * float(ease_out(p))
        k = np.nonzero(np.abs(HEART_D - rad) < .032)[0]
        put(k, code("o")[0], [255, 225, 245], 1 - p)
    # the big cursor
    if 2.2 < t < 4.4:
        p = float(ease((t - 2.3) / 1.2))
        tx = 1.15 + (EHX + .01 - 1.15) * p
        ty = 1.0 + (EHY + .01 - 1.0) * p
        a = float(clamp((t - 2.2) / .3)) * (1 - float(clamp((t - 4.0) / .4)))
        drift = (t - 3.9) * .3 if t > 3.9 else 0
        draw_cursor(tx + drift, ty + drift, a, 3.5 < t < 3.66)
    if t > 7.0 and ARGS.msg:
        caption(ARGS.msg)
    if out_t is not None and t > out_t:
        caption_off()


T_BURST = 3.45
BOW_REG = region(-1.5, 1.5, -.5, -.06)
WALL_L = region(-1.3, 0, -.3, .95)
WALL_R = region(0, 1.3, -.3, .95)
FRONT = region(-.16, .16, 0, 1.1)
TED_REV = 4.05 + (TEDDY.y + .95) * .55 + TEDDY.r * .4


def gift_mat(t, shape, k=None):
    k = shape.k if k is None else k
    return appear(t, .1 + np.hypot(XS[k], YS[k] - .2) * .45 + R1[k] * .7)


def box_cells(t, n):
    ch = BOX.ch[n].copy(); c = BOX.c[n].copy()
    rb = BOX.rib[n]
    if rb.any():
        w = clamp((t - (2.0 + (BOX.y[n] - GB["T"]) * 1.2)) / .25)
        c[rb] = mix(c[rb], BOX.base[n][rb], w[rb])
        sw = rb & (w > .5)
        ch[sw] = BOX.bch[n][sw]
    if 2.95 < t < T_BURST:
        g = (BOX.y[n] < GB["T"] + .18) & (rng.random(len(n)) < .3)
        ch[g] = rand_codes(SCR, g.sum()); c[g] = mix(c[g], WHITE, .5)
    return ch, c


def render_gift(t):
    global conf_loop
    # bow: untie = loops stretch sideways into streaks
    up = float(ease((t - 1.6) / 1.0)); bow_a = 1 - float(clamp((t - 2.3) / .5))
    if bow_a > 0:
        if up <= 0:
            v = gift_mat(t, BOW)
            m = v > 0
            ch = np.where(v < 1, rand_codes(SCR, BOW.n), BOW.ch)
            c = np.where((v < 1)[:, None], scrambled(BOW.c, v), BOW.c)
            put(BOW.k[m], ch[m], c[m], v[m])
        else:
            sx, sy = 1 + 7 * up * up, 1 - .82 * up
            k = BOW_REG
            sk = cell_at(XS[k] / sx, BOW_Y + (YS[k] - BOW_Y) / sy)
            n = np.where(sk >= 0, BOW.look[np.maximum(sk, 0)], -1)
            m = n >= 0
            k, n = k[m], n[m]
            ch = code("=")[0] if up > .3 else BOW.ch[n]
            put(k, ch, mix(BOW.c[n], [240, 245, 255], up * .5), bow_a * (.75 + .25 * rng.random(len(k))))
    # lid
    lift = 1.4 * float(ease_out((t - T_BURST) / .7)) if t > T_BURST else 0
    lid_a = 1 - float(clamp((t - T_BURST) / .55))
    if lid_a > 0:
        v = gift_mat(t, LIDS)
        m = v > 0
        ch = LIDS.ch.copy(); c = LIDS.c.copy()
        rb = LIDS.rib
        w = clamp((t - (1.9 + (LIDS.y - LID["T"]) * 1.2)) / .25)
        c[rb] = mix(c[rb], LIDS.base[rb], w[rb])
        if 2.95 < t < T_BURST:
            g = rng.random(LIDS.n) < .35
            ch[g] = rand_codes(SCR, g.sum()); c[g] = mix(c[g], WHITE, .5)
        sc = v < 1
        ch[sc] = rand_codes(SCR, sc.sum()); c[sc] = scrambled(c[sc], v[sc])
        put(cell_at(LIDS.x, LIDS.y - lift)[m], ch[m], c[m], (v * lid_a)[m])
    # box body, walls fall outward after the burst
    q = float(clamp((t - T_BURST - .05) / .9))
    wall_a = 1 - float(clamp((t - 4.9) / .7))
    if q <= 0:
        v = gift_mat(t, BOX)
        m = v > 0
        ch, c = box_cells(t, np.arange(BOX.n))
        sc = v < 1
        ch[sc] = rand_codes(SCR, sc.sum()); c[sc] = scrambled(c[sc], v[sc])
        put(BOX.k[m], ch[m], c[m], v[m])
    elif wall_a > 0:
        th = 1.42 * float(ease_in(q)); ph = 2.0 * float(ease_in(q))

        def wall(piv_x, sign, reg, pid):
            cs, sn = math.cos(th), math.sin(th) * sign
            dx, dy = XS[reg] - piv_x, YS[reg] - GB["B"]
            sxv = piv_x + dx * cs + dy * sn
            syv = GB["B"] - dx * sn + dy * cs
            sk = cell_at(sxv, syv)
            n = np.where(sk >= 0, BOX.look[np.maximum(sk, 0)], -1)
            ok = n >= 0
            ok[ok] &= BOX.p[n[ok]] == pid
            k, n = reg[ok], n[ok]
            ch, c = box_cells(t, n)
            c = mix(c, [120, 40, 80], .35 * q)
            fadem = R1[k] > wall_a
            if wall_a < 1:
                ch[fadem] = rand_codes(SCR, fadem.sum())
            put(k, ch, c, wall_a * np.where(R1[k] < wall_a + .2, 1, .4))

        wall(GB["L"], -1, WALL_L, 2)
        wall(GB["R"], 1, WALL_R, 3)
        cp = math.cos(ph)
        if abs(cp) > .05:
            reg = FRONT
            sy = GB["B"] - (GB["B"] - YS[reg]) / cp
            sk = cell_at(XS[reg], sy)
            n = np.where(sk >= 0, BOX.look[np.maximum(sk, 0)], -1)
            ok = n >= 0
            ok[ok] &= BOX.p[n[ok]] == 4
            k, n = reg[ok], n[ok]
            ch, c = box_cells(t, n)
            if cp < 0:
                c = mix(c, [110, 35, 70], .5)
            put(k, ch, c, wall_a)
    # burst streaks
    if T_BURST < t < T_BURST + .8:
        p = (t - T_BURST) / .8
        L = 1.4 * float(ease_out(p))
        ks, chs = [], []
        for i in range(9):
            ang = -math.pi * (.12 + .76 * i / 8)
            sa = abs(math.sin(ang))
            ch = "|" if sa > .92 else "-" if sa < .38 else ("/" if math.cos(ang) > 0 else "\\")
            s = max(.15, L - .55)
            while s < L:
                ks.append(int(cell_at(math.cos(ang) * s, GB["T"] + math.sin(ang) * s)))
                chs.append(code(ch)[0])
                s += DY * .6
        put(np.array(ks), np.array(chs), [235, 235, 255], (1 - p) * .9)
    # teddy settles out of the confetti cloud (top first)
    cloud = (t >= TED_REV - .75) & (t < TED_REV) & (TEDDY.r2 < .6)
    if cloud.any():
        put(TEDDY.k[cloud], rand_codes(CONF, cloud.sum()), PAL[rng.integers(0, len(PAL), cloud.sum())], .75)
    done = t >= TED_REV
    if done.any():
        v = clamp((t - TED_REV[done]) / .3)
        c = TEDDY.c[done].copy()
        if t > 6.2:
            hp = TEDDY.p[done] == 1
            c[hp] = mix(c[hp], [255, 160, 170], .2 * abs(math.sin(t * 2)) ** 4)
        ch = np.where(v < .5, rand_codes(SCR, done.sum()), TEDDY.ch[done])
        put(TEDDY.k[done], ch, mix(np.full_like(c, 255), c, v), 1)
    if t >= T_BURST and not STATE["burst"]:
        STATE["burst"] = True
        spawn_confetti(220, 0, GB["T"])
        conf_loop = True
    if t > 6.6 and ARGS.msg2:
        caption(ARGS.msg2)


# ============================== timeline ==============================
STATE = {"mode": "idle", "seq": [], "si": 0, "st": 0.0, "from_idle": False, "burst": False}
CAP = {"text": "", "shown": 0.0, "a": 0.0, "on": False}
MIDT = {"text": "", "a": 0.0, "shown": 0.0}


def caption(text):
    if CAP["text"] != text:
        CAP["text"] = text; CAP["shown"] = 0.0
    CAP["on"] = True


def caption_off():
    CAP["on"] = False


def start():
    global conf_loop
    STATE["from_idle"] = STATE["mode"] == "idle"
    STATE["mode"] = "run"; STATE["burst"] = False; conf_loop = False
    caption_off()
    if ARGS.scene == "flowers":
        STATE["seq"] = [("letter", math.inf)]
    elif ARGS.scene == "teddy":
        STATE["seq"] = [("gift", math.inf)]
    else:
        STATE["seq"] = [("letter", 10.3), ("mid", 1.9), ("gift", math.inf)]
    STATE["si"] = 0; STATE["st"] = 0.0


def on_tap():
    seq = STATE["seq"]
    if STATE["mode"] == "idle" or (seq and seq[STATE["si"]][1] == math.inf and STATE["st"] > 8):
        start()


def step(dt, T):
    clear_buf()
    MIDT["a"] = 0
    if STATE["mode"] == "idle":
        render_idle(T)
    else:
        STATE["st"] += dt
        if STATE["st"] >= STATE["seq"][STATE["si"]][1]:
            STATE["si"] += 1; STATE["st"] = 0.0; STATE["from_idle"] = False; caption_off()
        name, dur = STATE["seq"][STATE["si"]]
        st = STATE["st"]
        if name == "letter":
            render_letter(st, dur == math.inf, T)
        elif name == "mid":
            MIDT["text"] = ARGS.mid
            MIDT["a"] = float(clamp(st / .3)) * (1 - float(clamp((st - 1.5) / .35)))
            MIDT["shown"] = min(len(ARGS.mid), st * 22)
        else:
            render_gift(st)
    update_particles(dt, T)
    draw_particles(T)
    if CAP["on"]:
        CAP["shown"] = min(len(CAP["text"]), CAP["shown"] + dt * 14)
    CAP["a"] += ((1 if CAP["on"] else 0) - CAP["a"]) * min(1, dt * 4)
    if not CAP["on"] and CAP["a"] < .01:
        CAP["text"] = ""


# ============================== rendering (pygame) ==============================
def pick_font(names):
    """first installed monospace font whose file really matches the name (no silent fallbacks)"""
    for nm in names:
        path = pygame.font.match_font(nm, bold=True) or pygame.font.match_font(nm)
        if path and nm[:5] in os.path.basename(path).lower().replace(" ", ""):
            return path
    return pygame.font.match_font("monospace")


class Renderer:
    def __init__(self, w, h):
        self.glyphs = {}
        self.resize(w, h)
        self.stars = [(random.random(), random.random(), random.choice(".+*'"), random.uniform(.4, 1.8),
                       random.uniform(0, 6.28)) for _ in range(160)]

    def resize(self, w, h):
        self.W, self.H = w, h
        self.S = min(w / 1.95, h / 2.62)
        self.CX, self.CY = w / 2, h / 2
        size = max(6, int(round(DY * self.S * .95)))
        self.font = pygame.font.Font(pick_font(["consolas", "cascadiamono", "menlo", "dejavusansmono", "couriernew"]), size)
        self.font.set_bold(True)
        self.cap_font = pygame.font.SysFont("couriernew,dejavusansmono,consolas", max(15, int(DY * self.S * 1.7)))
        self.mid_font = pygame.font.SysFont("couriernew,dejavusansmono,consolas", max(18, int(DY * self.S * 2.1)))
        self.small_font = pygame.font.SysFont("couriernew,dejavusansmono,consolas", max(12, int(DY * self.S * 1.2)))
        self.glyphs.clear()
        gw, gh = self.font.size("M")
        self.ox = (self.CX + XS * self.S - gw / 2).astype(int)
        self.oy = (self.CY + YS * self.S - gh / 2).astype(int)
        self.scene = pygame.Surface((w, h))

    def glyph(self, code_, r, g, b):
        key = (code_, r, g, b)
        s = self.glyphs.get(key)
        if s is None:
            if len(self.glyphs) > 40000:
                self.glyphs.clear()
            s = self.font.render(CHARS[code_], True, (r, g, b))
            self.glyphs[key] = s
        return s

    def draw(self, screen, T):
        sc = self.scene
        sc.fill(BG)
        for (sx, sy, ch, sp, ph) in self.stars:
            a = .08 + .8 * abs(math.sin(T * sp + ph)) ** 6
            sc.blit(self.glyph(code(ch)[0], int(200 * a) // 8 * 8, int(210 * a) // 8 * 8, int(255 * a) // 8 * 8),
                    (int(sx * self.W), int(sy * self.H)))
        idx = np.nonzero(BA > .03)[0]
        if len(idx):
            col = np.clip(BRGB[idx], 0, 255).astype(int) // 6 * 6
            sparkle = R2[idx] > .975
            if sparkle.any():
                f = (np.maximum(0, np.sin(T * 2.5 + R1[idx] * 60)) ** 8 * BA[idx])
                col = np.where(sparkle[:, None], (col + (255 - col) * f[:, None]).astype(int) // 6 * 6, col)
            chs = BCH[idx]
            ox, oy = self.ox[idx], self.oy[idx]
            g = self.glyph
            sc.blits([(g(int(c_), int(r), int(gg), int(b)), (int(x), int(y)))
                      for c_, (r, gg, b), x, y in zip(chs, col, ox, oy)], doreturn=False)
        # captions
        if CAP["text"] and CAP["a"] > .01:
            s = CAP["text"][:int(CAP["shown"])]
            if CAP["shown"] < len(CAP["text"]) and math.sin(T * 10) > 0:
                s += "_"
            self.text(sc, self.cap_font, s, (255, 195, 225), CAP["a"], self.CY + 1.12 * self.S)
        if MIDT["a"] > .01:
            self.text(sc, self.mid_font, MIDT["text"][:int(MIDT["shown"])], (255, 205, 230), MIDT["a"], self.CY)
        if STATE["mode"] == "idle":
            self.text(sc, self.cap_font, f"for {ARGS.to} ♥", (255, 200, 228), .95, self.CY - .62 * self.S)
            self.text(sc, self.cap_font, "click to open", (220, 210, 255), .45 + .45 * math.sin(T * 3), self.CY + .55 * self.S)
        elif STATE["seq"][STATE["si"]][1] == math.inf and STATE["st"] > 10 and not (ARGS.auto or ARGS.record):
            self.text(sc, self.small_font, "click to replay", (200, 190, 240), .35, self.H - 30)
        # glow: blur by down/up-scaling, then add on top
        screen.blit(sc, (0, 0))
        if ARGS.glow <= 0:
            return
        small = pygame.transform.smoothscale(sc, (max(1, self.W // 6), max(1, self.H // 6)))
        small = pygame.transform.smoothscale(small, (self.W, self.H))
        g = int(255 * min(1.0, ARGS.glow))
        small.fill((g, g, g), special_flags=pygame.BLEND_RGB_MULT)
        screen.blit(small, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    def text(self, surf, font, s, rgb, a, y):
        if not s or a <= .01:
            return
        img = font.render(s, True, tuple(int(v * min(1, a)) for v in rgb))
        surf.blit(img, (int(self.CX - img.get_width() / 2), int(y - img.get_height() / 2)))


def make_dpi_aware():
    """Stop Windows from stretching (blurring) the window on 125%/150% display scaling."""
    if os.name != "nt":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def main():
    recording = bool(ARGS.record)
    if recording:
        os.makedirs(ARGS.record, exist_ok=True)
    make_dpi_aware()
    pygame.init()
    info = pygame.display.Info()
    if ARGS.size:
        w, h = (int(v) for v in ARGS.size.lower().split("x"))
    elif recording:
        w, h = 1080, 1920                                   # IG Reels resolution
    else:
        h = int(info.current_h * .88) if info.current_h > 0 else 960
        w = int(h * 9 / 16)
    flags = pygame.RESIZABLE
    # when recording, draw at full size off-screen and show a scaled-down preview window
    if recording:
        ph = min(h, int(info.current_h * .85)) if info.current_h > 0 else 960
        pw = int(ph * w / h)
        screen = pygame.display.set_mode((pw, ph))
        target = pygame.Surface((w, h))
    else:
        screen = pygame.display.set_mode((w, h), flags)
        target = screen
    pygame.display.set_caption("For You")
    ren = Renderer(w, h)
    clock = pygame.time.Clock()
    if ARGS.auto or recording:
        start()
    T, frame, fullscreen = 0.0, 0, False
    win_size = (w, h)
    running = True
    while running:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.VIDEORESIZE and not fullscreen and not recording:
                screen = pygame.display.set_mode((e.w, e.h), flags)
                target = screen
                ren.resize(e.w, e.h)
            elif e.type == pygame.MOUSEBUTTONDOWN:
                on_tap()
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    running = False
                elif e.key in (pygame.K_SPACE, pygame.K_RETURN):
                    on_tap()
                elif e.key == pygame.K_f and not recording:
                    fullscreen = not fullscreen
                    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN) if fullscreen else pygame.display.set_mode(win_size, flags)
                    target = screen
                    ren.resize(*screen.get_size())
        dt = 1 / 30 if recording else min(.05, clock.tick(60) / 1000)
        T += dt
        step(dt, T)
        ren.draw(target, T)
        if recording:
            pygame.transform.smoothscale(target, screen.get_size(), screen)
            pygame.image.save(target, os.path.join(ARGS.record, f"frame_{frame:05d}.png"))
            frame += 1
            if T >= ARGS.seconds:
                running = False
        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    main()
