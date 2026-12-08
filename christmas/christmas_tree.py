#!/usr/bin/env python3
"""
ASCII Christmas Tree — a 3D point-cloud tree drawn with text characters (Python + pygame + numpy)

  snow settles on the ground -> the tree grows from the bottom up -> a gold garland winds down ->
  baubles pop in -> fairy lights twinkle on -> presents appear -> the star bursts on top -> a message types out

Install once:   pip install pygame numpy
Run:            python christmas_tree.py
Options:        --msg "Merry Christmas"  --msg2 "2026!!"  --to Ana  --spin 0.35  --glow 0..1  --shine 0..2  --size 720x1280  --rows 96
                --record frames   full 1080x1920 PNG frames at 30 fps for making a video
Keys:           Space = pause,  R = restart,  F = fullscreen,  Esc = quit
"""
import argparse
import math
import os
import random

import numpy as np
import pygame

ap = argparse.ArgumentParser()
ap.add_argument("--msg", default="Merry Christmas", help="big first line")
ap.add_argument("--msg2", default="2026!!", help="big second line")
ap.add_argument("--to", default="", help="adds a name to the second line")
ap.add_argument("--spin", type=float, default=.35, help="turntable speed (radians / second)")
ap.add_argument("--glow", type=float, default=.45, help="glow strength 0..1")
ap.add_argument("--shine", type=float, default=1.0, help="extra gold glow / shine 0..2")
ap.add_argument("--size", default="", help="window size, e.g. 720x1280 (default: fits your screen, 9:16)")
ap.add_argument("--rows", type=int, default=96, help="character rows (detail level)")
ap.add_argument("--record", default="", help="folder to save PNG frames (30 fps, 1080x1920)")
ap.add_argument("--seconds", type=float, default=21, help="length when recording")
ARGS = ap.parse_args()
LINES = [ln for ln in (ARGS.msg, (f"{ARGS.to}  " if ARGS.to else "") + ARGS.msg2) if ln]

TAU = 2 * math.pi
rng = np.random.default_rng(11)

# ---------------------------------------------------------------- timeline (seconds)
T_GROUND = (0.3, 1.5)
T_GROW = (1.2, 6.0)
T_GARLAND = (5.9, 8.0)
T_BALLS = (7.7, 9.6)
T_LIGHTS = (9.2, 11.0)
T_GIFTS = (10.6, 12.4)
T_STAR = 12.4            # rays start, star flashes ~0.6 s later
T_MSG = 13.6

# ---------------------------------------------------------------- tree geometry (y is up)
GROUND, Y0, Y1 = -1.22, -.92, 1.02     # ground, bottom of the foliage, tip of the foliage

NEEDLE, TRUNK, TINSEL, BALL, LIGHT, GIFT, RIBBON, SNOWG, INNER = range(9)
WHITE = np.array([245, 248, 255.])
GOLD = np.array([255, 196, 80.])
RED = np.array([230, 38, 50.])


def envelope(y):
    """radius of the tree silhouette at height y"""
    u = np.clip((y - Y0) / (Y1 - Y0), 0, 1)
    return .82 * (1 - u) ** 1.08 + .015


def grow_time(y):
    return T_GROW[0] + (T_GROW[1] - T_GROW[0]) * np.clip((y - GROUND) / (Y1 - GROUND), 0, 1)


def unit(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9)


def fib_sphere(n):
    i = np.arange(n) + .5
    phi = np.arccos(1 - 2 * i / n)
    th = math.pi * (1 + 5 ** .5) * i
    return np.stack([np.cos(th) * np.sin(phi), np.cos(phi), np.sin(th) * np.sin(phi)], 1)


class Cloud:
    """All the points of the scene: position, normal, colour, appear time, kind, ..."""

    def __init__(self):
        self.parts = []

    def add(self, p, n, col, kind, t0, base=1.0, phase=None, centre=None, pop=False):
        m = len(p)
        col = np.broadcast_to(np.asarray(col, np.float32), (m, 3))
        self.parts.append(dict(
            p=np.asarray(p, np.float32), n=unit(np.asarray(n, np.float32)), col=col.astype(np.float32),
            kind=np.full(m, kind, np.int8), t0=np.broadcast_to(np.asarray(t0, np.float32), (m,)).astype(np.float32),
            base=np.broadcast_to(np.asarray(base, np.float32), (m,)).astype(np.float32),
            phase=(rng.random(m) * TAU if phase is None else np.broadcast_to(phase, (m,))).astype(np.float32),
            centre=(np.asarray(p, np.float32) if centre is None else np.broadcast_to(np.asarray(centre, np.float32), (m, 3))).astype(np.float32),
            pop=np.full(m, pop, bool)))

    def done(self):
        for key in self.parts[0]:
            setattr(self, key, np.concatenate([d[key] for d in self.parts]))
        self.size = len(self.p)


def build():
    q = Cloud()
    tips = []

    # snowy ground: a disc that spreads out from the trunk
    m = 5200
    r = 1.25 * np.sqrt(rng.random(m)); a = rng.random(m) * TAU
    y = GROUND + .012 * np.sin(r * 23 + a * 3) + .006 * rng.normal(0, 1, m)
    p = np.stack([np.cos(a) * r, y, np.sin(a) * r], 1)
    nrm = np.stack([.15 * rng.normal(0, 1, m), np.ones(m), .15 * rng.normal(0, 1, m)], 1)
    t0 = T_GROUND[0] + (T_GROUND[1] - T_GROUND[0]) * r / 1.25
    q.add(p, nrm, np.array([215, 225, 245.]), SNOWG, t0, base=.85 * rng.uniform(.75, 1.05, m))

    # trunk
    m = 1600
    y = GROUND + rng.random(m) * (Y0 + .12 - GROUND); a = rng.random(m) * TAU
    nrm = np.stack([np.cos(a), np.zeros(m), np.sin(a)], 1)
    stripes = .7 + .3 * (np.sin(a * 26 + y * 7) > 0)
    q.add(nrm * .085 + np.stack([np.zeros(m), y, np.zeros(m)], 1), nrm,
          np.array([120, 72, 40.]) * stripes[:, None], TRUNK, grow_time(y))

    # dark core so you never see through the branches
    m = 6500
    y = Y0 + (Y1 - .08 - Y0) * rng.random(m); a = rng.random(m) * TAU
    rr = .55 * envelope(y)
    q.add(np.stack([np.cos(a) * rr, y, np.sin(a) * rr], 1), np.stack([np.cos(a), np.full(m, .35), np.sin(a)], 1),
          np.array([22, 80, 34.]), INNER, grow_time(y), base=.7)

    # foliage: tiers of drooping fronds, longer and fuller towards the bottom
    tiers = 26
    for i in range(tiers):
        y = Y0 + .02 + (Y1 - .07 - Y0) * (i / (tiers - 1)) ** .95
        u = (y - Y0) / (Y1 - Y0)
        reach = float(envelope(y)) + .06
        fronds = int(7 + 11 * (1 - u))
        spin0 = rng.random() * TAU
        for f in range(fronds):
            a = spin0 + TAU * (f + .35 * rng.random()) / fronds
            L = reach * rng.uniform(.82, 1.06)
            m = int(30 + 300 * L)
            s = rng.random(m) ** .7                       # 0 at the trunk .. 1 at the tip
            r = s * L
            w = (.02 + .085 * s) * rng.normal(0, 1, m)      # sideways spread of the needles
            ca, sa = math.cos(a), math.sin(a)
            yy = y + .05 * r - .26 * r * r + .014 * rng.normal(0, 1, m)
            p = np.stack([ca * r - sa * w, yy, sa * r + ca * w], 1)
            nrm = np.stack([ca * .8 - sa * .3 * np.sign(w), .55 + .35 * rng.random(m), sa * .8 + ca * .3 * np.sign(w)], 1)
            nrm += .3 * rng.normal(0, 1, (m, 3))
            shade = (.3 + .7 * s ** 1.3) * rng.uniform(.75, 1.1, m)
            snow = (s > .45) & (rng.random(m) < .07 * s) & (unit(nrm)[:, 1] > .45)
            green = np.array([28, 118, 44.]) + rng.random((m, 1)) * np.array([30, 95, 34.])
            col = np.where(snow[:, None], WHITE, green)
            q.add(p, nrm, col, NEEDLE, grow_time(y) + .4 * s, base=np.where(snow, 1.0, shade))
            Lt = .93 * L
            tips.append((ca * Lt, y + .05 * Lt - .26 * Lt * Lt, sa * Lt))

    # gold tinsel garland, winding down in drooping swags
    n = 2400
    u = np.linspace(0, 1, n)
    yg = Y1 - .14 - (Y1 - Y0 - .32) * u
    ag = TAU * 3.4 * u + 1.3
    swag = -.065 * np.abs(np.sin(ag * 2.5))
    rg = envelope(yg) + .065
    line = np.stack([np.cos(ag) * rg, yg + swag, np.sin(ag) * rg], 1)
    for _ in range(4):
        nrm = np.stack([np.cos(ag), np.full(n, .4), np.sin(ag)], 1) + .5 * rng.normal(0, 1, (n, 3))
        q.add(line + .014 * rng.normal(0, 1, line.shape), nrm, GOLD, TINSEL,
              T_GARLAND[0] + u * (T_GARLAND[1] - T_GARLAND[0]))

    # baubles: red, gold and silver balls that pop in
    sphere = fib_sphere(150)
    palette = [RED, GOLD, RED, np.array([215, 220, 235.]), RED, np.array([70, 120, 245.])]
    for k in range(32):
        u = (k + rng.random()) / 32
        y = Y0 + .1 + u * (Y1 - Y0 - .4)
        a = k * 2.39996 + rng.random() * .4
        c = np.array([math.cos(a) * float(envelope(y)), y - .03, math.sin(a) * float(envelope(y))])
        rad = .052 + .03 * (1 - u)
        q.add(c + sphere * rad, sphere, palette[k % len(palette)], BALL,
              T_BALLS[0] + rng.random() * (T_BALLS[1] - T_BALLS[0]), centre=c, pop=True)

    # fairy lights on the branch tips
    tips = np.array(tips)
    pick = rng.choice(len(tips), min(170, len(tips)), replace=False)
    bulb = fib_sphere(14)
    colours = [np.array([255, 205, 115.])] * 6 + [np.array([255, 90, 90.]), np.array([110, 180, 255.]), np.array([130, 255, 150.]), WHITE]
    for c in tips[pick]:
        q.add(c + bulb * .028, bulb, random.choice(colours), LIGHT,
              T_LIGHTS[0] + rng.random() * (T_LIGHTS[1] - T_LIGHTS[0]), centre=c, phase=float(rng.random() * TAU))

    # presents: boxes with a crossed ribbon and a bow
    gifts = [  # angle, distance, w, h, d, turn, body, ribbon
        (.35, .9, .30, .22, .26, .4, RED, GOLD), (1.45, .95, .24, .3, .24, .9, np.array([60, 105, 235.]), WHITE),
        (2.55, .88, .32, .18, .26, .2, GOLD, RED), (3.65, .95, .22, .26, .22, .7, np.array([235, 235, 245.]), RED),
        (4.7, .9, .28, .2, .28, .1, np.array([40, 150, 70.]), RED), (5.6, .98, .2, .16, .2, .5, np.array([170, 80, 220.]), GOLD),
    ]
    loop = fib_sphere(70)
    for g, (a, dist, w, h, d, turn, body, rib) in enumerate(gifts):
        areas = np.array([w * d, h * d, h * d, h * w, h * w])
        m = int(5200 * areas.sum())
        face = rng.choice(5, m, p=areas / areas.sum())
        fa, fb = rng.random(m) - .5, rng.random(m) - .5
        lx = np.select([face == 0, face == 1, face == 2], [fa * w, np.full(m, w / 2), np.full(m, -w / 2)], fa * w)
        ly = np.where(face == 0, h, (fb + .5) * h)
        lz = np.select([face == 0, face <= 2, face == 3], [fb * d, fa * d, np.full(m, d / 2)], np.full(m, -d / 2))
        nl = np.array([[0, 1, 0], [1, 0, 0], [-1, 0, 0], [0, 0, 1], [0, 0, -1.]])[face]
        on_x, on_z = np.abs(lx) < .024, np.abs(lz) < .024
        band = np.select([face == 0, face <= 2], [on_x | on_z, on_z], on_x)
        cs, sn = math.cos(turn), math.sin(turn)
        rot = lambda v: np.stack([v[:, 0] * cs - v[:, 2] * sn, v[:, 1], v[:, 0] * sn + v[:, 2] * cs], 1)
        centre = np.array([math.cos(a) * dist, GROUND, math.sin(a) * dist])
        pts = rot(np.stack([lx, ly, lz], 1)) + centre
        t0 = T_GIFTS[0] + g * (T_GIFTS[1] - T_GIFTS[0]) / len(gifts)
        cols = np.where(band[:, None], rib, body * rng.uniform(.85, 1.05, (m, 1)))
        q.add(pts, rot(nl), cols, GIFT, t0, centre=centre + [0, h / 2, 0], pop=True)
        for sx in (-1, 1):                                   # bow: two small loops on top
            bow = loop * [.05, .03, .025] + [sx * .045, h + .025, 0]
            q.add(rot(bow) + centre, rot(loop), rib, RIBBON, t0 + .15, centre=centre + [0, h, 0], pop=True)
    q.done()
    c = q.col
    goldish = (c[:, 0] > 200) & (c[:, 1] > 140) & (c[:, 1] < 225) & (c[:, 2] < 130)
    q.metal = goldish & np.isin(q.kind, [TINSEL, BALL, RIBBON, GIFT])
    return q


# ---------------------------------------------------------------- 2D grid + rendering
class Grid:
    def __init__(self, W, H, rows):
        self.W, self.H, self.rows = W, H, rows
        self.ch_h = H / rows
        self.ch_w = self.ch_h * .6
        self.cols = int(W / self.ch_w)
        self.n = self.cols * self.rows
        self.code = np.zeros(self.n, np.int32)
        self.rgb = np.zeros((self.n, 3), np.float32)
        self.on = np.zeros(self.n, bool)
        self.shine = np.zeros(self.n, bool)      # gold + lights get an extra warm bloom
        # world -> grid projection
        self.sy = rows * .6 / 2.45
        self.sx = self.sy * self.ch_h / self.ch_w
        self.cy = rows * .41
        self.cx = self.cols / 2

    def clear(self):
        self.on[:] = False
        self.shine[:] = False

    def put(self, idx, code, rgb, only_empty=False, shine=False):
        idx = np.asarray(idx)
        if only_empty:
            keep = ~self.on[idx]
            idx, code, rgb = idx[keep], np.asarray(code)[keep] if np.ndim(code) else code, np.asarray(rgb)[keep] if np.ndim(rgb) == 2 else rgb
        self.code[idx] = code
        self.rgb[idx] = rgb
        self.on[idx] = True
        self.shine[idx] = shine


CHARS = [" "]
_CODE = {" ": 0}


def code(s):
    out = []
    for ch in s:
        if ch not in _CODE:
            _CODE[ch] = len(CHARS); CHARS.append(ch)
        out.append(_CODE[ch])
    return np.array(out, np.int32)


RAMP = {NEEDLE: code(" .:-=+xv*%#&W@"), INNER: code(" .:-=+xv*%"), TRUNK: code(" .:|!I#"),
        TINSEL: code(" .~=~*@"), BALL: code(" .oO0@@"), LIGHT: code(" .*oO@"), GIFT: code(" .:=+#%@"),
        RIBBON: code(" .:~*@"), SNOWG: code(" .:-~=")}
SNOW_CH = code(".'*+.")
SPARK = code("*")[0]
# metallic gold: deep amber in shadow -> rich gold -> pale gold -> white-hot highlight
_GS = np.array([0, .3, .6, .85, 1.1, 1.5])
_GC = np.array([[60, 30, 4], [150, 92, 14], [238, 168, 38], [255, 214, 95], [255, 242, 185], [255, 255, 248.]])


def gold_metal(v):
    v = np.clip(np.asarray(v, np.float32), 0, 1.5)
    return np.stack([np.interp(v, _GS, _GC[:, c]) for c in range(3)], -1)

LIGHT_DIR = unit(np.array([-.45, .6, .65]))
TILT = .22


def render(q, g, t, angle):
    g.clear()
    # background sky
    sky = g.sky
    tw = .25 + .55 * np.abs(np.sin(t * g.sky_sp + g.sky_ph)) ** 6
    g.put(sky, g.sky_code, (np.array([150, 160, 200.]) * tw[:, None]))

    vis = t >= q.t0
    if vis.any():
        idx = np.nonzero(vis)[0]
        p, n, col = q.p[idx], q.n[idx], q.col[idx]
        age = t - q.t0[idx]
        kind = q.kind[idx]
        # pop-in (baubles, presents, bulbs): overshoot then settle
        popm = q.pop[idx]
        if popm.any():
            a = np.clip(age[popm] / .35, 0, 1)
            sc = 1 + 1.7 * (a - 1) ** 3 + .7 * (a - 1) ** 2
            c0 = q.centre[idx][popm]
            p = p.copy(); p[popm] = c0 + (p[popm] - c0) * np.maximum(sc, 0)[:, None]
        # turntable
        cs, sn = math.cos(angle), math.sin(angle)
        X = p[:, 0] * cs + p[:, 2] * sn; Z = -p[:, 0] * sn + p[:, 2] * cs; Y = p[:, 1]
        nx = n[:, 0] * cs + n[:, 2] * sn; nz = -n[:, 0] * sn + n[:, 2] * cs; ny = n[:, 1]
        ce, se = math.cos(TILT), math.sin(TILT)              # camera looks down slightly
        Y, Z = Y * ce - Z * se, Z * ce + Y * se
        ny, nz = ny * ce - nz * se, nz * ce + ny * se
        lam = np.clip(nx * LIGHT_DIR[0] + ny * LIGHT_DIR[1] + nz * LIGHT_DIR[2], 0, 1)
        lum = q.base[idx] * (.3 + .8 * lam)
        # highlights on shiny things
        shiny = (kind == BALL) | (kind == TINSEL) | (kind == RIBBON)
        hx, hy, hz = unit(LIGHT_DIR + np.array([0, 0, 1.]))
        spec = np.clip(nx * hx + ny * hy + nz * hz, 0, 1) ** 24
        lum = np.where(shiny, lum + .8 * spec, lum)
        tins = kind == TINSEL
        lum[tins] *= .75 + .6 * np.maximum(0, np.sin(t * 6 + q.phase[idx][tins] * 7)) ** 6
        lit = kind == LIGHT
        lum[lit] = .55 + .45 * (.5 + .5 * np.sin(t * 4 + q.phase[idx][lit]))
        # fresh points flash white: the growing edge of the tree glows
        fresh = np.clip(1 - age / .3, 0, 1)
        rgb = col * np.clip(lum, 0, 1.3)[:, None]
        forced = np.zeros(len(idx), np.int32)
        met = q.metal[idx]
        if met.any():
            # gold: metallic colour ramp + a glint sweeping up the tree + random sparkles
            band = (t * .5) % 2.9 - 1.5
            d = (Y[met] + .45 * X[met]) - band
            v = lum[met] * 1.1 + .95 * np.exp(-(d / .1) ** 2)
            spark = np.maximum(0, np.sin(t * 2.3 + q.phase[idx][met] * 13)) ** 60
            v = v + 1.3 * spark
            rgb[met] = gold_metal(v)
            lum[met] = np.clip(v, 0, 1)
            fm = np.zeros(met.sum(), np.int32); fm[spark > .55] = SPARK
            forced[met] = fm
        rgb = rgb + (255 - rgb) * (fresh * .8)[:, None]
        lum = np.maximum(lum, fresh)
        glowy = met | (kind == LIGHT)
        # project to the grid, nearest point wins
        cc = np.floor(g.cx + X * g.sx).astype(int)
        rr = np.floor(g.cy - Y * g.sy).astype(int)
        ok = (cc >= 0) & (cc < g.cols) & (rr >= 0) & (rr < g.rows)
        cell = rr[ok] * g.cols + cc[ok]
        order = np.argsort(Z[ok], kind="stable")
        cell, kk, ll, rgb = cell[order], kind[ok][order], lum[ok][order], rgb[ok][order]
        fo, gw = forced[ok][order], glowy[ok][order]
        ch = np.zeros(len(cell), np.int32)
        for kd, ramp in RAMP.items():
            m = kk == kd
            if m.any():
                ch[m] = ramp[np.clip(np.rint(ll[m] * (len(ramp) - 1)), 1, len(ramp) - 1).astype(int)]
        ch = np.where(fo > 0, fo, ch)
        g.put(cell, ch, np.clip(rgb, 0, 255), shine=gw)

    draw_star(g, t)
    # falling snow (behind the tree)
    g.snow_y += g.snow_v * g.dt
    g.snow_x += np.sin(t * .8 + g.snow_ph) * .02
    wrap = g.snow_y >= g.rows
    g.snow_y[wrap] = 0; g.snow_x[wrap] = rng.random(wrap.sum()) * g.cols
    sc = np.clip(g.snow_x.astype(int), 0, g.cols - 1); sr = np.clip(g.snow_y.astype(int), 0, g.rows - 1)
    g.put(sr * g.cols + sc, g.snow_c, WHITE * g.snow_b[:, None], only_empty=True)
    draw_message(g, t)


def text_cells(g, text, max_cols, max_rows, top_row):
    """Render text with a real font, then sample it onto the character grid -> big block letters."""
    fnt = pygame.font.Font(pick_font(["arialblack", "segoeuiblack", "impact", "dejavusans", "consolas"]), 160)
    fnt.set_bold(True)
    surf = fnt.render(text, True, (255, 255, 255))
    a = pygame.surfarray.array_alpha(surf).T.astype(np.float32) / 255 if surf.get_flags() & pygame.SRCALPHA \
        else pygame.surfarray.array3d(surf).mean(-1).T / 255
    hpx, wpx = a.shape
    # size so it fits both limits, keeping the letter shape (cells are taller than wide)
    asp = g.ch_h / g.ch_w
    cols = min(max_cols, int(max_rows * wpx / hpx * asp))
    rows = max(3, int(round(cols * hpx / wpx / asp)))
    ys = (np.arange(rows) + .5) * hpx / rows
    xs = (np.arange(cols) + .5) * wpx / cols
    yy, xx = np.meshgrid(ys.astype(int), xs.astype(int), indexing="ij")
    cover = np.zeros((rows, cols), np.float32)
    for oy in (-.25, 0, .25):                              # small supersample for clean edges
        for ox in (-.25, 0, .25):
            cy = np.clip((yy + oy * hpx / rows).astype(int), 0, hpx - 1)
            cx = np.clip((xx + ox * wpx / cols).astype(int), 0, wpx - 1)
            cover += a[cy, cx]
    cover /= 9
    r, c = np.nonzero(cover > .42)
    c0 = (g.cols - cols) // 2
    rr, cc = r + top_row, c + c0
    ok = (rr >= 0) & (rr < g.rows) & (cc >= 0) & (cc < g.cols)
    edge = cover[r, c] < .8
    return dict(idx=(rr * g.cols + cc)[ok], u=(c / max(cols - 1, 1))[ok], v=(r / max(rows - 1, 1))[ok],
                edge=edge[ok], rows=rows)


def draw_message(g, t):
    if t < T_MSG or not g.msg:
        return
    for li, m in enumerate(g.msg):
        start = T_MSG + li * .7
        if t < start:
            continue
        reveal = (t - start) / 1.1                          # types on from left to right
        on = m["u"] <= reveal
        if not on.any():
            continue
        idx, u, v, edge = m["idx"][on], m["u"][on], m["v"][on], m["edge"][on]
        front = np.clip(1 - (reveal - u) / .08, 0, 1)        # white flash at the typing edge
        band = (t * .55) % 2.4 - .7                          # glint sliding across the letters
        glint = np.exp(-(((u + .35 * v) - band) / .07) ** 2)
        spark = np.maximum(0, np.sin(t * 2.1 + idx * 1.7)) ** 80
        if li == 0:                                          # shining gold
            val = .82 + .35 * (1 - v) + .9 * glint + 1.2 * spark
            rgb = gold_metal(val)
        else:                                                # glossy red with gold sparkle
            k = (.75 + .35 * (1 - v) + .6 * glint)[:, None]
            rgb = np.clip(np.array([235, 30, 50.]) * k + np.array([255, 200, 120.]) * (.5 * glint + spark)[:, None], 0, 255)
        rgb = rgb + (255 - rgb) * front[:, None]
        ch = np.where(spark > .6, SPARK, np.where(edge, code("#")[0], code("@")[0]))
        g.put(idx, ch, rgb, shine=True)


def star_polygon(R, r, rot=-math.pi / 2):
    """10 corners of a five-pointed star (outer radius R, inner radius r)"""
    k = np.arange(10)
    rad = np.where(k % 2 == 0, R, r)
    ang = rot + k * math.pi / 5
    return np.stack([np.cos(ang) * rad, np.sin(ang) * rad], 1)


def in_polygon(x, y, poly):
    inside = np.zeros(x.shape, bool)
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
        cross = ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1)
        inside ^= cross
    return inside


def draw_star(g, t):
    if t < T_STAR:
        return
    asp = g.ch_h / g.ch_w                                  # cells are taller than wide
    cx, cy = g.cx, g.cy - (Y1 + .1) * g.sy
    flash = math.exp(-((t - T_STAR - .6) / .25) ** 2)
    grow = min(1.0, (t - T_STAR) / .5)
    # thin rays first (behind the star)
    for k in range(8):
        ang = k * TAU / 8 + .1 * math.sin(t * .7)
        if math.sin(ang) < -.3:
            continue                                       # no rays down into the tree
        reach = (3 + .8 * math.sin(t * 3 + k * 1.3)) * (1.0 if k % 2 == 0 else .6) * (1 + 1.6 * flash) * 2.6 * grow
        ch = code("-|/\\"[[0, 2, 1, 3][int(round((math.degrees(ang) % 180) / 45)) % 4]])[0]
        s = 2.5
        while s < reach:
            y = int(round(cy - math.sin(ang) * s)); x = int(round(cx + math.cos(ang) * s * asp))
            if 0 <= y < g.rows and 0 <= x < g.cols:
                v = (1.15 * (1 - s / reach) + .15) * (1 + flash)
                g.put([y * g.cols + x], ch, gold_metal(v), shine=True)
            s += .5
    # solid five-pointed star, every cell filled, shaded like a faceted gold ornament
    R = 5.6 * (.4 + .6 * grow) * (1 + .25 * flash)
    poly = star_polygon(R, R * .45)
    rows = np.arange(int(cy - R - 1), int(cy + R + 2))
    cols = np.arange(int(cx - R * asp - 1), int(cx + R * asp + 2))
    C, Rw = np.meshgrid(cols, rows)
    px, py = (C + .5 - cx) / asp, (Rw + .5 - cy)           # star space, y down
    m = in_polygon(px, py, poly) & (Rw >= 0) & (Rw < g.rows) & (C >= 0) & (C < g.cols)
    if not m.any():
        return
    px, py, C, Rw = px[m], py[m], C[m], Rw[m]
    ang = np.arctan2(py, px) + math.pi / 2                 # 0 = straight up
    arm = np.round(ang / (TAU / 5)) * (TAU / 5)
    side = np.sign(np.sin(ang - arm))                      # each arm: one lit half, one shaded half
    dist = np.hypot(px, py) / R
    v = np.where(side > 0, 1.05, .62) + .25 * (1 - dist)
    # glint sweeping across the star + sparkle at the centre
    band = ((t * .9) % 3.0 - 1.5) * R
    v = v + .8 * np.exp(-(((px + py) - band) / (R * .22)) ** 2) + .5 * np.exp(-(dist / .18) ** 2)
    v = v * (1 + .9 * flash)
    edge = ~in_polygon(px * 1.18, py * 1.18, poly)         # outer rim
    chars = np.where(edge, code("#")[0], np.where(dist < .22, code("@")[0], code("&")[0]))
    rgb = gold_metal(v)
    rgb = rgb + (255 - rgb) * (.75 * flash)
    g.put(Rw * g.cols + C, chars, rgb, shine=True)


# ---------------------------------------------------------------- window
def pick_font(names):
    for nm in names:
        path = pygame.font.match_font(nm, bold=True) or pygame.font.match_font(nm)
        if path and nm[:5] in os.path.basename(path).lower().replace(" ", ""):
            return path
    return pygame.font.match_font("monospace")


def make_dpi_aware():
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


class Painter:
    def __init__(self, g):
        self.g = g
        size = max(6, int(round(g.ch_h * .95)))
        self.font = pygame.font.Font(pick_font(["consolas", "cascadiamono", "menlo", "dejavusansmono", "couriernew"]), size)
        self.font.set_bold(True)
        self.cache = {}
        gw, gh = self.font.size("M")
        cols, rows = np.meshgrid(np.arange(g.cols), np.arange(g.rows))
        self.ox = ((cols.ravel() + .5) * g.ch_w - gw / 2).astype(int)
        self.oy = ((rows.ravel() + .5) * g.ch_h - gh / 2).astype(int)
        self.scene = pygame.Surface((g.W, g.H))
        self.shine_s = pygame.Surface((g.W, g.H))

    def glyph(self, c, r, gg, b):
        key = (c, r, gg, b)
        s = self.cache.get(key)
        if s is None:
            if len(self.cache) > 40000:
                self.cache.clear()
            s = self.font.render(CHARS[c], True, (r, gg, b)); self.cache[key] = s
        return s

    def draw(self, target):
        g = self.g
        sc = self.scene
        sc.fill((4, 6, 14))
        idx = np.nonzero(g.on & (g.code > 0))[0]
        if len(idx):
            col = np.clip(g.rgb[idx], 0, 255).astype(int) // 6 * 6
            gl = self.glyph
            sc.blits([(gl(int(c), int(r), int(gg), int(b)), (int(x), int(y)))
                      for c, (r, gg, b), x, y in zip(g.code[idx], col, self.ox[idx], self.oy[idx])], doreturn=False)
        target.blit(sc, (0, 0))
        if ARGS.shine > 0:
            sidx = np.nonzero(g.on & g.shine & (g.code > 0))[0]
            if len(sidx):
                ss = self.shine_s
                ss.fill((0, 0, 0))
                col = np.clip(g.rgb[sidx], 0, 255).astype(int) // 6 * 6
                ss.blits([(self.glyph(int(c), int(r), int(gg), int(b)), (int(x), int(y)))
                          for c, (r, gg, b), x, y in zip(g.code[sidx], col, self.ox[sidx], self.oy[sidx])], doreturn=False)
                for div, amt in ((5, .9), (14, 1.0)):             # tight halo + wide soft glow
                    bl = pygame.transform.smoothscale(ss, (max(1, g.W // div), max(1, g.H // div)))
                    bl = pygame.transform.smoothscale(bl, (g.W, g.H))
                    k = min(1.0, amt * ARGS.shine)
                    bl.fill((int(255 * k), int(215 * k), int(140 * k)), special_flags=pygame.BLEND_RGB_MULT)
                    target.blit(bl, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        if ARGS.glow > 0:
            small = pygame.transform.smoothscale(sc, (max(1, g.W // 6), max(1, g.H // 6)))
            small = pygame.transform.smoothscale(small, (g.W, g.H))
            v = int(255 * min(1.0, ARGS.glow))
            small.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
            target.blit(small, (0, 0), special_flags=pygame.BLEND_RGB_ADD)


def setup_grid(W, H):
    g = Grid(W, H, ARGS.rows)
    k = int(g.n * .05)                                  # faint starry sky
    g.sky = rng.choice(g.n, k, replace=False)
    g.sky_code = code(".+'")[rng.integers(0, 3, k)]
    g.sky_sp = rng.uniform(.3, 1.5, k); g.sky_ph = rng.uniform(0, TAU, k)
    m = 260                                             # snowflakes
    g.snow_x = rng.random(m) * g.cols; g.snow_y = rng.random(m) * g.rows
    g.snow_v = rng.uniform(2.5, 8, m); g.snow_ph = rng.uniform(0, TAU, m)
    g.snow_c = SNOW_CH[rng.integers(0, len(SNOW_CH), m)]; g.snow_b = rng.uniform(.35, 1, m)
    g.dt = 1 / 30
    # big message under the tree
    g.msg = []
    top = int(g.rows * .8)
    avail = g.rows - top - 2
    heights = [avail * .5, avail * .5] if len(LINES) > 1 else [avail * .8]
    for ln, hmax in zip(LINES, heights):
        m = text_cells(g, ln, int(g.cols * .94), hmax, top)
        g.msg.append(m)
        top += m["rows"] + 1
    return g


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
        w, h = 1080, 1920
    else:
        h = int(info.current_h * .88) if info.current_h > 0 else 960
        w = int(h * 9 / 16)
    if recording:
        ph = min(h, int(info.current_h * .85)) if info.current_h > 0 else 960
        screen = pygame.display.set_mode((int(ph * w / h), ph))
        target = pygame.Surface((w, h))
    else:
        screen = pygame.display.set_mode((w, h), pygame.RESIZABLE)
        target = screen
    pygame.display.set_caption("ASCII Christmas Tree")
    q = build()
    g = setup_grid(w, h)
    painter = Painter(g)
    clock = pygame.time.Clock()
    t, frame, paused, fullscreen, running = 0.0, 0, False, False, True
    while running:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.VIDEORESIZE and not recording and not fullscreen:
                screen = pygame.display.set_mode((e.w, e.h), pygame.RESIZABLE); target = screen
                g = setup_grid(e.w, e.h); painter = Painter(g)
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    running = False
                elif e.key == pygame.K_SPACE:
                    paused = not paused
                elif e.key == pygame.K_r:
                    t = 0.0
                elif e.key == pygame.K_f and not recording:
                    fullscreen = not fullscreen
                    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN) if fullscreen else pygame.display.set_mode((w, h), pygame.RESIZABLE)
                    target = screen
                    g = setup_grid(*screen.get_size()); painter = Painter(g)
        dt = 1 / 30 if recording else min(.05, clock.tick(60) / 1000)
        if not paused:
            t += dt
        g.dt = 0 if paused else dt
        render(q, g, t, ARGS.spin * t)
        painter.draw(target)
        if recording:
            pygame.transform.smoothscale(target, screen.get_size(), screen)
            pygame.image.save(target, os.path.join(ARGS.record, f"frame_{frame:05d}.png"))
            frame += 1
            if t >= ARGS.seconds:
                running = False
        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    main()
