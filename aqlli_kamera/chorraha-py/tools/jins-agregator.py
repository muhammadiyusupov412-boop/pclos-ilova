"""Bir nechta namunani qanday birlashtirish kerak? Variantlarni o'lchaydi.

Yorliqlangan kroplardan SUN'IY TREK yasaladi: haqiqiy trekda har kadrda
ramka biroz siljiydi va o'lchami o'zgaradi, shuning uchun bu yerda ham
krop tasodifiy qirqiladi va masshtablanadi. Model shu namunalarda qanday
tebranishini ko'ramiz va agregatorni shunga qarab tanlaymiz.

    .venv/bin/python tools/jins-agregator.py
"""
import math
import os
import random
import statistics as st
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from PIL import Image

from kamera.attr_classifier import AttrClassifier
from kamera.core.box import Box

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KROP = os.path.join(ROOT, 'tests', '.natija', 'jins-kroplar')
YORLIQ = os.path.join(ROOT, 'tests', 'jins-yorliq.tsv')
MODELS = os.path.join(ROOT, 'modellar')

N_NAMUNA = 5          # ilovadagi attrSamples
TAKROR = 6            # har krop uchun necha marta trek yasaymiz


def yorliqlar():
    out = []
    for line in open(YORLIQ, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#') or line.startswith('fayl'):
            continue
        fn, jins = line.split('\t')
        out.append((fn, jins))
    return out


def trek_namunalari(att, img, rnd, n=N_NAMUNA):
    """Haqiqiy trekdagi kabi tebranuvchi namunalar: ramka siljiydi va
    o'lchami o'zgaradi, odam esa o'sha-o'sha."""
    out = []
    W, H = img.size
    for _ in range(n):
        dx = rnd.uniform(-0.05, 0.05) * W
        dy = rnd.uniform(-0.05, 0.05) * H
        sc = rnd.uniform(0.90, 1.10)
        w, h = W * sc, H * sc
        x1 = (W - w) / 2 + dx
        y1 = (H - h) / 2 + dy
        b = Box(x1, y1, x1 + w, y1 + h)
        a = att.classify(img, b)
        if a is not None:
            out.append((a.female, h))          # (ehtimol, krop balandligi)
    return out


# ───────────────────── agregator variantlari ─────────────────────
def oddiy(ns, lo=0.45, hi=0.55, **kw):
    """Ilovadagidek: oddiy o'rtacha + o'lik tasma."""
    m = sum(f for f, _ in ns) / len(ns)
    return 'ayol' if m >= hi else 'erkak' if m <= lo else 'noaniq'


def tasmasiz(ns, **kw):
    """O'lik tasmasiz, chegara 0.5."""
    m = sum(f for f, _ in ns) / len(ns)
    return 'ayol' if m >= 0.5 else 'erkak'


def tarqoqlik(ns, lo=0.45, hi=0.55, max_spread=0.30, **kw):
    """Hozirgi kod: maks-min tarqoqlik tekshiruvi."""
    f = [x for x, _ in ns]
    if len(f) < 2 or (max(f) - min(f)) > max_spread:
        return 'noaniq'
    m = sum(f) / len(f)
    return 'ayol' if m >= hi else 'erkak' if m <= lo else 'noaniq'


def _ogirlikli(ns, by_size):
    w = [math.sqrt(max(1.0, h)) if by_size else 1.0 for _, h in ns]
    s = sum(w) or 1.0
    m = sum(k * f for k, (f, _) in zip(w, ns)) / s
    return m, w, s


def ishonch_oraligi(ns, z=1.0, by_size=True, **kw):
    """Yangi: og'irlikli o'rtacha + ishonch oralig'i.

    Agar [m - z·SEM, m + z·SEM] oralig'i 0.5 ni KESIB O'TSA -> noaniq.
    Aks holda javob beriladi. Namuna ko'paygani sari SEM kichrayadi,
    ya'ni ko'proq javob beriladi — bu to'g'ri xulq.
    """
    if len(ns) < 2:
        return 'noaniq'
    m, w, s = _ogirlikli(ns, by_size)
    # og'irlikli dispersiya
    var = sum(k * (f - m) ** 2 for k, (f, _) in zip(w, ns)) / s
    neff = (s ** 2) / sum(k * k for k in w)          # samarali namuna soni
    sem = math.sqrt(var / max(1.0, neff - 1.0)) if neff > 1 else float('inf')
    if m - z * sem > 0.5:
        return 'ayol'
    if m + z * sem < 0.5:
        return 'erkak'
    return 'noaniq'


def kopchilik(ns, min_ulush=0.8, **kw):
    """Har namuna ovoz beradi; ovozlarning kamida 80% i bir tomonda bo'lsin."""
    ay = sum(1 for f, _ in ns if f >= 0.5)
    u = ay / len(ns)
    if u >= min_ulush:
        return 'ayol'
    if (1 - u) >= min_ulush:
        return 'erkak'
    return 'noaniq'


VARIANTLAR = [
    ('ilovadagidek (0.45/0.55)', oddiy, {}),
    ('tarqoqlik tekshiruvi (hozirgi)', tarqoqlik, {}),
    ('o‘lik tasmasiz (0.5)', tasmasiz, {}),
    ('ko‘pchilik 80%', kopchilik, {}),
    ('ishonch oralig‘i z=0.5', ishonch_oraligi, dict(z=0.5)),
    ('ishonch oralig‘i z=1.0', ishonch_oraligi, dict(z=1.0)),
    ('ishonch oralig‘i z=1.5', ishonch_oraligi, dict(z=1.5)),
    ('ishonch oralig‘i z=2.0', ishonch_oraligi, dict(z=2.0)),
    ('ishonch z=1.0, o‘lchamsiz', ishonch_oraligi, dict(z=1.0, by_size=False)),
]


def main():
    att = AttrClassifier.create_or_none(os.path.join(MODELS, 'pa100k_attr.onnx'))
    assert att is not None, AttrClassifier.last_error

    treklar = []            # (haqiqiy_jins, namunalar)
    for fn, jins in yorliqlar():
        img = Image.open(os.path.join(KROP, fn)).convert('RGB')
        for t in range(TAKROR):
            rnd = random.Random(hash(fn) % 10000 + t)
            ns = trek_namunalari(att, img, rnd)
            if ns:
                treklar.append((jins, ns))

    print(f"{len(treklar)} ta sun'iy trek "
          f"({len(yorliqlar())} krop × {TAKROR} takror, har biri {N_NAMUNA} namuna)\n")

    spreads = [max(f for f, _ in ns) - min(f for f, _ in ns) for _, ns in treklar]
    print(f"Bir trek ichidagi tarqoqlik (maks-min): o'rtacha {st.mean(spreads):.3f}, "
          f"median {st.median(spreads):.3f}, maks {max(spreads):.3f}")
    print(f"  0.30 dan katta: {sum(1 for s in spreads if s > 0.30)/len(spreads):.0%} "
          f"— hozirgi kod shularning hammasini 'noaniq' qiladi\n")

    hdr = (f"{'variant':34s} {'javob':>7s} {'aniqlik':>8s} {'xato':>6s} "
           f"{'noaniq':>7s}   {'to‘g‘ri/jami':>13s}")
    print(hdr); print('-' * len(hdr))
    for nom, fn_, kw in VARIANTLAR:
        javob = togri = 0
        for jins, ns in treklar:
            v = fn_(ns, **kw)
            if v == 'noaniq':
                continue
            javob += 1
            togri += (v == jins)
        n = len(treklar)
        print(f"{nom:34s} {javob/n:7.0%} "
              f"{(togri/javob if javob else float('nan')):8.0%} "
              f"{javob-togri:6d} {(n-javob)/n:7.0%}   {togri:5d}/{n:<7d}")

    print("\nIzoh: «aniqlik» — javob berilganlar ichida to'g'risi. Eng muhimi")
    print("to'g'ri javoblar SONI (oxirgi ustun): noaniq ham, xato ham foydasiz.")


if __name__ == '__main__':
    main()
