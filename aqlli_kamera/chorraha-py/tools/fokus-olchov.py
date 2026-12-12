"""Fokus masofasini populyatsiyadan topish uchun NECHTA piyoda kerak?

Yer tekisligida tasodifiy piyodalar yaratiladi (yo'nalish tasodifiy, tezlik
N(1.35, 0.20) m/s — HCM ga yaqin), haqiqiy kamera modeli bilan proyeksiya
qilinadi, ramka titrashi qo'shiladi. So'ng `focal_from_tracks` natijasi
haqiqiy f bilan solishtiriladi.

    .venv/bin/python tools/fokus-olchov.py
"""
import math
import os
import random
import sys
from statistics import median

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from kamera.core.ground import GroundPlane, focal_from_tracks

W, H = 1280, 960
FPS = 12
H_KAM, F_PX, V0 = 7.0, 1800.0, -420.0
A = 1.70 / H_KAM
B = -1.70 * V0 / (H_KAM * H)
TEZ_MU, TEZ_SD = 1.35, 0.20


def piyoda(rnd, jitter):
    """Tasodifiy to'g'ri chiziqli yo'l; kadrda qoladigan qilib tanlanadi."""
    for _ in range(60):
        R0 = rnd.uniform(11.0, 24.0)
        R1 = rnd.uniform(11.0, 24.0)
        if abs(R1 - R0) < 1.0 and rnd.random() < 0.5:
            continue
        X0 = rnd.uniform(-0.30 * R0, 0.30 * R0)
        X1 = rnd.uniform(-0.30 * R1, 0.30 * R1)
        tez = max(0.5, rnd.gauss(TEZ_MU, TEZ_SD))
        yol = math.hypot(X1 - X0, R1 - R0)
        if yol < 4.0:
            continue
        n = int(round(yol / tez * FPS))
        if n < 14:
            continue
        pts, ok = [], True
        for k in range(n + 1):
            s = k / n
            X, R = X0 + (X1 - X0) * s, R0 + (R1 - R0) * s
            u = W / 2 + X * F_PX / R + rnd.gauss(0, jitter)
            v = V0 + F_PX * H_KAM / R + rnd.gauss(0, jitter)
            if not (40 < u < W - 40 and 0 < v < H):
                ok = False
                break
            pts.append((k / FPS, u, v))
        if ok and len(pts) > 14:
            return pts, tez
    return None, None


def main():
    print(f"haqiqiy f = {F_PX:.0f} px (fov "
          f"{math.degrees(2*math.atan((W/2)/F_PX)):.1f}°), "
          f"kamera {H_KAM} m, tezlik N({TEZ_MU}, {TEZ_SD})")
    gp_def = GroundPlane.from_line(A, B, W, H)
    print(f"standart taxmin (fov 65°): f = {gp_def.f_px:.0f} px, "
          f"xato {(gp_def.f_px-F_PX)/F_PX:+.1%}\n")

    print(f"{'piyoda':>7} {'titrash':>8} {'yechildi':>9} {'f median':>9} "
          f"{'xato med':>9} {'xato 90%':>9}")
    print('-' * 56)
    for n_ped in (10, 20, 40, 80, 160, 320):
        for jit in (1.0, 3.0):
            xatolar, yechildi = [], 0
            TAKROR = 25
            for seed in range(TAKROR):
                rnd = random.Random(seed * 977 + n_ped)
                tr = []
                while len(tr) < n_ped:
                    p, _ = piyoda(rnd, jit)
                    if p:
                        tr.append(p)
                r = focal_from_tracks(A, B, W, H, tr)
                if r:
                    yechildi += 1
                    xatolar.append(abs(r[0] - F_PX) / F_PX)
            if xatolar:
                xatolar.sort()
                p90 = xatolar[min(len(xatolar) - 1, int(0.9 * len(xatolar)))]
                print(f"{n_ped:>7} {jit:>8.1f} {yechildi}/{TAKROR:<7} "
                      f"{'':>9} {median(xatolar):>8.1%} {p90:>9.1%}")
            else:
                print(f"{n_ped:>7} {jit:>8.1f} {yechildi}/{TAKROR:<7} "
                      f"{'—':>9} {'—':>9} {'—':>9}")
    print("\nIzoh: 'xato med' — f ning nisbiy xatosi. Chuqurlikda yurgan")
    print("piyodaning tezlik xatosi shunga teng; yon yurganida esa ~0.")


if __name__ == '__main__':
    main()
