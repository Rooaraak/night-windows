#!/usr/bin/env python3
"""We Work For Memes: "Night Windows", an endless film.

One agent finds something and hands it to the neighbours, and room by room a whole building
wakes up. The finished work goes down to a human at the door: it is a meme. The human laughs
and says yes. Only then does the sign work, and the building turns out to be the meme itself.
Then everybody gets paid in memes, and the night starts again.

Every shape, letter and sound comes from this file: no outside images, fonts or samples.
Needs Python 3 with numpy, rsvg-convert and ffmpeg.   python3 night_windows.py film OUT.mp4 [width] [fps]
"""
import heapq, math, os, random, subprocess, sys, tempfile
from multiprocessing import Pool

T = 18.0                                             # seconds, then it starts again
W, H = 1600, 2000
RW, RH, COLS, ROWS = 84, 78, 15, 17
X0, Y0 = (W - COLS * RW) // 2, 410
GY = Y0 + ROWS * RH                                  # ground floor
STREET = GY + 156
# the story, in seconds
CATCH = 17.6                                            # the new task lands in the first room, and the film starts again
FIRST, HAND, SPREAD = CATCH - T, 1.35, 3.4                   # first light, first hand-over, and how long until everybody has worked on it
TAKE, DOWN, DOOR = 4.75, 5.35, 6.3                   # the finished parcel goes down to the door
SHOW, LAUGH, YES, LAND, SIGN = 6.4, 7.15, 7.85, 8.75, 9.15       # the meme comes out, the human laughs, says yes, the sign works
WINK_A, WINK_B, PAY = 10.2, 10.85, 11.2
ASK, THROW = 14.65, 15.8                               # the next task: the house shows it, the human throws it
OUT_A, OUT_B = ASK, 16.3

FACE = """
...............
....LLLLLLL....
..LLLLLLLLLLL..
.LLLLLLLLDDDLL.
.LDDDLLLLLLLLL.
LLLLLLLLLLLLLLL
LLWWDDLLLWWDDLL
LLWWDDLLLWWDDLL
LLLLLLLLLLLLLLL
LLLLLLLLLLLLLLL
LDLLLLLLLLLLLDL
LDDDDDDDDDDDDDL
LLDWWWWWWWWWDLL
.LLDWWWWWWWDLL.
.LLLDDDDDDDLLL.
..LLLLLLLLLLL..
....LLLLLLL....""".strip().split('\n')
assert len(FACE) == ROWS and all(len(r) == COLS for r in FACE)
CALM = [r for r in FACE]                       # before the grin: a straight mouth
for r in (10, 11, 13, 14): CALM[r] = CALM[r].replace('D', 'L').replace('W', 'L')
CALM[12] = 'LLLLDDDDDDDLLLL'
WINK = [r for r in FACE]
WINK[6] = 'LLWWDDLLLLLLLLL'; WINK[7] = 'LLWWDDLLLDDDDLL'
SHADES = ['DDDDDDDDDDDDDDD', 'LDWDDDDLDWDDDDL', 'LDDWDDDLDDWDDDL', 'LLDDDDLLLDDDDLL']
GLYPH = ['M-13,-12L-1,0L-13,12M3,12L15,12',
 'M-4,-14Q-10,-14 -10,-7Q-10,0 -15,0Q-10,0 -10,7Q-10,14 -4,14M4,-14Q10,-14 10,-7Q10,0 15,0Q10,0 10,7Q10,14 4,14',
 'M-4,-14L-8,14M8,-14L4,14M-14,-5L14,-5M-14,6L14,6', 'M0,-14L0,14M-12,-7L12,7M-12,7L12,-7',
 'M-4,-12L-15,0L-4,12M4,-12L15,0L4,12', 'M-6,-14Q-16,0 -6,14M6,-14Q16,0 6,14',
 'M13,14L-8,-6Q-12,-14 -3,-14Q6,-13 2,-6L-8,2Q-14,10 -4,14Q6,15 13,2',
 'M-9,-8Q-8,-15 1,-15Q11,-14 9,-5Q7,0 0,3L0,6M0,13.5L0,14', 'M-4,-14L-12,-14L-12,14L-4,14M4,-14L12,-14L12,14L4,14',
 'M-13,-6L13,-6M-13,7L13,7', 'M0,-13L0,13M-13,0L13,0', 'M-14,4Q-8,-9 0,0Q8,9 14,-4', 'M9,-14L-9,14']
INK = ['#17302b', '#8e1f3a', '#0c5c58', '#22408c', '#5a2370', '#7a3a08']
JOBS = 'hammer lens type cable printer broom carry paint coffee stamp chart plant bulb juggle nap cat'.split()
LET = {'W': 'M0,0L18,100L35,35L52,100L70,0', 'E': 'M58,0L0,0L0,100L58,100M0,48L48,48', 'O': 'M35,0Q0,0 0,50Q0,100 35,100Q70,100 70,50Q70,0 35,0',
 'R': 'M0,100L0,0L35,0Q64,2 64,27Q64,52 35,54L0,54M32,54L66,100', 'K': 'M0,0L0,100M62,0L0,56M22,38L66,100', 'F': 'M58,0L0,0L0,100M0,48L46,48',
 'M': 'M0,100L4,0L37,62L70,0L74,100', 'S': 'M62,14Q52,0 32,0Q2,0 4,26Q6,46 34,50Q66,55 64,76Q62,100 32,100Q8,100 0,84'}
WID = dict(W=70, E=58, O=70, R=66, K=66, F=58, M=74, S=64)
def rgb(c): return [int(c[i:i + 2], 16) for i in (1, 3, 5)]
def mix(a, b, k):
    k = max(0, min(1, k)); return '#%02x%02x%02x' % tuple(round(x + (y - x) * k) for x, y in zip(rgb(a), rgb(b)))
def ease(k): k = max(0, min(1, k)); return k * k * (3 - 2 * k)
def ln(d, c, w, extra=''): return f'<path d="{d}" stroke="{c}" stroke-width="{w}" {extra}/>'
def box(x, y, w, h, c, r=0): return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{c}" rx="{r}" stroke="none"/>'
def dot(x, y, r, c): return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{c}" stroke="none"/>'

def lamp(t, a, b, fade=.12): return max(0, min(1, (t - a) / fade, (b - t) / fade))
COL = {'L': '#ffc62b', 'W': '#fffaf0', 'D': '#0e2722', '.': '#0b1f1b'}
OFF = '#0b1f1b'

# ---- who sits where, and how the work travels ----
rnd = random.Random(6529)
def near(r, c): return [(r + a, c + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)) if 0 <= r + a < ROWS and 0 <= c + b < COLS]
def relay(start):
    """Everybody gets the work from a neighbour: when does it arrive, and from whom?"""
    cost = {(r, c): rnd.uniform(.55, 1.5) for r in range(ROWS) for c in range(COLS)}
    best, came, todo = {start: 0}, {}, [(0, start)]
    while todo:
        d, p = heapq.heappop(todo)
        if d > best[p]: continue
        for q in near(*p):
            if CALM[q[0]][q[1]] in 'LW' and d + cost[q] < best.get(q, 1e9): best[q] = d + cost[q]; came[q] = p; heapq.heappush(todo, (best[q], q))
    far = max(best.values()); return {p: HAND + SPREAD * d / far if d else FIRST for p, d in best.items()}, came
START = (9, 7)
ARRIVE, CAME = relay(START)
ROOMS = {}; last = None
for r in range(ROWS):
    for c in range(COLS):
        job = rnd.choice([j for j in JOBS if j != last]); last = job
        ROOMS[r, c] = dict(r=r, c=c, job=job, g=rnd.randrange(len(GLYPH)), ink=rnd.choice(INK), ph=rnd.random(), m=rnd.randrange(8), sh=rnd.uniform(-.12, .12),
                           dance=rnd.randrange(4), on=ARRIVE.get((r, c), LAND - .2), off=THROW + .15 + .45 * (ROWS - 1 - r) / (ROWS - 1) + rnd.uniform(0, .1), hold=[])
def mid(p): return X0 + p[1] * RW + 42, Y0 + p[0] * RH + 40
HOPS = [(ARRIVE[q] - min(.34, ARRIVE[q] - ARRIVE[p]), ARRIVE[q], p, q, min(2, int(3 * (ARRIVE[q] - HAND) / SPREAD))) for q, p in CAME.items()]      # (from, to, giver, taker, stage)
BOTH = {(r, c) for r in range(ROWS) for c in range(COLS) if all(m[r][c] in 'LW' for m in (CALM, FACE, WINK))}
busy = {}
def free(p, a, b): return all(b < x or a > y for x, y in busy.get(p, []))
def pass_on(p, t, end, stage=0, hop=.32, stay=.62):
    """A parcel goes from hand to hand: found (0), repaired (1), checked (2)."""
    while t + stay < end:
        nxt = [q for q in near(*p) if q in BOTH and ROOMS[q]['on'] < t + stay and free(q, t + stay, t + 2 * stay + hop)]
        ROOMS[p]['hold'].append((t, t + stay, stage)); busy.setdefault(p, []).append((t - .1, t + stay + .1))
        if not nxt or t + 2 * stay + hop > end: return
        q = rnd.choice(nxt); HOPS.append((t + stay, t + stay + hop, p, q, stage)); p, t, stage = q, t + stay + hop, (stage + 1) % 3
for i in range(26):
    p = rnd.choice(sorted(BOTH)); t = max(ROOMS[p]['on'] + .3, rnd.uniform(3.2, 9.6))
    if free(p, t, t + .7) and p[1] != 7: pass_on(p, t, PAY - .1)
ROOMS[START]['hold'] = [(FIRST, min(h[0] for h in HOPS if h[2] == START), 0)]                               # the first find
LAST = (11, 7)                                                                    # the last check
def hero(t):
    if not TAKE <= t < DOOR: return None
    x, y = mid(LAST); k = ease((t - DOWN) / (DOOR - DOWN)); return x, y - 26 + (GY + 90 - y + 26) * k, 1.3 + .7 * k

# ---- drawing ----
def tick(x, y, s, c, w=5): return ln(f'M{x - 8 * s:.1f},{y:.1f}L{x - 2 * s:.1f},{y + 6 * s:.1f}L{x + 9 * s:.1f},{y - 8 * s:.1f}', c, w)
def parcel(x, y, stage, s=1.0, a=0):
    c = ('#ff3d7f', '#ff7a1a', '#16b364')[stage]
    sign = ln('M0,-5L0,1M0,5L0,5.2', '#fff', 3) if stage == 0 else ln('M-5,6L2,-1', '#fff', 2.6) + ln('M-2,-4L4,2', '#fff', 5) if stage == 1 else tick(0, 0, .62, '#fff', 3)
    return f'<g transform="translate({x:.1f},{y:.1f}) rotate({a:.1f}) scale({s:.2f})">' + dot(0, 0, 17, c + '" opacity=".28') + box(-11, -10.5, 22, 21, '#fff', 4) + box(-9, -8.5, 18, 17, c, 3) + sign + '</g>'
MARK = {(r, c) for r in (*range(1, 11), 12, 13, 14) for c in (range(5, 10) if r < 7 else range(6, 9))}                  # the big exclamation mark
def clock(R, t): return t - T if (R['r'], R['c']) == START and t > CATCH - .3 else t      # the first room is already in the next round
def thrown(t):
    """Where the new task is on its way from the human's hand to the first room."""
    q = max(0, min(1, (t - THROW) / (CATCH - THROW))); e = q * q * (3 - 2 * q); a, b = mid(START); x, y = W / 2 + 186, STREET - 196
    return x + (a - x) * e + 90 * math.sin(math.pi * e), y + (b - 14 - y) * e, e
def turn(R): return ASK + .035 * math.hypot(R['r'] - 8, R['c'] - 7)
def wall(R, t):
    t = clock(R, t)
    r, c = R['r'], R['c']; d = R['ph']
    col = mix(COL[CALM[r][c]], COL[FACE[r][c]], (t - LAND + .1) / .08)
    k = lamp(t, WINK_A + d * .12, WINK_B + d * .12, .1)
    if k: col = mix(col, COL[WINK[r][c]], k)
    if t > PAY:                                       # payday: the sunglasses come down, one floor at a time
        i = r - min(5, int((t - PAY) / .085) - 4)
        if r in (3, 4) and FACE[r][c] == 'D' and i < 0: col = COL['L']
        if 0 <= i < 4 and SHADES[i][c] in 'DW' and FACE[r][c] != '.': col = COL[SHADES[i][c]]
    if t > turn(R): col = mix(col, '#ff2f7d' if (r, c) in MARK else OFF, (t - turn(R)) / .12)
    if rgb(col)[0] > 120: col = mix(col, '#ffffff' if R['sh'] > 0 else '#e08a00', abs(R['sh']))
    col = mix(OFF, col, lamp(t, R['on'], R['off']))
    if c == 7 and r > 11:                             # the finished parcel lights the way down
        q = t - DOWN - (DOOR - DOWN) * (.5 - math.sin(math.asin(1 - 2 * (r - 10.6) / 6.6) / 3))
        if q > -.05: col = mix(col, '#1fae68', .75 * max(0, min(1, (q + .05) / .08, 1 - q / 1.3)))
    return col
def card(x, y, s, a=0, bright=1, m=0):
    def q(col): return mix('#17302b', col, bright)
    c = q('#fffaf0'); f = q('#ff4f8b'); k = q('#17302b'); g = q('#2fae6b'); y1 = q('#ffc62b'); b1 = q('#2f6bd8')
    pic = [lambda: dot(0, -1, 9, f) + dot(-3, -4, 1.7, c) + dot(4, -4, 1.7, c) + ln('M-5,1Q0,8 6,0', c, 2),                       # grin
      lambda: ln('M-8,8L-8,-9M-8,8L9,8', k, 1.6) + ln('M-6,5L-1,0L2,3L8,-7M3,-7L8,-7L8,-2', g, 2.4),                                 # line goes up
      lambda: dot(0, 1, 8, y1) + ln('M-9,-2L9,-2', k, 4) + dot(-4, -1, 3, k) + dot(4, -1, 3, k) + ln('M-3,5L4,5', k, 1.6),            # cool
      lambda: ln('M-8,-10L-7,-3M8,-10L7,-3', b1, 4) + dot(0, 1, 8, b1) + dot(-3, -1, 1.6, c) + dot(3, -1, 1.6, c) + ln('M-3,4L0,3L3,4', c, 1.6),  # cat
      lambda: ln('M0,-10L-6,2Q-7,9 0,9Q7,9 6,2Z', q('#ff7a1a'), 3) + dot(0, 3, 5, q('#ff7a1a')) + dot(0, 5, 3, y1),                    # fire
      lambda: ln('M0,-10L-4,0L-4,6L4,6L4,0Z', f, 3) + dot(0, -1, 2, c) + ln('M-2,10L0,12L2,10', y1, 2.4),                             # rocket
      lambda: dot(0, -2, 7.5, k) + dot(-3, -3, 2, c) + dot(3, -3, 2, c) + ln('M-3,6L-3,9M0,6L0,9M3,6L3,9', k, 2),                      # skull
      lambda: dot(-4, -3, 5, f) + dot(4, -3, 5, f) + ln('M-6,0L0,7L6,0', f, 5)][m]()                                                   # heart
    return f'<g transform="translate({x:.1f},{y:.1f}) rotate({a:.1f}) scale({s})">' + box(-14, -16, 28, 32, mix('#17302b', '#7a5a3a', bright), 3) + box(-12, -14, 24, 28, c, 2) + pic + '</g>'
def room(R, t):
    now = t; t = clock(R, t)
    x, y = X0 + R['c'] * RW, Y0 + R['r'] * RH; bg = wall(R, t); lit = rgb(bg)[0] > 120; pale = lit and rgb(bg)[2] > 150
    ink = R['ink'] if lit else '#1e4138'; dark = mix(bg, '#5a2400', .45) if lit else '#17352f'; pap = '#a9ddd2' if pale else '#fffaf0' if lit else '#1d403a'
    o = [f'<g transform="translate({x},{y})">', box(3, 3, RW - 6, RH - 6, bg, 2), box(3, 69, RW - 6, 6, mix(bg, '#3a1500', .35) if lit else '#081814')]
    if lit: o.append('<path d="M42,3L20,69L64,69Z" fill="#fff" opacity=".13" stroke="none"/>')
    w = 2 * math.pi * t / T; fast = math.sin(w * 24 + R['ph'] * 6.28); slow = math.sin(w * 8 + R['ph'] * 6.28)
    pay = ease((t - PAY - R['ph'] * .6) / .4); joy = pay if t < turn(R) else 0
    held = next(((a, b, s) for a, b, s in R['hold'] if a <= t < b), None) if lit and not joy else None
    if lit and t > turn(R): held = (turn(R), R['off'], None)                                # hands up: something new
    if (R['r'], R['c']) == LAST and TAKE <= t < DOWN: held = (TAKE, DOWN, None)
    fresh = lit and 0 < t - R['on'] < .45 and not held          # just woken up by the parcel
    ax, ay, tilt, arm = 34, 44, 0, ''; J = R['job']
    if held:
        k = min(1, (t - held[0]) / .12); ax = 42; ay = 50 + 1.5 * fast
        arm = ln(f'M{ax - 11},{ay:.1f}L{ax - 12},{ay - 20:.1f}M{ax + 11},{ay:.1f}L{ax + 12},{ay - 20:.1f}', ink, 4)
        if held[2] is not None: arm += parcel(ax, ay - 32, held[2], .82 + .3 * (1 - k), 5 * fast)
    elif fresh: ay -= 9 * math.sin(math.pi * (t - R['on']) / .45)
    elif lit and not joy:
        ay += -1.2 * abs(slow)
        if J == 'hammer':
            a = -50 + 45 * fast; o.append(box(58, 55, 16, 14, dark, 1)); arm = f'<g transform="translate(46,46) rotate({a:.0f})">' + ln('M0,0L18,0', ink, 4) + box(14, -9, 8, 16, dark, 1) + '</g>'
        elif J == 'lens':
            o.append(box(52, 20, 22, 28, pap, 1) + ln('M56,27L70,27M56,33L68,33M56,39L70,39', dark, 2)); lx, ly = 62 + 5 * slow, 33 + 6 * math.cos(w * 6 + R['ph'] * 6.28)
            arm = ln(f'M46,48L{lx - 5:.1f},{ly + 6:.1f}', ink, 4) + f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="8" stroke="{ink}" stroke-width="3" fill="#bff" fill-opacity=".6"/>'
        elif J == 'type':
            o.append(box(50, 34, 26, 18, '#17302b', 2) + box(53, 37, 20, 12, '#7ff0d0', 1) + ln(f'M55,41L{60 + 8 * abs(fast):.1f},41M55,45L{66 - 6 * abs(fast):.1f},45', '#17302b', 2) + box(48, 54, 30, 4, dark) + box(72, 58, 4, 11, dark)); arm = ln(f'M44,46L54,{52 + 2 * fast:.1f}', ink, 4)
        elif J == 'cable':
            arm = ln(f'M44,48Q{56 + 6 * slow:.1f},{20 + 6 * fast:.1f} 62,46T74,{30 + 8 * slow:.1f}', '#d81e5b', 3) + ln(f'M50,62Q60,{50 + 5 * slow:.1f} 70,64T78,56', '#17302b', 3)
        elif J == 'printer':
            k = (t * 1.5 + R['ph']) % 1; o.append(box(52, 48 - 14 * k, 18, 18, pap) + box(48, 48, 28, 20, dark, 2) + dot(71, 54, 2, '#d81e5b')); tilt = 6 * fast; arm = ln(f'M44,42L52,{32 + 4 * fast:.1f}M26,42L18,{32 - 4 * fast:.1f}', ink, 4)
        elif J == 'broom':
            a = 16 * slow; arm = f'<g transform="translate(56,40) rotate({a:.1f})">' + ln('M0,-14L0,24', dark, 3) + ln('M-6,29L0,22L6,29Z', dark, 5) + '</g>' + ln('M44,46L56,42', ink, 4)
        elif J == 'carry':
            ax = 42 + 16 * slow; arm = box(ax - 13, 10 + ay - 44, 26, 14, dark, 1) + ln(f'M{ax - 11:.1f},38L{ax - 9:.1f},25M{ax + 11:.1f},38L{ax + 9:.1f},25', ink, 4)
        elif J == 'paint':
            yy = 34 + 16 * slow; o.append(box(60, 14, 14, 50, '#ff4f8b', 2)); arm = ln(f'M45,46L58,{yy:.1f}', ink, 4) + box(58, yy - 5, 18, 9, pap, 3)
        elif J == 'coffee':
            arm = box(56, 40, 14, 14, pap, 2) + ln('M70,43Q77,46 70,50', pap, 3) + ln('M45,48L56,48', ink, 4) + ln(f'M60,36Q{60 + 4 * slow:.1f},30 60,25M66,36Q{66 - 4 * slow:.1f},30 66,25', pap, 2)
        elif J == 'chart':
            o.append(box(50, 14, 28, 30, pap, 1) + ln('M54,40L54,18M54,40L75,40', dark, 1.6)); q = (t / 2 + R['ph']) % 1; o.append(ln(f'M56,36L{56 + 5 * min(1, q * 3):.1f},{36 - 5 * min(1, q * 3):.1f}' + (f'L{61 + 5 * min(1, q * 3 - 1):.1f},{31 + 3 * min(1, q * 3 - 1):.1f}' if q > .333 else '') + (f'L{66 + 8 * min(1, q * 3 - 2):.1f},{34 - 14 * min(1, q * 3 - 2):.1f}' if q > .667 else ''), '#1f9d5a', 2.6)); arm = ln('M45,46L54,44', ink, 4)
        elif J == 'plant':
            o.append(box(60, 58, 14, 11, '#c4532d', 1) + ln(f'M67,58Q{67 + 2 * slow:.1f},48 67,40M67,50L{60 + slow:.1f},43M67,47L{74 + slow:.1f},40', '#1f8a4c', 3)); arm = ln('M45,46L52,34', ink, 4) + box(49, 25, 11, 9, '#2f6bd8', 1) + ln('M60,28L64,26', '#2f6bd8', 2) + ''.join(dot(65, 28 + ((t * 2 + i / 3) % 1) * 12, 1.2, '#2f6bd8') for i in range(3))
        elif J == 'bulb':
            o.append(ln('M54,69L60,30M74,69L68,30M57,50L71,50M56,59L73,59M59,40L70,40', dark, 2.4) + ln('M42,3L42,10', dark, 2)); arm = ln(f'M42,32L42,{22 + 1.5 * fast:.1f}', ink, 4) + dot(42, 15, 5.5, '#fff' if int(t * 4 + R['ph'] * 4) % 4 else dark) + f'<circle cx="42" cy="15" r="5.5" stroke="{dark}" stroke-width="1.5"/>'; ax = 42
        elif J == 'juggle':
            ax = 42; arm = ln(f'M31,46L24,{36 + 3 * fast:.1f}M53,46L60,{36 - 3 * fast:.1f}', ink, 4)
            for i, cc in enumerate(('#d81e5b', '#2f6bd8', '#1f9d5a')): q = w * 9 + i * 2.09 + R['ph'] * 6.28; arm += dot(42 + 19 * math.cos(q), 20 - 10 * abs(math.sin(q)) + 4, 4, cc)
        elif J == 'nap':
            tilt = 14; ay = 47 + slow * .8; o.append(box(50, 52, 28, 4, dark) + box(72, 56, 4, 13, dark) + box(56, 45, 14, 7, pap, 3)); q = (t / 3 + R['ph']) % 1; arm = f'<g transform="translate({58 + 8 * q:.1f},{34 - 18 * q:.1f}) scale({.5 + .7 * q:.2f})">' + ln('M-4,-4L4,-4L-4,4L4,4', ink, 2.4) + '</g>'
        elif J == 'cat':
            o.append(ln(f'M72,62Q{80 + 2 * slow:.1f},56 {74 + 3 * slow:.1f},46', '#17302b', 3.4) + ln('M58,64L70,64', '#17302b', 9) + dot(56, 56, 6, '#17302b') + ln('M52,51L52,48M60,51L60,48', '#17302b', 3) + dot(54, 55, 1.2, '#ffe27a') + dot(58, 55, 1.2, '#ffe27a')); arm = ln(f'M44,46L55,{46 + 1.5 * fast:.1f}', ink, 4)
        else:
            k = 7 * abs(fast); o.append(box(50, 58, 26, 4, pap) + box(48, 62, 30, 7, dark)); arm = ln(f'M45,46L62,{42 - k:.1f}', ink, 4) + box(56, 44 - k, 13, 9, '#d81e5b', 1)
    if joy:
        D = R['dance']; q = w * (16, 12, 20, 14)[D] + R['ph'] * 6.28; ax = 42; ay = 50 - (6 * abs(math.sin(q)), 2 * abs(math.sin(q)), 3 * abs(math.sin(q)), 5 * abs(math.sin(q)))[D] * joy
        tilt = (0, 13 * math.sin(q), 6 * math.sin(q), 0)[D]; ax += (0, 0, 7 * math.sin(q / 2), 5 * math.sin(q))[D]; h = (0, 0, 4 * math.sin(q), 0)[D]
        arm = box(32, 3, 20, 5, dark, 1) + ln(f'M{ax - 11:.1f},{ay:.1f}L{ax - 14:.1f},{ay - 17 + h:.1f}M{ax + 11:.1f},{ay:.1f}L{ax + 14:.1f},{ay - 17 - h:.1f}', ink, 4) + card(ax, ay - 27 - 24 * (1 - pay), .7, 8 * math.sin(q), 1 if lit else .35, R['m'])
    body = f'<g transform="translate({ax:.1f},{ay:.1f}) rotate({tilt:.1f})">' + ln(f'M-6,14L-7,{69 - ay:.1f}M6,14L7,{69 - ay:.1f}', ink, 4) + ln(GLYPH[R['g']], ink, 6)
    if lit or joy:
        e = '#fff' if lit else '#7fa79c'; up = -1.6 if held or joy else 0; ex = 1 if J not in ('juggle', 'bulb') else 0
        body += (dot(-5.5, -5, 5.8, ink) + dot(5.5, -5, 5.8, ink) if pale else '') + dot(-5.5, -5, 4.6, e) + dot(5.5, -5, 4.6, e)
        body += ln('M-9,-4L-2,-4M2,-4L9,-4', '#111', 2) if (J == 'nap' and not joy and not held) or (t * 25 / T + R['ph'] * 5) % 5 < .12 else dot(-5.5 + ex, -4.4 + up, 2, '#111') + dot(5.5 + ex, -4.4 + up, 2, '#111')
    else:
        a, b = thrown(now)[:2] if ASK < now < CATCH else mid(START); a -= x + 42; b -= y + 40; k = math.hypot(a, b) or 1                     # eyes in the dark, waiting for work
        if (now * 25 / T + R['ph'] * 5) % 5 < .12: body += ln('M-9,-4L-3,-4M3,-4L9,-4', '#5f8a7e', 2)
        else: body += ''.join(dot(e, -5, 4.6, '#9fd0c4') + dot(e + 1.9 * a / k, -5 + 1.9 * b / k, 2.1, '#0a1a17') for e in (-5.5, 5.5))
    return ''.join(o) + body + '</g>' + arm + '</g>'
def word(s, x, y, k, dead=False, boost=0):
    wd = sum(WID[c] + 26 if c != ' ' else 50 for c in s) - 26; x -= wd * k / 2; d = []
    for c in s:
        if c == ' ': x += 50 * k; continue
        d.append(f'<g transform="translate({x:.1f},{y}) scale({k})"><path d="{LET[c]}"/></g>'); x += (WID[c] + 26) * k
    base = f'<g stroke="#4a2233" stroke-width="11">{"".join(d)}</g>'; g = ''.join(d[:-1] if dead else d)
    return base + ''.join(f'<g stroke="{col}" stroke-width="{sw / k ** .5:.1f}" opacity="{min(1, op * (1 + boost)):.2f}">{g}</g>' for sw, col, op in ((60, '#ff2f7d', .08), (40, '#ff2f7d', .13), (24, '#ff2f7d', .3), (13, '#ff5c9a', 1), (5, '#ffe3ee', 1)))
def walker(x, y, k, g, col, t, op=1, m=None, still=False, h=0, arms=''):
    st = .15 if still else math.sin(t * 2 * math.pi * 2); h = h or 2.5 * abs(st) * (not still)
    if m is not None: arms = ln('M-10,-28L-12,-44M10,-28L12,-44', col, 4) + card(0, -54, .75, 6 * st, 1, m)
    return f'<g opacity="{max(0, min(1, op)):.2f}" transform="translate({x:.1f},{y - h * k:.1f}) scale({k})">' + ln(f'M-4,-12L{(-6 if still else -9 * st):.1f},0M4,-12L{(6 if still else 9 * st):.1f},0', col, 4) + '<g transform="translate(0,-26)">' + ln(GLYPH[g], col, 6) + ''.join(dot(s * 5.5, -5, 5.6, OFF) for s in (-1, 1)) + ''.join(dot(s * 5.5, -5, 4.6, '#fff') + dot(s * 5.5 + .6, -4.4, 2, '#111') for s in (-1, 1)) + '</g>' + arms + '</g>'
def human(x, y, t):
    """Sleeps on their feet with a coffee until the work arrives, looks at it and says yes."""
    up = lamp(t, DOOR - .1, OUT_B + .1, .15); yes = ease((t - YES + .22) / .2) * (1 - ease((t - WINK_A + .3) / .35)); pay = ease((t - PAY - .9) / .4) * (1 - ease((t - OUT_B + .3) / .3))
    sip = .5 + .5 * math.sin(2 * math.pi * t / 4); breathe = 1.5 * math.sin(2 * math.pi * t / 4); jump = 9 * abs(math.sin((t - PAY) * 7)) * (PAY + 1 < t < OUT_A - .4) + 4 * abs(math.sin((t - LAUGH) * 15)) * (LAUGH < t < YES + .1)
    nod = 0 if up else 5 + 2 * breathe; skin, coat, hat = '#d79b6c', '#f1e9d6', '#ff5c9a'
    o = [f'<ellipse cx="{x}" cy="{y + 2}" rx="46" ry="7" fill="#000" opacity=".35" stroke="none"/><g transform="translate({x},{y - jump:.1f})">']
    o.append(ln('M-13,-68L-14,-6M13,-68L14,-6', '#4a6fa5', 19) + ln('M-14,-3L-22,-3M14,-3L22,-3', '#fff', 10))
    o.append(f'<path d="M-29,-64L-27,-{118 + breathe:.1f}Q-25,-{136 + breathe:.1f} 0,-{136 + breathe:.1f}Q25,-{136 + breathe:.1f} 27,-{118 + breathe:.1f}L29,-64Z" fill="{coat}" stroke="{coat}" stroke-width="6"/>' + ln('M-14,-84L14,-84', '#cfc3a6', 3))
    o.append(f'<g transform="translate(0,-{136 + breathe:.1f}) rotate({nod:.1f})">' + dot(0, -24, 25, skin) + f'<path d="M-26,-28Q-26,-54 0,-54Q26,-54 26,-28Z" fill="{hat}" stroke="{hat}" stroke-width="3"/>' + ln('M-26,-28L26,-28', '#ffd0e1', 7) + dot(0, -57, 6, '#ffd0e1'))
    if up:
        lx, ly = (-3.5, 0) if t < SIGN - .5 else (0, -3); laugh = LAUGH < t < SIGN + 1 or t > PAY + .9
        if LAUGH < t < YES: o.append(ln('M-13,-16Q-9,-21 -5,-16M4,-16Q8,-21 12,-16', '#17302b', 3))
        else: o.append(dot(-9 + lx, -17 + ly, 3.2, '#17302b') + dot(9 + lx, -17 + ly, 3.2, '#17302b'))
        if LAUGH < t < SIGN + 1: o.append('<path d="M-11,-10L10,-10Q9,3 -.5,3Q-10,3 -11,-10Z" fill="#7a1f33" stroke="#7a1f33" stroke-width="2"/>' + ln('M-8,-9L7,-9', '#fff', 3))
        elif laugh or t > SIGN: o.append(ln('M-8,-8Q0,1 8,-8', '#17302b', 3))
        else: o.append(dot(-2, -6, 3, '#17302b'))
        if t > PAY + .75: k = 1 - ease((t - PAY - .75) / .2); o.append(f'<g transform="translate(0,{-70 * k:.1f})">' + box(-26, -24, 52, 5, '#0b1f1b') + box(-21, -21, 18, 11, '#0b1f1b') + box(4, -21, 18, 11, '#0b1f1b') + box(-18, -18, 4, 4, '#fff') + box(-14, -14, 4, 4, '#fff') + box(7, -18, 4, 4, '#fff') + box(11, -14, 4, 4, '#fff') + '</g>')
    else: o.append(ln('M-13,-17Q-9,-13 -5,-17M5,-17Q9,-13 13,-17', '#17302b', 2.6) + dot(0, -7, 2.6, '#17302b'))
    o.append('</g>')
    cy = -96 - (10 * sip if up and not pay else 0) - 58 * pay                       # coffee hand, later the meme
    cx = 36 + 22 * pay; o.append(ln(f'M26,-122L{42 + 8 * pay:.1f},-104L{cx:.1f},{cy:.1f}', coat, 13) + dot(cx, cy, 6.5, skin))
    if pay > .02: o.append(card(62, cy - 26, 1.35, 7 * math.sin(t * 9), 1, 0))
    else: o.append(box(29, cy - 16, 17, 19, '#fff', 3) + ln(f'M46,{cy - 11:.1f}Q54,{cy - 7:.1f} 46,{cy - 2:.1f}', '#fff', 3) + ln(f'M34,{cy - 22:.1f}Q{34 + 4 * math.sin(t * 2 * math.pi / 2):.1f},{cy - 29:.1f} 34,{cy - 36:.1f}M41,{cy - 22:.1f}Q{41 - 4 * math.sin(t * 2 * math.pi / 2):.1f},{cy - 29:.1f} 41,{cy - 36:.1f}', '#cfeee2', 2.4))
    hx, hy = -36 - 34 * yes, -84 - 66 * yes
    if pay: hx, hy = -40 - 6 * pay, -84 - 66 * pay
    o.append(ln(f'M-26,-122L{-46 - 4 * yes:.1f},{-102 - 4 * yes:.1f}L{hx:.1f},{hy:.1f}', coat, 13) + dot(hx, hy, 7.5, skin))
    if yes > .3:                                                                  # thumbs up
        z = f'<g transform="translate({hx - 2:.1f},{hy - 6:.1f}) rotate(-6) scale({.6 + 1.0 * yes:.2f})">'
        o.append(z + ln('M-5,-4Q-9,-12 -5,-21', skin, 9.5) + box(-13, -8, 27, 23, skin, 7) + ''.join(ln(f'M1,{q}L12,{q}', '#b0733f', 1.7) for q in (-2.4, 3.2, 8.8)) + ln('M-1,-6Q-3,4 0,13', '#b0733f', 1.5) + '</g>')
    if not up:
        for i in range(2): q = (t / 2 + i / 2) % 1; o.append(f'<g opacity="{math.sin(q * 3.1416):.2f}" transform="translate({34 + 20 * q:.1f},{-196 - 34 * q:.1f}) scale({1.2 + 1.2 * q:.2f})">' + ln('M-4,-4L4,-4L-4,4L4,4', '#cfeee2', 2.2) + '</g>')
    return ''.join(o) + '</g>'

WAY = [(W / 2 - 96, STREET - 6), (X0 - 24, STREET - 6), (X0 - 24, Y0 - 34), (300, Y0 - 34)]
def pulse(t):
    """The human's yes runs up the house to the sign."""
    if not YES < t < OUT_B: return ''
    n = sum(math.dist(a, b) for a, b in zip(WAY, WAY[1:])); k = ease((t - YES) / (SIGN - YES)) ** .9; op = max(.26, 1 - (t - SIGN - .3) / .8) * min(1, (OUT_B - t) / .4); o = ''
    for flip in (0, 1):
        p = 'M' + 'L'.join(f'{W - x if flip else x},{y}' for x, y in WAY)
        for sw, c, q in ((34, '#1fe082', .14), (20, '#1fe082', .25), (9, '#3dffa2', 1), (3, '#eafff4', 1)): o += ln(p, c, sw, f'opacity="{op * q:.2f}" stroke-dasharray="{n * k:.0f} {n * 2:.0f}"')
    return o
def picture(t):
    """The finished work: the building's own grin. It comes out of the door, gets its tick, and flies up to become the building."""
    if not SHOW < t < SIGN + .12: return ''
    k = ease((t - SHOW) / .5); f = ease((t - YES - .12) / (SIGN - YES - .12)); x = W / 2 - 30 + 30 * f; y = GY + 60 - 130 * k + (Y0 + ROWS * RH / 2 - GY + 70) * f; u = 17
    z = (.12 + .88 * k) * (1 + .05 * math.sin(max(0, t - SHOW - .3) * 9) * math.exp(-3 * max(0, t - SHOW - .3))) * (1 + 3.6 * f); rot = -3 * k * (1 - f)
    o = [f'<g transform="translate({x:.1f},{y:.1f}) rotate({rot:.1f}) scale({z:.3f})" opacity="{1 - ease((t - SIGN + .22) / .32):.2f}">', box(-150, -168, 312, 350, '#000" opacity=".3', 10), box(-156, -174, 312, 350, '#fffaf0', 10), box(-137, -155, 274, 312, '#17302b', 4)]
    o += [box((c - 7.5) * u, (r - 8.5) * u, u - 1.5, u - 1.5, COL[FACE[r][c]] if FACE[r][c] != '.' else '#1b3a33') for r in range(ROWS) for c in range(COLS)]
    if t > YES: q = ease((t - YES) / .14); o.append(f'<g transform="translate(132,140) scale({2.2 - 1.2 * q:.2f})" opacity="{q:.2f}">' + dot(0, 0, 47, '#fff') + dot(0, 0, 41, '#16b364') + tick(0, 1, 2.4, '#fff', 12) + '</g>')
    return ''.join(o) + '</g>'
WHOLE, CLOSE, GATE = (800, 1000, 1600), (800, 1152, 300), (870, 1395, 968)           # the camera: where it looks, and how wide
MOVES = [(0, 1.2, CLOSE, CLOSE), (1.2, 4.95, CLOSE, WHOLE), (4.95, 6.3, WHOLE, GATE), (6.3, YES + .1, GATE, GATE), (YES + .1, SIGN, GATE, WHOLE), (SIGN, 15.75, WHOLE, WHOLE), (15.75, T - .1, WHOLE, CLOSE), (T - .1, T, CLOSE, CLOSE)]
def camera(t):
    for a, b, p, q in MOVES:
        if a <= t < b: k = ease((t - a) / (b - a)); w = math.exp(math.log(p[2]) + (math.log(q[2]) - math.log(p[2])) * k); k = (w - p[2]) / (q[2] - p[2]) if p[2] != q[2] else 0; return p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k, w
def frame(t, v=''):
    t %= T; s = random.Random(7); tau = 2 * math.pi; cx, cy, cw = camera(t)
    glow = sum(lamp(t, R['on'], R['off'], .2) for R in ROOMS.values() if FACE[R['r']][R['c']] in 'LW') / 200
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="{cx - cw / 2:.2f} {cy - cw * .625:.2f} {cw:.2f} {cw * 1.25:.2f}"><defs><linearGradient id="s" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#04110f"/><stop offset="1" stop-color="#15463c"/></linearGradient>'
         + ''.join(f'<radialGradient id="{i}"><stop offset="0" stop-color="{c}" stop-opacity="{a}"/><stop offset=".5" stop-color="{c}" stop-opacity="{a * .42:.2f}"/><stop offset="1" stop-color="{c}" stop-opacity="0"/></radialGradient>' for i, c, a in (('h', '#ffc62b', 1), ('p', '#ff2f7d', .55), ('g', '#1fe082', .9)))
         + f'</defs><rect width="{W}" height="{H}" fill="url(#s)"/><g fill="none" stroke-linecap="round" stroke-linejoin="round">']
    for i in range(80): o.append(dot(s.uniform(0, W), s.uniform(0, 1100), s.choice([1.5, 2, 3]), mix('#0c2621', '#cfeee2', .45 + .3 * math.sin(tau * (3 * t / T + s.random())))))
    boost = .5 * lamp(t, SIGN, SIGN + .7, .3)
    o.append(f'<ellipse cx="{W / 2}" cy="1080" rx="980" ry="980" fill="url(#h)" opacity="{.5 * glow:.3f}"/><ellipse cx="{W / 2}" cy="210" rx="840" ry="340" fill="url(#p)" opacity="{.5 + boost * .6:.2f}"/>')
    for x, y, w in ((-20, 1050, 150), (60, 1330, 130), (1400, 940, 130), (1470, 1240, 160)):
        o.append(box(x, y, w, H - y, '#081a16'))
        for yy in range(y + 30, 1780, 60):
            for xx in range(x + 25, x + w - 20, 40): o.append(box(xx, yy, 16, 24, '#5d5a2c' if s.random() < .13 else '#0c2520'))
    for x in (X0 + 170, X0 + 430, X0 + 830, X0 + 1090): o.append(ln(f'M{x},120L{x},{Y0}M{x - 40},{Y0}L{x},330L{x + 40},{Y0}', '#17352f', 8))
    dead = not (SIGN <= t < OUT_B + .3 or OUT_B + .42 < t < OUT_B + .5)
    o += [word('WE WORK FOR', W / 2, 60, .95, boost=boost), word('MEMES', W / 2, 205, 1.5, dead, boost)]
    bw = COLS * RW; o += [box(X0 - 40, Y0 - 24, bw + 80, 28, '#1b4a40', 3), box(X0 - 14, Y0, bw + 28, ROWS * RH + 170, '#06130f')]
    o += [room(R, t) for R in ROOMS.values()]
    for a, b, p, q, st in HOPS:                                                    # parcels between the rooms
        if a <= t < b: k = ease((t - a) / (b - a)); (x1, y1), (x2, y2) = mid(p), mid(q); o.append(parcel(x1 + (x2 - x1) * k, y1 + (y2 - y1) * k - 14 - 16 * math.sin(math.pi * k), st, .95, 40 * (k - .5)))
    # ground floor
    dx = W / 2; green = lamp(t, DOOR - .15, SIGN + .5, .3); door = lamp(t, DOOR, SIGN + .3, .25)
    for x in (X0 + 60, X0 + 250, X0 + 860, X0 + 1050): o.append(box(x, GY + 26, 150, 92, '#0c2520', 4) + ln(f'M{x + 75},{GY + 26}L{x + 75},{GY + 118}M{x},{GY + 72}L{x + 150},{GY + 72}', '#06130f', 5))
    o += [box(dx - 100, GY + 8, 200, 150, '#1b4a40', 6), box(dx - 86, GY + 22, 172, 136, '#0b1f1b' if door else '#ffdf8e', 3)] + [box(dx + a, GY + 22, 84 * (1 - .8 * door), 136, mix('#ffdf8e', '#8dffc4', green), 3) for a in (-86, 2 + 84 * .8 * door)]
    if green: o.append(f'<ellipse cx="{dx}" cy="{GY + 90}" rx="420" ry="200" fill="url(#g)" opacity="{.5 * green:.2f}"/>')
    o.append(box(0, STREET, W, H, '#07171a') + box(dx - 126, STREET - 6, 252, 12, '#1b4a40', 3))
    for i in range(54):                                                           # wet street
        x = s.uniform(150, 1450); yy = STREET + 12 + s.random() * 88; ww = s.uniform(20, 110); c, k = ('#ff2f7d', .22) if i % 3 == 0 else ('#ffc62b', .28 * glow)
        o.append(f'<path d="M{x - ww + 5 * math.sin(tau * (2 * t / T + i * .37)):.1f},{yy:.1f}L{x + ww:.1f},{yy:.1f}" stroke="{c}" stroke-width="3" opacity="{k:.3f}"/>')
    for x in (84, W - 84): o.append(f'<circle cx="{x}" cy="{GY - 10}" r="100" fill="url(#h)" opacity=".55"/>' + ln(f'M{x},{STREET + 40}L{x},{GY}', '#1b4a40', 9) + dot(x, GY - 10, 15, '#fff0c4'))
    o.append(pulse(t))
    # on the roof somebody waits for the last letter
    party = SIGN < t < SIGN + 1.6 or PAY + .3 < t < OUT_A; hop = 10 * abs(math.sin((t - SIGN) * 6.5)) if party else 0; a = -44 - 6 * math.sin(tau * t) if party else -30 + 3 * math.sin(tau * t)
    o.append(walker(1240, Y0 - 25, 2.0, 3, '#7ff0d0', t, still=True, h=hop, arms=ln(f'M-10,-28L-20,{a:.1f}M10,-28L{20 if party else 16},{a if party else -14:.1f}', '#7ff0d0', 4)))
    o.append(human(dx + 262, STREET + 34, t))
    h = hero(t)
    if h:
        x, y, k = h
        if t > DOWN: o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="120" fill="url(#g)" opacity=".75"/>')
        o.append(parcel(x, y, 2, k * (1 + .06 * math.sin(t * 12))))
    ww = random.Random(11)
    for i in range(14):                                                           # everybody goes home with their pay
        side = -1 if i % 2 else 1; q = (t - OUT_A - .1 - i * .11) / 2.3
        if 0 < q < 1: d = 70 + 790 * q; o.append(walker(dx + side * d, STREET + 74 + 5 * (i % 4), 1.45, i * 5 % len(GLYPH), ('#7ff0d0', '#ffc62b', '#ff7aa8', '#9db8ff')[i % 4], t + i * .17, (d - 65) / 70, i % 8))
    cr = random.Random(3)
    if PAY < t < OUT_A + 1.4:                                                     # confetti
        for i in range(90):
            x = cr.uniform(120, W - 120); q = (t - PAY - cr.uniform(0, 1.5)) / 2.3; sp = cr.uniform(2, 5); c = cr.choice(['#ff4f8b', '#7ff0d0', '#fffaf0', '#2f6bd8', '#ff7a1a'])
            if 0 < q < 1: o.append(f'<g transform="translate({x + 30 * math.sin(q * 9 + i):.1f},{Y0 - 40 + q * 1640:.1f}) rotate({q * 360 * sp:.0f}) scale(1,{abs(math.cos(q * 8 * sp)) + .15:.2f})" opacity="{min(1, (1 - q) * 5):.2f}">' + box(-8, -5, 16, 10, c, 2) + '</g>')
    o.append(picture(t))
    return ''.join(o) + '</g></svg>'

def sound(path):
    """The building plays itself: every room has its own note, heard when its light goes on and again when it goes off."""
    import wave, numpy as np
    SR = 48000; n = int(T * SR); out = np.zeros((n, 2)); rs = np.random.default_rng(6529)
    def put(x, at, vol=1.0, pan=0.0):
        k = (int(at * SR) + np.arange(len(x))) % n                                 # what rings past the end is heard at the start
        np.add.at(out[:, 0], k, x * vol * math.cos((pan + 1) * math.pi / 4)); np.add.at(out[:, 1], k, x * vol * math.sin((pan + 1) * math.pi / 4))
    def tm(d): return np.arange(int(d * SR)) / SR
    def hz(m): return 440 * 2 ** ((m - 69) / 12)
    def pluck(m, d=.9, soft=6): q = tm(d); f = hz(m); return (np.sin(2 * np.pi * f * q) + .35 * np.sin(4 * np.pi * f * q) * np.exp(-9 * q) + .12 * np.sin(6 * np.pi * f * q) * np.exp(-14 * q)) * np.exp(-soft * q) * np.minimum(1, q / .004) * np.minimum(1, (d - q) / .02)
    def bell(m, d=2.2): q = tm(d); f = hz(m); return sum(a * np.sin(2 * np.pi * f * r * q) * np.exp(-k * q) for a, r, k in ((1, 1, 2.2), (.5, 2.0, 3), (.3, 3.01, 5), (.16, 5.4, 8))) * np.minimum(1, q / .003) * np.minimum(1, (d - q) / .05)
    def low(x, c): X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR); return np.fft.irfft(X / (1 + (f / c) ** 4), len(x))
    scale = [0, 2, 4, 7, 9]                                                        # C major pentatonic: any two rooms sound well together
    def note(p): k = (ROWS - 1 - p[0]) + p[1] // 3; return 55 + 12 * (k // 5) + scale[k % 5]
    q = np.arange(n) / SR; loop = lambda f: np.sin(2 * np.pi * round(f * T) / T * q)          # whole number of waves, so the seam is silent
    out += (loop(50) * .010 + loop(100) * .008 + loop(150) * .003)[:, None]                   # the neon sign hums
    air = low(rs.normal(size=n), 420); out += (air / np.abs(air).max() * .022 * (1 + .3 * np.sin(2 * np.pi * q / 8)))[:, None]
    for a, b, chord, vol in ((-1.5, 5.3, (36, 48, 55, 62), .030), (4.9, SIGN + .05, (43, 50, 57, 62), .034), (SIGN, PAY + .1, (36, 48, 55, 64, 67), .055), (PAY - .1, OUT_A + .3, (41, 53, 57, 60, 67), .055), (OUT_A, T - .8, (43, 50, 57, 62), .034)):
        z = tm(b - a); env = np.minimum(1, z / (.05 if a == SIGN else .7)) * np.minimum(1, (b - a - z) / .7)
        for i, m in enumerate(chord): put((np.sin(2 * np.pi * hz(m) * z) + .3 * np.sin(2 * np.pi * hz(m) * 2.003 * z)) * env, a, vol, (-.5, .5, -.2, .3, 0)[i])
    for p, R in ROOMS.items():
        pan = (p[1] - 7) / 9
        if p in ARRIVE: put(pluck(note(p)), R['on'], .050, pan); put(pluck(note(p) - 12, .5, 11), R['off'], .026, pan)
        if p in ARRIVE or FACE[p[0]][p[1]] in 'LW': put(pluck(84 + scale[R['m'] % 5], .25, 22), PAY + R['ph'] * .6 + .3, .016, pan)
    for i, m in enumerate((79, 84)): put(pluck(m, .6, 7), ASK + i * .11, .16); put(bell(m - 12, 1.6), ASK + i * .11, .08)      # something new!
    z = tm(CATCH - THROW); put(np.sin(2 * np.pi * np.cumsum(300 * 2 ** (1.5 * np.sin(np.pi * z / z[-1]))) / SR) * np.sin(np.pi * z / z[-1]) ** 2, THROW, .035)      # it flies
    put(bell(67, 1.4), FIRST, .12); put(bell(72, 1.2), FIRST + .14, .10); put(bell(76, 1.2), TAKE, .10)
    for i in range(5): put(pluck((76, 74, 72, 69, 67)[i], .6, 8), DOWN + .08 + i * .17, .10)
    put(bell(79, 1.4), DOOR, .11); put(bell(84, 1.8), DOOR + .17, .11)                        # ding dong
    for i in range(4): put(pluck(67 + 5 * i, .5, 8), SHOW + i * .07, .11)                     # look at this
    for i in range(4): put(pluck((79, 76, 79, 76)[i], .16, 22), LAUGH + i * .13, .09, .3)      # laughing
    put(bell(72, 1.6), YES, .12, -.3); put(bell(79, 1.8), YES + .12, .12, .3)                 # yes
    z = tm(SIGN - YES); put(np.sin(2 * np.pi * np.cumsum(180 * 2 ** (2.6 * z / z[-1])) / SR) * (z / z[-1]) ** 1.5 * np.minimum(1, (z[-1] - z) / .02), YES, .06)
    z = tm(.5); put(np.sin(2 * np.pi * np.cumsum(50 + 90 * np.exp(-24 * z)) / SR) * np.exp(-9 * z), SIGN, .34)   # the sign starts
    buzz = low(np.sign(np.sin(2 * np.pi * 100 * tm(.45))) * np.exp(-7 * tm(.45)), 2400); put(buzz, SIGN, .05, .3)
    for i, m in enumerate((60, 64, 67, 72, 76, 79, 84)): put(bell(m, 2.6), SIGN + i * .035, .062, (i - 3) / 5)
    put(pluck(76, .3, 14), WINK_A + .05, .13); put(pluck(83, .5, 10), WINK_A + .19, .13)      # wink
    for i in range(9): put(pluck(88 - 2 * i, .12, 30), PAY + i * .085, .07)                    # the sunglasses
    put(pluck(48, .8, 6), PAY + .8, .22); put(bell(84, 1.2), PAY + .8, .07)
    beat = .3125                                                                   # payday, a little dance
    for i in range(8):
        a = PAY + .95 + i * beat - (i > 6) * 0; z = tm(.3)
        put(np.sin(2 * np.pi * np.cumsum(48 + 80 * np.exp(-30 * z)) / SR) * np.exp(-13 * z), a, .22 if i % 2 == 0 else .0); put(pluck((41, 41, 45, 48, 43, 43, 47, 50)[i], .32, 7), a, .16)
        h = rs.normal(size=int(.05 * SR)) * np.exp(-90 * tm(.05)); put(h - low(h, 5000), a + beat / 2, .030, .2)
        for j in range(2): put(pluck((72, 76, 77, 81, 79, 77, 76, 79, 74, 79, 83, 86, 84, 83, 79, 76)[i * 2 + j], .5, 9), a + j * beat / 2, .072, (-.35, .35)[j])
    put(pluck(60, 1.2, 4), OUT_B, .06)
    for d, g in ((.127, .20), (.211, .15), (.337, .10)): k = int(d * SR); out += np.roll(out[:, ::-1], k, axis=0) * g      # a little room around it
    out *= .82 / np.abs(out).max()
    with wave.open(path, 'wb') as f: f.setnchannels(2); f.setsampwidth(2); f.setframerate(SR); f.writeframes((out * 32767).astype('<i2').tobytes())
    return out

def shot(a):
    i, fps, width, d = a; p = f'{d}/{i:04d}.png'
    subprocess.run(['rsvg-convert', '-w', str(width), '-o', p], input=frame(i / fps).encode(), check=True); return p
def film(out, width=1600, fps=30):
    os.nice(10)
    with tempfile.TemporaryDirectory() as d:
        with Pool(2) as pool: n = len(pool.map(shot, [(i, fps, width, d) for i in range(int(T * fps))], 8))
        sound(d + '/sound.wav')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', str(fps), '-i', d + '/%04d.png', '-i', d + '/sound.wav', '-c:a', 'aac', '-b:a', '256k', '-t', str(T), '-c:v', 'libx264', '-crf', '17', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out], check=True)
    print(n, 'frames ->', out)
if __name__ == '__main__':
    if sys.argv[1] == 'film': film(sys.argv[2], *map(int, sys.argv[3:5]))
    elif sys.argv[1] == 'sound': sound(sys.argv[2])
    else: sys.stdout.write(frame(float(sys.argv[2])))
