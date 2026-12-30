#!/usr/bin/env python3
"""Renders the whole loop, one picture per process. film3d.py OUTDIR WIDTH SAMPLES FPS WORKERS [every] [moments per picture]"""
import os, sys, time
from concurrent.futures import ProcessPoolExecutor
os.environ['OMP_NUM_THREADS'] = os.environ['OPENBLAS_NUM_THREADS'] = '1'
import puppets as p
out, w, spp, fps, k = sys.argv[1], *map(int, sys.argv[2:6]); step = int(sys.argv[6]) if len(sys.argv) > 6 else 1; parts = int(sys.argv[7]) if len(sys.argv) > 7 else 4
def one(i):
    f = f'{out}/f{i:04d}.png'
    if not os.path.exists(f): p.still(i / fps, f + '.part.png', w, spp, .5 / fps, parts); os.rename(f + '.part.png', f)
    return i
if __name__ == '__main__':
    os.makedirs(out, exist_ok=True); n = round(p.nw.T * fps); a = time.time(); todo = list(range(0, n, step))
    with ProcessPoolExecutor(k) as ex:
        for j, i in enumerate(ex.map(one, todo), 1):
            if j % 60 == 0 or j == len(todo): print(j, 'of', len(todo), round(time.time() - a), 's', flush=True)
