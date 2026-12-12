"""Bo'y chizig'ini moslashning IKKI usulini taqqoslaydi.

Nega kerak: tezlik va masofa `h_kamera = 1.70/a` ga TO'G'RIDAN-TO'G'RI
proporsional. Ya'ni chiziq qiyaligidagi 10% xato tezlikda ham 10% xato
beradi. Shuning uchun qiyalikni iloji boricha aniq topish kerak.

Usul A (hozirgi): har trekdan bitta vakil nuqta (median y, median h) olinadi
va hammasiga bitta chiziq moslanadi. Muammo: odamlarning bo'yi har xil
(kattalarda standart chetlanish ≈ 7 sm), shuning uchun nuqtalar chiziq
atrofida sochilib, QIYALIK chayqaladi.

Usul B (yangi): bitta odamning o'zi turli masofada ko'rinadi. Uning uchun
    h = (H/h_kam)·(y − y₀)
va H NOMA'LUM bo'lsa ham, ikki kuzatuvdan y₀ ni yechib olish mumkin:
    y₀ = (y₁·h₂ − y₂·h₁) / (h₂ − h₁)
Ya'ni UFQ har bir odamdan alohida, uning bo'yini bilmasdan chiqadi. Keyin
y₀ ma'lum bo'lgach, masshtab populyatsiyadan olinadi (median bo'y = 1.70 m).

Shunday qilib bo'y tarqoqligi ufqqa ta'sir qilmaydi.

    .venv/bin/python tools/boy-chiziq-olchov.py
"""
import math
import os
import random
import sys
from statistics import median

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from kamera.core.stature import StaturePrior

W, H, FPS = 1280, 960, 12
H_KAM, F_PX, V0 = 7.0, 1800.0, -420.0
A_TRUE = 1.70 / H_KAM
B_TRUE = -1.70 * V0 / (H_KAM * H)
BOY_MU, BOY_SD = 1.70, 0.07          # kattalar bo'yi, real tarqoqlik


def piyoda(rnd, jitter, boy=None):
    """Kadrda qoladigan tasodifiy yo'l -> [(y_norm, h_norm)]."""
    boy = boy if boy is not None else max(1.45, rnd.gauss(BOY_MU, BOY_SD))
    for _ in range(50):
        R0, R1 = rnd.uniform(11, 24), rnd.uniform(11, 24)
        if abs(R1 - R0) < 2.0:
            continue
        X0 = rnd.uniform(-0.28 * R0, 0.28 * R0)
        X1 = rnd.uniform(-0.28 * R1, 0.28 * R1)
        tez = max(0.6, rnd.gauss(1.35, 0.2))
        yol = math.hypot(X1 - X0, R1 - R0)
        n = int(round(yol / tez * FPS))
        if n < 12:
            continue
        obs, ok = [], True
        for k in range(n + 1):
            s = k / n
            X, R = X0 + (X1 - X0) * s, R0 + (R1 - R0) * s
            u = W / 2 + X * F_PX / R + rnd.gauss(0, jitter)
            v = V0 + F_PX * H_KAM / R + rnd.gauss(0, jitter)
            h = F_PX * boy / R + rnd.gauss(0, jitter)
            if not (40 < u < W - 40 and 0 < v < H and h > 40):
                ok = False
                break
            obs.append((v / H, h / H))
        if ok and len(obs) >= 12:
            return obs, boy
    return None, None


# ───────────────── usul B ─────────────────
MIN_H_RATIO = 1.15      # juftlikda balandlik shuncha marta farq qilsin


def ufq_trekdan(obs):
    """Bitta trekdan ufq y₀ (odamning bo'yini bilmasdan)."""
    n = len(obs)
    yechim = []
    for i in range(n):
        y1, h1 = obs[i]
        for j in range(i + 1, n):
            y2, h2 = obs[j]
            if h1 <= 0 or h2 <= 0:
                continue
            if max(h1, h2) / min(h1, h2) < MIN_H_RATIO:
                continue                   # juda yaqin -> yechim beqaror
            d = h2 - h1
            if abs(d) < 1e-9:
                continue
            yechim.append((y1 * h2 - y2 * h1) / d)
    return median(yechim) if len(yechim) >= 3 else None


def usul_b(treklar):
    """[(a, b)] — ufq trek ichidan, masshtab populyatsiyadan."""
    y0s = [u for u in (ufq_trekdan(o) for o in treklar) if u is not None]
    if len(y0s) < 3:
        return None
    y0 = median(y0s)
    a_lar = []
    for obs in treklar:
        v = [h / (y - y0) for y, h in obs if (y - y0) > 1e-6 and h > 0]
        if v:
            a_lar.append(median(v))
    if len(a_lar) < 3:
        return None
    a = median(a_lar)
    return a, -a * y0, len(y0s)


def main():
    print(f"haqiqiy: a = {A_TRUE:.4f}, b = {B_TRUE:.4f}, "
          f"ufq y₀ = {V0/H:.4f}, h_kamera = {H_KAM} m")
    print(f"bo'y tarqoqligi: N({BOY_MU}, {BOY_SD}) m\n")
    print(f"{'piyoda':>7} {'titrash':>8} │ "
          f"{'A: h_kam xato':>14} {'A: ufq xato':>12} │ "
          f"{'B: h_kam xato':>14} {'B: ufq xato':>12}")
    print('-' * 80)
    TAKROR = 30
    for n_ped in (12, 25, 50, 100, 200):
        for jit in (1.0, 3.0):
            xa, ua, xb, ub = [], [], [], []
            for seed in range(TAKROR):
                rnd = random.Random(seed * 7919 + n_ped)
                treklar = []
                while len(treklar) < n_ped:
                    o, _ = piyoda(rnd, jit)
                    if o:
                        treklar.append(o)
                # ── usul A: hozirgi StaturePrior ──
                sp = StaturePrior(min_tracks=3)
                for i, obs in enumerate(treklar):
                    for y, h in obs:
                        sp.observe(i, y, h)
                sp.fit()
                if sp.a:
                    xa.append(abs(1.70 / sp.a - H_KAM) / H_KAM)
                    ua.append(abs(-sp.b / sp.a - V0 / H))
                # ── usul B ──
                r = usul_b(treklar)
                if r:
                    a, b, _ = r
                    xb.append(abs(1.70 / a - H_KAM) / H_KAM)
                    ub.append(abs(-b / a - V0 / H))
            f = lambda v: f"{median(v):.1%}" if v else '—'
            g = lambda v: f"{median(v):.4f}" if v else '—'
            print(f"{n_ped:>7} {jit:>8.1f} │ {f(xa):>14} {g(ua):>12} │ "
                  f"{f(xb):>14} {g(ub):>12}")
    print("\nIzoh: 'h_kam xato' tezlikdagi xatoga TENG (tezlik ∝ h_kamera).")


if __name__ == '__main__':
    main()
