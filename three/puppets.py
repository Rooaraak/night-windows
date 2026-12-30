#!/usr/bin/env python3
"""Turns one moment of Night Windows into a solid scene: strokes become clay rolls, dots become balls, cards become cards."""
import math, os, re, struct, subprocess, sys
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import night_windows as nw
from night_windows import W, H, X0, Y0, GY, STREET, RW, RH, ROWS, COLS, ease, lamp, rgb
DEEP = 66.0
def lin(c): return tuple(((x / 255 + .055) / 1.055) ** 2.4 if x > 10 else x / 255 / 12.92 for x in (rgb(c) if isinstance(c, str) else c))
class Scene:
    def __init__(s): s.p = []
    def add(s, kind, a, b, r=0, w=0, col=(.5, .5, .5), emit=0, gloss=0, light=0): s.p.append(struct.pack('17f', kind, *a, *b, r, w, *col, emit, gloss, light, 0, 0))
    def box(s, x, y, z, hx, hy, hz, col, w=0, **k): s.add(0, (x, y, z), (max(hx, .05), max(hy, .05), max(hz, .05)), 0, w, lin(col) if isinstance(col, str) else col, **k)
    def tube(s, a, b, r, col, **k): s.add(1, a, b, r, 0, lin(col) if isinstance(col, str) else col, **k)
    def ball(s, x, y, z, rx, ry, rz, col, w=0, **k): s.add(2, (x, y, z), (rx, ry, rz), 0, w, lin(col) if isinstance(col, str) else col, **k)
def mul(m, n): return (m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1], m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3], m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5])
def put(m, x, y): return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]
def transform(t):
    m = (1, 0, 0, 1, 0, 0)
    for f, a in re.findall(r'(\w+)\(([^)]*)\)', t or ''):
        a = [float(x) for x in re.split('[ ,]+', a.strip())]
        if f == 'translate': n = (1, 0, 0, 1, a[0], a[1] if len(a) > 1 else 0)
        elif f == 'rotate': c, s = math.cos(math.radians(a[0])), math.sin(math.radians(a[0])); n = (c, s, -s, c, 0, 0)
        else: n = (a[0], 0, 0, a[1] if len(a) > 1 else a[0], 0, 0)
        m = mul(m, n)
    return m
def lines(d):
    """The points along a path (only M L Q T Z are used in the film)."""
    out, cur, pos, start, ctl = [], [], (0, 0), (0, 0), None
    for c, a in re.findall(r'([MLQTZ])([^MLQTZ]*)', d):
        n = [float(x) for x in re.findall(r'-?\d*\.?\d+', a)]; q = [(n[i], n[i + 1]) for i in range(0, len(n) - 1, 2)]
        if c == 'M':
            if len(cur) > 1: out.append(cur)
            cur = [q[0]]; pos = start = q[0]; q = q[1:]; c = 'L'
        if c == 'L':
            for p in q: cur.append(p); pos = p
        elif c in 'QT':
            for i in range(0, len(q), 2 if c == 'Q' else 1):
                ctl = q[i] if c == 'Q' else (2 * pos[0] - ctl[0], 2 * pos[1] - ctl[1]) if ctl else pos; e = q[i + 1] if c == 'Q' else q[i]
                for k in range(1, 6): u = k / 5; cur.append(tuple((1 - u) ** 2 * pos[j] + 2 * u * (1 - u) * ctl[j] + u * u * e[j] for j in (0, 1)))
                pos = e
        elif c == 'Z': cur.append(start); pos = start
    if len(cur) > 1: out.append(cur)
    return out
def solid(S, svg, z0, top=1e9, emit=None, base=(1, 0, 0, 1, 0, 0), skip=0, thick=1.0, gloss=.35, dim=1.0):
    """Every new shape lies on what is already below it, in the order in which the film draws."""
    seen = []; todo = [(ET.fromstring('<g>' + svg + '</g>'), base, 1.0, None)]; n = 0
    def rest(bb):
        z = z0
        for a, f in seen:
            if a[0] < bb[2] and a[2] > bb[0] and a[1] < bb[3] and a[3] > bb[1]: z = max(z, f)
        return min(z, top)
    def walk(e, m, op, stroke):
        nonlocal n
        m = mul(m, transform(e.get('transform'))); op *= float(e.get('opacity', 1)); stroke = e.get('stroke', stroke); k = math.sqrt(abs(m[0] * m[3] - m[1] * m[2])); ang = math.atan2(m[1], m[0]); fill = e.get('fill', '')
        if op < .33: return
        def colour(c): c = lin(c if c != '#fff' else '#ffffff'); return tuple(x * dim for x in c)
        def ok(c): return bool(re.fullmatch('#[0-9a-f]{6}|#fff|#111|#000', c or ''))
        def hexa(c): return {'#fff': '#ffffff', '#111': '#111111', '#000': '#000000'}.get(c, c)
        if e.tag == 'rect' and ok(fill):
            n += 1
            if n > skip:
                x, y, w, h = (float(e.get(a)) for a in ('x', 'y', 'width', 'height')); cx, cy = put(m, x + w / 2, y + h / 2); sx, sy = math.hypot(m[0], m[1]), math.hypot(m[2], m[3]); hx, hy = w / 2 * sx, h / 2 * sy; r = max(hx, hy) if abs(ang) > .05 else 0; bx, by = (max(hx, r * .8), max(hy, r * .8)) if r else (hx, hy)
                bb = (cx - bx + .4, cy - by + .4, cx + bx - .4, cy + by - .4); z = rest(bb); d = min(max(.6 * k, min(hx, hy) * .75 * thick), 9 * k); S.box(cx, cy, z + d, hx, hy, d, colour(hexa(fill)), ang, gloss=gloss * .5, emit=emit or 0); seen.append((bb, z + 2 * d))
        elif e.tag in ('circle', 'ellipse') and e.get('r'):
            cx, cy = put(m, float(e.get('cx')), float(e.get('cy'))); r = float(e.get('r')) * k
            if ok(fill): bb = (cx - r * .8, cy - r * .8, cx + r * .8, cy + r * .8); z = rest(bb); rz = r * (.62 if r > 3 * k else .8); S.ball(cx, cy, z + rz * .25, r, r, rz, colour(hexa(fill)), gloss=.9, emit=emit or 0); seen.append((bb, z + rz * 1.02))
            elif ok(e.get('stroke')):
                w = float(e.get('stroke-width', 1)) * k / 2; z = rest((cx - r, cy - r, cx + r, cy + r)) + w; q = [(cx + r * math.cos(i * math.pi / 8), cy + r * math.sin(i * math.pi / 8), z) for i in range(17)]
                for a, b in zip(q, q[1:]): S.tube(a, b, w, colour(hexa(e.get('stroke'))), gloss=gloss)
        elif e.tag == 'path':
            c = stroke if ok(stroke) else fill
            if ok(c):
                w = float(e.get('stroke-width', 1)) * k / 2; pts = [[put(m, *p) for p in l] for l in lines(e.get('d'))]; xs = [p[0] for l in pts for p in l]; ys = [p[1] for l in pts for p in l]
                bb = (min(xs) - w * .7, min(ys) - w * .7, max(xs) + w * .7, max(ys) + w * .7); z = rest(bb) + w * (1 if w > 2.4 * k else .35)
                for l in pts:
                    for a, b in zip(l, l[1:]): S.tube((*a, z), (*b, z), w, colour(hexa(c)), gloss=gloss, emit=emit or 0)
                seen.append((bb, z + w * .9))
        for q in e: walk(q, m, op, stroke)
    walk(todo[0][0], base, 1.0, None)
def scene(t, width=1600, height=2000):
    t %= nw.T; S = Scene(); cx, cy, cw = nw.camera(t)
    # the house: slabs, walls, painted rooms, one lamp each
    dark = '#1d2f2c'; bw, bh = COLS * RW, ROWS * RH
    for r in range(ROWS + 1): S.box(X0 + bw / 2, Y0 + r * RH, -DEEP / 2 + 1, bw / 2 + 3, 3, DEEP / 2 + 1, dark)
    for c in range(COLS + 1): S.box(X0 + c * RW, Y0 + bh / 2, -DEEP / 2, 3, bh / 2, DEEP / 2, dark)
    S.box(X0 + bw / 2, (Y0 + STREET) / 2, -DEEP - 6, bw / 2 + 14, (STREET - Y0) / 2, 5, '#0f1c1a')
    for s in (-1, 1): S.box(W / 2 + s * (bw / 2 + 9), (Y0 + STREET) / 2, -DEEP / 2 + 2, 7, (STREET - Y0) / 2, DEEP / 2 + 3, '#24443d', gloss=.2)
    S.box(W / 2, Y0 - 13, -DEEP / 2 + 6, bw / 2 + 40, 12, DEEP / 2 + 16, '#2c5a4e', gloss=.3)
    vis = lambda R: abs(X0 + R['c'] * RW + 42 - cx) < cw * .62 + 90 and abs(Y0 + R['r'] * RH + 39 - cy) < cw * .78 + 90
    for (r, c), R in nw.ROOMS.items():
        x, y = X0 + c * RW, Y0 + r * RH; bg = rgb(nw.wall(R, t)); on = max(0, min(1, (max(bg[0], bg[1]) - 38) / 195)); mx, my = x + RW / 2, y + RH / 2
        d0 = rgb(nw.wall(R, 0)); lit = [bg[i] - d0[i] * (1 - on) for i in range(3)]; pale = lit[2] > .62 * lit[0]; green = bg[1] > bg[0] * 1.12 and on > .05 and nw.TAKE - .1 < t < nw.SIGN and c == nw.LAST[1]
        pink = (r, c) in nw.MARK and nw.clock(R, t) > nw.turn(R) + .06
        paint = '#ff2f7d' if pink else ('#f5efe2' if pale else '#ffcb2e') if not green else '#7fd06a'
        if on < .03: paint = '#2a6258'
        elif green and not pink: paint = '#35c977' if bg[0] < 110 else '#a8cf3a'
        q = lin(paint); flo = tuple(a * .55 for a in q)
        S.box(mx, my, -DEEP, RW / 2 - 3, RH / 2 - 3, .6, q); S.box(x + 3.2, my, -DEEP / 2, .3, RH / 2 - 3, DEEP / 2 - .6, q); S.box(x + RW - 3.2, my, -DEEP / 2, .3, RH / 2 - 3, DEEP / 2 - .6, q)
        S.box(mx, y + 3.2, -DEEP / 2, RW / 2 - 3, .3, DEEP / 2 - .6, q); S.box(mx, y + RH - 7, -DEEP / 2, RW / 2 - 3, 4, DEEP / 2 - .6, flo, gloss=.25 if on > .1 else 0)
        if on > .02: S.box(mx, y + 4.4, -22, 15, .9, 5, (1, .55, .66) if pink else (1, .87, .62) if not green else (.45, 1, .55), emit=30 * on * (1.15 if pale else 1), light=1)
        if vis(R): solid(S, re.sub(r'^<g transform="translate\([^"]*">', f'<g transform="translate({x},{y})">', nw.room(R, t)), -44, -9, skip=2, dim=1 if on > .1 else 1.5)
    sway = 0
    for a, b, p, q, st in nw.HOPS:
        if a <= t < b: k = ease((t - a) / (b - a)); (x1, y1), (x2, y2) = nw.mid(p), nw.mid(q); flying(S, x1 + (x2 - x1) * k, y1 + (y2 - y1) * k - 14 - 16 * math.sin(math.pi * k), 6 + 26 * math.sin(math.pi * k), st, .95, 40 * (k - .5))
    # the sign
    dead = 'dead'; boost = .5 * lamp(t, nw.SIGN, nw.SIGN + .7, .3)
    is_dead = not (nw.SIGN <= t < nw.OUT_B + .3 or nw.OUT_B + .42 < t < nw.OUT_B + .5)
    for s, y, k in (('WE WORK FOR', 60, .95), ('MEMES', 205, 1.5)):
        wd = sum(nw.WID[c] + 26 if c != ' ' else 50 for c in s) - 26; x = W / 2 - wd * k / 2
        for i, c in enumerate(s):
            if c == ' ': x += 50 * k; continue
            off = s == 'MEMES' and i == 4 and is_dead
            for l in lines(nw.LET[c]):
                for a, b in zip(l, l[1:]):
                    a, b = ((x + p[0] * k, y + p[1] * k) for p in (a, b)); S.tube((*a, 4), (*b, 4), 5.2 * k ** .4, (1, .045, .20) if not off else lin('#5b3a48'), emit=0 if off else 13 * (1 + boost), light=0 if off else 1, gloss=.6 if off else 0); S.tube((*a, -9), (*b, -9), 8.5 * k ** .4, '#3a2330', gloss=.4)
            x += (nw.WID[c] + 26) * k
    for x in (X0 + 170, X0 + 430, X0 + 830, X0 + 1090):
        S.tube((x, 70, -34), (x, Y0, -34), 4.5, '#33564e', gloss=.5); S.tube((x - 40, Y0, -34), (x, 330, -34), 3.5, '#33564e', gloss=.5); S.tube((x + 40, Y0, -34), (x, 330, -34), 3.5, '#33564e', gloss=.5)
    for y in (110, 280): S.tube((X0 + 170, y, -26), (X0 + 1090, y, -26), 3.5, '#33564e', gloss=.5)
    # ground floor and door
    dx = W / 2; green = lamp(t, nw.DOOR - .15, nw.SIGN + .5, .3); door = lamp(t, nw.DOOR, nw.SIGN + .3, .25)
    S.box(dx, GY + 78, -DEEP + 4, bw / 2, 78, 3, '#1b322d')
    for a, b in ((X0, X0 + 40), (X0 + 230, X0 + 240), (X0 + 420, dx - 100), (dx + 100, X0 + 840), (X0 + 1020, X0 + 1030), (X0 + 1220, X0 + bw)): S.box((a + b) / 2, GY + 78, -DEEP / 2, max(6, (b - a) / 2), 78, DEEP / 2, '#24443d', gloss=.2)
    for x in (X0 + 135, X0 + 325, X0 + 930, X0 + 1125): S.box(x, GY + 134, -DEEP / 2, 96, 22, DEEP / 2, '#24443d', gloss=.2); S.box(x, GY + 74, -30, 3, 60, 3, '#2c5a4e'); S.box(x, GY + 70, -30, 92, 3, 3, '#2c5a4e')
    S.box(dx, GY + 13, 4, 102, 9, 12, '#2c5a4e', gloss=.3)
    for s in (-1, 1): S.box(dx + s * 93, GY + 82, 4, 8, 72, 12, '#2c5a4e', gloss=.3)
    S.box(dx, GY + 11, 17, 47, 15, 2, '#f7f3e6', gloss=.5); S.box(dx, GY + 11, 18.2, 44, 12.4, 1.6, '#1d3f8f', gloss=.6)      # the house number
    for i, d in enumerate(('M9,1Q0,3 0,12Q0,19 6,19Q12,19 12,13Q12,8 6,8Q1,8 0,12', 'M11,0L2,0L1,8Q12,5 12,12Q12,19 5,19Q2,19 0,17', 'M0,4Q1,0 6,0Q12,0 12,5Q12,9 0,19L12,19', 'M3,18Q12,16 12,7Q12,0 6,0Q0,0 0,6Q0,11 6,11Q11,11 12,7')):
        for l in lines(d):
            for p, q in zip(l, l[1:]): S.tube((dx - 36 + i * 20 + p[0], GY + 2 + p[1] * .95, 20.4), (dx - 36 + i * 20 + q[0], GY + 2 + q[1] * .95, 20.4), 1.7, '#ffffff', gloss=.4, emit=.25)
    dc = (1, .72, .34) if green < .5 else (.10, 1, .42)
    for s in (-1, 1): S.box(dx + s * (43 + 40 * door), GY + 90, -6, 42 * (1 - .85 * door), 66, 2, dc, emit=2.3 + 1.5 * green, light=1)
    if door: S.box(dx, GY + 90, -48, 84, 66, 1, dc, emit=3.2 * door, light=1)
    S.box(dx, STREET - 3, 30, 128, 4, 34, '#3a6a5e', gloss=.3)
    # street, lamps, the town behind
    S.box(W / 2, STREET + 40, 700, 6000, 40, 1500, '#39454a', gloss=2)
    for s in (-1, 1):
        x = W / 2 + s * 716; S.tube((x, STREET, 120), (x, GY - 4, 120), 5, '#33564e', gloss=.5); S.tube((x, STREET - 14, 120), (x, STREET, 120), 11, '#33564e', gloss=.5); S.ball(x, GY - 18, 120, 15, 15, 15, (1, .74, .36), emit=22, light=1)
    import random
    s = random.Random(7)
    for i, (x, y, w, z) in enumerate(((-260, 1130, 330, -420), (40, 1330, 150, -190), (1330, 1010, 260, -430), (1530, 1240, 200, -200), (-560, 900, 300, -900), (1700, 820, 330, -900), (250, 560, 260, -1100), (1120, 640, 300, -1200), (-900, 1250, 380, -500), (2000, 1330, 380, -480))):
        S.box(x + w / 2, (y + STREET) / 2, z - 90, w / 2, (STREET - y) / 2, 90, '#1b2f2e')
        for yy in range(y + 34, 1840, 62):
            for xx in range(int(x + 26), int(x + w - 20), 44):
                if s.random() < .2: S.box(xx + 8, yy + 12, z + .6, 8, 12, .6, (1, .62, .22), emit=.45 + .6 * s.random())
    for i in range(170): q = s.uniform(1.6, 4.2); S.ball(s.uniform(-1900, 3500), s.uniform(-1500, 900), -4200, q * 1.6, q * 1.6, q, (.8, .92, 1), emit=1.1 + .8 * math.sin(2 * math.pi * (3 * t / nw.T + s.random())))
    # the yes runs up the house
    if nw.YES < t < nw.OUT_B:
        n = sum(math.dist(a, b) for a, b in zip(nw.WAY, nw.WAY[1:])); left = n * ease((t - nw.YES) / (nw.SIGN - nw.YES)) ** .9; op = max(.16, 1 - (t - nw.SIGN - .3) / .8) * min(1, (nw.OUT_B - t) / .4)
        for a, b in zip(nw.WAY, nw.WAY[1:]):
            m = math.dist(a, b); k = max(0, min(1, left / m)); left -= m
            if k > 0:
                e = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
                for f in (0, 1): S.tube((W - a[0] if f else a[0], a[1], 24), (W - e[0] if f else e[0], e[1], 24), 4.5, (.05, 1, .33), emit=11 * op, light=1)
    # roof
    party = nw.SIGN < t < nw.SIGN + 1.6 or nw.PAY + .3 < t < nw.OUT_A; hop = 10 * abs(math.sin((t - nw.SIGN) * 6.5)) if party else 0; a = -44 - 6 * math.sin(2 * math.pi * t) if party else -30 + 3 * math.sin(2 * math.pi * t)
    solid(S, nw.walker(1240, Y0 - 25, 2.0, 3, '#7ff0d0', t, still=True, h=hop, arms=nw.ln(f'M-10,-28L-20,{a:.1f}M10,-28L{20 if party else 16},{a if party else -14:.1f}', '#7ff0d0', 4)), 2, 40)
    human(S, dx + 262, STREET, 96, t)
    up = lamp(t, nw.DOOR - .1, nw.T - .9, .6)
    if nw.THROW <= t < nw.CATCH: a, b, e = nw.thrown(t); flying(S, a, b, 130 - 124 * e ** 3 + 60 * math.sin(math.pi * e), 0, 1.9 - 1.0 * e + 1.3 * math.sin(math.pi * e), 720 * (1 - e) ** 1.5 - 6, glow=e < .95)
    S.ball(dx + 470, STREET - 430, 520, 46, 46, 46, (1, .80, .58), emit=16 + 26 * up, light=2); S.ball(dx + 60, STREET - 330, 60, 14, 14, 14, (.45, .75, 1), emit=20, light=2)
    h = nw.hero(t)
    if h: flying(S, h[0], h[1], 10 + 16 * ease((t - nw.DOWN) * 3), 2, h[2], 0, glow=True)
    big(S, t)
    cr = random.Random(3)
    if nw.PAY < t < nw.ASK + .9:
        for i in range(90):
            x = cr.uniform(120, W - 120); q = (t - nw.PAY - cr.uniform(0, 1.5)) / 2.3; sp = cr.uniform(2, 5); c = cr.choice(['#ff4f8b', '#7ff0d0', '#fffaf0', '#2f6bd8', '#ff7a1a'])
            if 0 < q < 1: f = abs(math.cos(q * 8 * sp)); S.box(x + 30 * math.sin(q * 9 + i), Y0 - 40 + q * 1500, 40 + 50 * math.sin(i * 1.7), 8, .8 + 4.5 * f, .8 + 4.5 * (1 - f), c, w=q * 6.28 * sp, gloss=.5)
    fov = math.radians(26); D = cw / 2 / math.tan(fov / 2); lean = .16 * D
    eye = (cx + lean * (1 if cw > 700 else .75), cy - .10 * D, D * .985); look = (cx, cy + (12 if cw > 1200 else 0), -10)
    head = struct.pack('25f', *eye, *look, fov * (1.035 if cw > 700 else 1), 0 if cw > 1200 else 2.2 * (1200 - cw) / 800, math.dist(eye, look), 1, .020, .050, .060, .004, .010, .020, STREET, X0, Y0, RW, RH, COLS, ROWS, DEEP, 4.5)
    return head + b''.join(S.p), len(S.p)
def flying(S, x, y, z, stage, k, rot, glow=False):
    c = ('#ff3d7f', '#ff7a1a', '#16b364')[stage]; w = math.radians(rot); S.box(x, y, z + 6 * k, 11 * k, 10.5 * k, 6 * k, '#fff4e2', w, gloss=.3); S.box(x, y, z + 12.3 * k, 9 * k, 8.5 * k, .6 * k, lin(c), w, emit=1.1, gloss=.3)
    sign = nw.ln('M0,-5L0,1M0,5L0,5.2', '#ffffff', 3) if stage == 0 else nw.ln('M-5,6L2,-1', '#ffffff', 2.6) + nw.ln('M-2,-4L4,2', '#ffffff', 5) if stage == 1 else nw.tick(0, 0, .62, '#ffffff', 3)
    solid(S, f'<g transform="translate({x},{y}) rotate({rot}) scale({k})">{sign}</g>', z + 12.4 * k, emit=.6); (S.ball(x, y, z - 7, 6 * k, 6 * k, 6, (1, .42, .62) if stage == 0 else (.45, 1, .6), emit=900, light=3) if glow else S.ball(x, y, z - 4, 4 * k, 4 * k, 3, lin(c), emit=55, light=1))
def big(S, t):
    """The finished meme: out of the door, onto the house, and then every tile sinks into its room."""
    if not nw.SHOW < t < nw.SIGN + .2: return
    k = ease((t - nw.SHOW) / .5); f = ease((t - nw.YES - .12) / (nw.LAND - nw.YES - .12)); g = max(0, (t - nw.LAND) / (nw.SIGN + .1 - nw.LAND)); x = W / 2 - 30 + 30 * f; y = GY + 60 - 130 * k + (Y0 + ROWS * RH / 2 - GY + 70) * f
    z = (.12 + .88 * k) * (1 + 3.7 * f) * (1 + .05 * math.sin(max(0, t - nw.SHOW - .3) * 9) * math.exp(-3 * max(0, t - nw.SHOW - .3))); rot = math.radians(-3 * k * (1 - f)); Z = -20 + 90 * k - 50 * f; c, s = math.cos(rot), math.sin(rot)
    at = lambda a, b: (x + (a * c - b * s) * z, y + (a * s + b * c) * z)
    if not g: S.box(*at(0, 1), Z, 156 * z, 175 * z, 5 * z, '#fff6e6', rot, gloss=.3); S.box(*at(0, 1), Z + 5 * z, 137 * z, 156 * z, .8 * z, '#17302b', rot, gloss=.6)
    elif g < 1:                                           # the frame opens
        o = 330 * g * g
        for q in (-1, 1): S.box(*at(q * (146.5 + o), 1), Z, 9.5 * z, 175 * z, 5 * z, '#fff6e6', rot, gloss=.3); S.box(*at(0, 1 + q * (165.5 + o)), Z, 156 * z, 9.5 * z, 5 * z, '#fff6e6', rot, gloss=.3)
    for r in range(ROWS):
        for q in range(COLS):
            ch = nw.FACE[r][q]
            if ch in 'LW':
                m = ease((g * 1.5 - .5 * math.hypot(r - 8, q - 7) / 10.6)) if g else 0; X, Y = at((q - 7) * 17, (r - 8) * 17); mix = lambda a, b: a + (b - a) * m
                if m < .995: S.box(mix(X, X0 + q * RW + RW / 2), mix(Y, Y0 + r * RH + RH / 2 - 2), mix(Z + 8 * z, -DEEP + 2), mix(7.6 * z, RW / 2 - 3.6), mix(7.6 * z, RH / 2 - 5), mix(3 * z, 1), '#ffc01f' if ch == 'L' else '#fffaf0', rot, gloss=.12, emit=.3 * (1 - m))
    if t > nw.YES and g < 1: q = ease((t - nw.YES) / .14); X, Y = at(132 + 330 * g * g, 140 + 200 * g * g); u = z * (2.2 - 1.2 * q); S.ball(X, Y, Z + 12 * z, 47 * u, 47 * u, 7 * u, '#ffffff', gloss=.6); S.ball(X, Y, Z + 14 * z, 41 * u, 41 * u, 8.5 * u, '#0fae5c', gloss=.8, emit=.25); solid(S, f'<g transform="translate({X},{Y}) scale({u})">{nw.tick(0, 1, 2.4, "#ffffff", 12)}</g>', Z + 21 * z, emit=.4)
def human(S, x, y, z, t):
    up = lamp(t, nw.DOOR - .1, nw.T - .1, .15); ask = ease((t - nw.ASK + .1) / .25) * (1 - ease((t - nw.THROW - .12) / .5)); yes = ease((t - nw.YES + .22) / .2) * (1 - ease((t - nw.WINK_A + .3) / .35)); pay = ease((t - nw.PAY - .9) / .4) * (1 - ease((t - nw.ASK + .15) / .3)); tau = 2 * math.pi
    sip = .5 + .5 * math.sin(tau * t / 4.5); br = 1.5 * math.sin(tau * t / 4.5); y -= 9 * abs(math.sin((t - nw.PAY) * 7)) * (nw.PAY + 1 < t < nw.OUT_A - .4) + 4 * abs(math.sin((t - nw.LAUGH) * 15)) * (nw.LAUGH < t < nw.YES + .1)
    skin, coat, hat, jean = '#c98a58', '#efe3cb', '#ff3f86', '#2f558f'
    for s in (-1, 1): S.tube((x + s * 12, y - 70, z), (x + s * 14, y - 14, z), 10.5, jean, gloss=.1); S.ball(x + s * 16, y - 6, z + 6, 11, 7, 17, '#f7f7f2', gloss=.4)
    for i in range(8): u = i / 7; S.ball(x, y - 66 - 56 * u, z, 31 - 5 * u * u, 17, 20 - 2 * u, coat)                         # hoodie
    S.tube((x - 15, y - 66, z), (x + 15, y - 66, z), 15, coat); S.tube((x - 12, y - 128 - br, z), (x + 12, y - 128 - br, z), 11, coat); S.tube((x - 12, y - 86, z + 19), (x + 12, y - 86, z + 19), 1.6, '#c9b994'); S.tube((x - 6, y - 122, z + 17), (x - 7, y - 104, z + 20), 1.3, '#ffffff'); S.tube((x + 6, y - 122, z + 17), (x + 7, y - 106, z + 20), 1.3, '#ffffff')
    nod = 0 if up else math.radians(6 + 2 * br); hx, hy = x + 26 * math.sin(nod), y - 160 - br; dn = 0 if up else 5
    S.ball(hx, hy + dn, z + 2, 25, 26, 24, skin, gloss=.25); S.ball(hx, hy - 12 + dn, z, 27.5, 25, 26.5, hat); q = [(hx + 27 * math.cos(i * math.pi / 8), hy - 8 + dn, z + 26 * math.sin(i * math.pi / 8)) for i in range(17)]
    for a, b in zip(q, q[1:]): S.tube(a, b, 5, '#ffb3cf')
    S.ball(hx, hy - 41 + dn, z, 8.5, 8.5, 8.5, '#ffd6e4')
    for s in (-1, 1): S.ball(hx + s * 25, hy + 4 + dn, z, 4, 6, 4, skin)
    ln = nw.ln; f = []; z1 = z + 21
    if up:
        lx, ly = (-3.5, 0) if t < nw.SIGN - .5 else (0, -3); laugh = nw.LAUGH < t < nw.SIGN + 1
        if nw.LAUGH < t < nw.YES: f.append(ln('M-13,3Q-9,-2 -5,3M5,3Q9,-2 13,3', '#1a1512', 3))
        else:
            for s in (-1, 1): S.ball(hx + s * 9, hy + 3, z + 23, 5, 5.6, 3.2, '#ffffff', gloss=.9); S.ball(hx + s * 9 + lx * .6, hy + 3 + ly * .6, z + 25.4, 2.7, 3, 1.6, '#1a1512', gloss=.9)
        if laugh: S.ball(hx, hy + 14, z + 20.5, 9, 6.4, 3.4, '#6b1526', gloss=.5); S.box(hx, hy + 10.2, z + 23, 6.6, 1.5, 1, '#ffffff')
        else: f.append(ln('M-8,11Q0,19 8,11' if t > nw.YES - .1 else 'M-3,13L3,13', '#6b1526', 3))
        if t > nw.PAY + .75: k = 1 - ease((t - nw.PAY - .75) / .2); f = []; S.box(hx, hy - 1 - 70 * k, z + 27, 27, 3, 2, '#0a0c10', gloss=.9); [S.box(hx + s * 12, hy + 5 - 70 * k, z + 27, 9.5, 6, 2, '#0a0c10', gloss=1.0) for s in (-1, 1)]; [S.box(hx + s * 12 - 3 + i * 3.4, hy + 2.6 + i * 3.4 - 70 * k, z + 29.3, 1.8, 1.8, .4, '#ff5c9a', emit=.8) for s in (-1, 1) for i in (0, 1)]; f.append(ln('M-8,14Q0,21 8,14', '#6b1526', 3))
    else: f.append(ln('M-13,3Q-9,7 -5,3M5,3Q9,7 13,3', '#1a1512', 2.8)); S.ball(hx, hy + 14 + dn, z + 23, 3, 3.4, 2, '#6b1526')
    S.ball(hx, hy + 7 + dn, z + 26, 3.6, 3.2, 3.4, skin, gloss=.3)
    if f: solid(S, f'<g transform="translate({hx},{hy + dn})">' + ''.join(f) + '</g>', z1 + 1)
    cy = y - 98 - (10 * sip if up and not pay else 0) - 56 * pay; ax = x + 34 + 24 * pay
    S.tube((x + 24, y - 122, z), (x + 42 + 8 * pay, y - 100, z + 6), 9, coat); S.tube((x + 42 + 8 * pay, y - 100, z + 6), (ax, cy, z + 22), 8, coat); S.ball(ax, cy, z + 26, 8, 8, 8, skin, gloss=.25)
    if pay > .02: solid(S, nw.card(ax + 3, cy - 26, 1.35, 7 * math.sin(t * 9), 1, 0), z + 24)
    else:
        S.tube((ax + 2, cy - 10, z + 32), (ax + 2, cy + 1, z + 32), 9, '#ffffff', gloss=.9); S.ball(ax + 2, cy - 19, z + 32, 8, 1.6, 8, '#3a1d10', gloss=.9); q = [(ax + 12 + 6 * math.sin(i * math.pi / 6), cy - 5 - 6 * math.cos(i * math.pi / 6), z + 32) for i in range(7)]
        for a, b in zip(q, q[1:]): S.tube(a, b, 1.8, '#ffffff', gloss=.9)
    kx, ky = x - 36 - 34 * yes, y - 84 - 66 * yes
    if pay: kx, ky = x - 40 - 6 * pay, y - 84 - 66 * pay
    if ask:
        back = ease((t - nw.THROW + .28) / .2) * (1 - ease((t - nw.THROW + .06) / .08)); kx, ky = x - 36 - 34 * ask, y - 84 - (84 - 40 * back) * ask
        if t < nw.THROW: flying(S, kx - 6, ky - 28, z + 18, 0, 1.9 * ask + .01, 8 * math.sin(t * 9), glow=True)
    S.tube((x - 24, y - 122, z), (x - 46 - 4 * yes, y - 102 - 4 * yes, z + 6), 9, coat); S.tube((x - 46 - 4 * yes, y - 102 - 4 * yes, z + 6), (kx, ky, z + 14), 8, coat); S.ball(kx, ky, z + 16, 8, 8, 8, skin, gloss=.25)
    if yes > .3:
        u = .6 + 1.0 * yes; X, Y = kx - 2, ky - 6; S.tube((X - 5 * u, Y - 4 * u, z + 20), (X - 6 * u, Y - 20 * u, z + 20), 5 * u, skin, gloss=.25); S.ball(X, Y + 3 * u, z + 20, 13 * u, 12 * u, 9 * u, skin, gloss=.25)
        for i in range(4): S.tube((X + 1 * u, Y + (-5 + 5.4 * i) * u, z + 20 + 7 * u), (X + 10 * u, Y + (-5 + 5.4 * i) * u, z + 20 + 5 * u), 3.1 * u, skin, gloss=.25)
    if not up:
        for i in range(2): q = (t / 2.25 + i / 2) % 1; solid(S, f'<g transform="translate({x + 34 + 24 * q:.1f},{y - 202 - 40 * q:.1f}) scale({(1.4 + 1.4 * q) * math.sin(q * 3.1416) ** .5 + .01:.2f})">' + ln('M-4,-4L4,-4L-4,4L4,4', '#cfeee2', 2.2) + '</g>', z, emit=.35)
def read(pfm):
    import numpy as np
    f = open(pfm, 'rb'); f.readline(); w, h = map(int, f.readline().split()); f.readline(); return np.frombuffer(f.read(), '<f4').reshape(h, w, 3)[::-1].copy()
def develop(a, png, strength=.16):
    """Film: glow around bright lights, a soft roll-off, a little vignette."""
    import numpy as np
    from PIL import Image
    h, w = a.shape[:2]
    if not np.isfinite(a).all(): print('bad numbers:', (~np.isfinite(a)).sum()); a = np.nan_to_num(a, nan=0, posinf=0, neginf=0)
    fy, fx = np.fft.fftfreq(h * 2)[:, None], np.fft.rfftfreq(w * 2)[None]; r2 = fx * fx + fy * fy; hot = np.minimum(a, 9.0); A = np.fft.rfft2(hot, (h * 2, w * 2), axes=(0, 1)); g = 0
    for s, k in ((.004, .5), (.014, .3), (.05, .2)): g = g + np.fft.irfft2(A * np.exp(-2 * (math.pi * s * w) ** 2 * r2)[..., None], (h * 2, w * 2), axes=(0, 1))[:h, :w] * k
    a = a * (1 - strength) + g * strength; yy, xx = np.mgrid[-1:1:h * 1j, -1:1:w * 1j]; a *= (1 - .20 * np.clip(xx ** 2 * .6 + yy ** 2 * .6, 0, 1))[..., None]
    a = np.maximum(a, 0) * 1.0; m = np.array([[.60, .35, .05], [.07, .91, .02], [.03, .13, .84]]); b = a @ m.T; b = (b * (2.51 * b + .03)) / (b * (2.43 * b + .59) + .14); a = np.clip(b @ np.linalg.inv(m).T, 0, 1)
    a = np.where(a < .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055); rng = np.random.default_rng(1); a = a + (rng.random(a.shape[:2])[..., None] - .5) * .012
    Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype('uint8')).save(png)
def still(t, png, w, spp, shutter=0, parts=1):
    """One picture. With a shutter time, several moments are laid over each other, as in a real camera."""
    d = png + '.tmp'; a = 0
    for i in range(parts):
        b, n = scene(t + shutter * ((i + .5) / parts - .5)); open(d, 'wb').write(b)
        subprocess.run([os.path.join(os.path.dirname(os.path.abspath(__file__)), 'light'), d, d + '.pfm', str(w), str(w * 5 // 4), str(max(4, spp // parts))], check=True); a = a + read(d + '.pfm') / parts
    develop(a, png); os.remove(d); os.remove(d + '.pfm'); return n
if __name__ == '__main__': print(still(float(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])), 'solid parts')
