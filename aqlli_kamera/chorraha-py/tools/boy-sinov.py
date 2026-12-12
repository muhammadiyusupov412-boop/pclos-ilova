"""StaturePrior ni sintetik geometriyada sinaydi.

Kamera modeli: piksel_balandlik(y) = a*y + b. Kattalar 1.70 m, bolalar
turli bo'yda. Shovqin va chetdan chiqqan ramkalar qo'shiladi.

    .venv/bin/python tools/boy-sinov.py
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from kamera.core.stature import StaturePrior

A, B = 0.42, 0.06          # kutilgan kattalar balandligi: 0.42*y + 0.06
KATTA_M = 1.70


def sahna(n_katta, n_bola, bola_boy_m, shovqin=0.04, chetdan=0, urugh=1):
    rnd = random.Random(urugh)
    sp = StaturePrior()
    haqiqat = {}
    tid = 0
    for kim, n, boy in (('kattalar', n_katta, KATTA_M), ('bola', n_bola, bola_boy_m)):
        for _ in range(n):
            tid += 1
            y = rnd.uniform(0.25, 0.95)
            exp = A * y + B
            h = exp * (boy / KATTA_M) * (1.0 + rnd.gauss(0, shovqin))
            for _ in range(4):                       # bir necha kadr
                sp.observe(tid, y + rnd.gauss(0, 0.004),
                           h * (1.0 + rnd.gauss(0, 0.02)))
            haqiqat[tid] = kim
    for _ in range(chetdan):                         # buzuq ramkalar
        tid += 1
        y = rnd.uniform(0.25, 0.95)
        for _ in range(4):
            sp.observe(tid, y, (A * y + B) * rnd.uniform(0.25, 2.2))
        haqiqat[tid] = '?'
    return sp, haqiqat


def baho(nom, sp, haqiqat):
    ok = sp.fit()
    tp = fp = fn = tn = 0
    for tid, kim in haqiqat.items():
        if kim == '?':
            continue
        v = sp.verdict_for(tid)
        topildi = (v.age == 'bola')
        if kim == 'bola':
            tp += topildi; fn += not topildi
        else:
            fp += topildi; tn += not topildi
    p = tp / (tp + fp) if tp + fp else float('nan')
    r = tp / (tp + fn) if tp + fn else float('nan')
    f1 = 2 * p * r / (p + r) if p == p and r == r and p + r else 0.0
    xato_a = abs(sp.a - A) / A if sp.a else float('nan')
    print(f"{nom:34s} mos={'ha ' if ok else 'yo‘q'} "
          f"sifat={sp.fit_quality:5.3f} a_xato={xato_a:5.1%}  "
          f"bola TP={tp} FP={fp} FN={fn}  F1={f1:.2f}")


print(f"Kutilgan chiziq: h = {A}*y + {B}   (kattalar 1.70 m)\n")
hdr = f"{'sinov':34s} {'moslik':8s} {'':12s}  natija"
print(hdr); print('-' * 100)

baho("20 katta, 5 bola (1.20 m)", *sahna(20, 5, 1.20))
baho("20 katta, 5 bola (1.40 m)", *sahna(20, 5, 1.40))
baho("20 katta, 5 bola (1.55 m)", *sahna(20, 5, 1.55))
baho("20 katta, 5 bola + 5 buzuq ramka", *sahna(20, 5, 1.30, chetdan=5))
baho("20 katta, 5 bola, shovqin 8%", *sahna(20, 5, 1.30, shovqin=0.08))
baho("8 katta, 2 bola (yetarli emas)", *sahna(8, 2, 1.30))
baho("10 katta, 20 bola (bolalar ko‘p)", *sahna(10, 20, 1.30))
baho("25 katta, 0 bola", *sahna(25, 0, 1.30))

print("\nTurli urug' bilan 10 marta (20 katta, 5 bola 1.30 m):")
f1s = []
for u in range(10):
    sp, hq = sahna(20, 5, 1.30, urugh=u)
    sp.fit()
    tp = sum(1 for t, k in hq.items() if k == 'bola' and sp.verdict_for(t).age == 'bola')
    fp = sum(1 for t, k in hq.items() if k == 'kattalar' and sp.verdict_for(t).age == 'bola')
    f1s.append((tp, fp))
print('  (TP, FP):', f1s)
print(f"  jami TP={sum(a for a,_ in f1s)}/50  FP={sum(b for _,b in f1s)}/200")


# ─────────────────── chegara tanlash ───────────────────
print("\n\nChegarani tanlash — 30 urug', har birida 20 kattalar + bolalar")
print("(bola bo'ylari real taqsimot: 1.10–1.55 m aralash)\n")
import statistics as _st

def aralash_sahna(urugh):
    rnd = random.Random(1000 + urugh)
    sp = StaturePrior()
    hq = {}
    tid = 0
    for _ in range(20):
        tid += 1
        y = rnd.uniform(0.25, 0.95); exp = A * y + B
        h = exp * (1.0 + rnd.gauss(0, 0.045))      # kattalar bo'yi ham tarqoq
        for _ in range(4):
            sp.observe(tid, y + rnd.gauss(0, .004), h * (1 + rnd.gauss(0, .02)))
        hq[tid] = ('kattalar', 1.70)
    for _ in range(8):
        tid += 1
        boy = rnd.uniform(1.10, 1.55)
        y = rnd.uniform(0.25, 0.95); exp = A * y + B
        h = exp * (boy / KATTA_M) * (1 + rnd.gauss(0, .04))
        for _ in range(4):
            sp.observe(tid, y + rnd.gauss(0, .004), h * (1 + rnd.gauss(0, .02)))
        hq[tid] = ('bola', boy)
    return sp, hq

print(f"{'chegara':>8s} {'≈bo‘y m':>8s} {'aniqlik':>8s} {'to‘liqlik':>10s} {'F1':>6s}"
      f"   {'<1.3 m to‘liqlik':>17s}")
print('-' * 70)
for thr in (0.74, 0.78, 0.82, 0.86, 0.90, 0.94):
    TP = FP = FN = 0; kichik_tp = kichik_n = 0
    for u in range(30):
        sp, hq = aralash_sahna(u)
        sp.child_ratio = thr
        sp.fit()
        for t, (kim, boy) in hq.items():
            topildi = sp.verdict_for(t).age == 'bola'
            if kim == 'bola':
                TP += topildi; FN += not topildi
                if boy < 1.30:
                    kichik_n += 1; kichik_tp += topildi
            else:
                FP += topildi
    p = TP / (TP + FP) if TP + FP else float('nan')
    r = TP / (TP + FN) if TP + FN else 0.0
    f1 = 2 * p * r / (p + r) if p == p and p + r else 0.0
    print(f"{thr:8.2f} {thr*1.70:8.2f} {p:8.2%} {r:10.2%} {f1:6.2f}"
          f"   {kichik_tp/max(1,kichik_n):17.2%}")
