"""Haqiqiy trekka o'xshash ketma-ketlikda agregatorlarni o'lchaydi.

Oldingi o'lchov ko'rsatdi: trek ichidagi shovqinning asosiy manbai — odamning
yaqinlashib-uzoqlashishi, ya'ni KROP O'LCHAMI. Shuning uchun bu yerda trek
"odam yurib kelyapti" degan o'lcham ketma-ketligi sifatida modellashtiriladi
va har bir o'lchamdagi model javobi haqiqatan hisoblab olinadi.

    .venv/bin/python tools/jins-trek.py
"""
import math
import os
import statistics as st
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from PIL import Image

from kamera.attr_classifier import AttrClassifier
from kamera.core.box import Box

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KROP = os.path.join(ROOT, 'tests', '.natija', 'jins-kroplar')

# Trek turlari: 5 ta namuna olinadigan krop balandliklari (px)
TREK_TURLARI = {
    'yaqinlashadi':  [70, 95, 125, 165, 215],
    'uzoqlashadi':   [215, 165, 125, 95, 70],
    'uzoqda qoladi': [55, 62, 70, 64, 58],
    'yaqinda':       [160, 190, 220, 250, 280],
    'juda uzoqda':   [42, 48, 55, 50, 45],
}


def yorliqlar():
    out = []
    for line in open(os.path.join(ROOT, 'tests', 'jins-yorliq.tsv'), encoding='utf-8'):
        line = line.strip()
        if line and not line.startswith('#') and not line.startswith('fayl'):
            fn, j = line.split('\t'); out.append((fn, j))
    return out


# ───────────────────── agregatorlar ─────────────────────
def _mean(ns):
    return sum(f for f, _ in ns) / len(ns)


def ilovadagidek(ns):
    m = _mean(ns)
    return 'ayol' if m >= 0.55 else 'erkak' if m <= 0.45 else 'noaniq'


def hozirgi(ns):
    """Hozirgi kod: tarqoqlik > 0.30 bo'lsa noaniq."""
    f = [x for x, _ in ns]
    if len(f) < 2 or (max(f) - min(f)) > 0.30:
        return 'noaniq'
    m = sum(f) / len(f)
    return 'ayol' if m >= 0.55 else 'erkak' if m <= 0.45 else 'noaniq'


def tasmasiz(ns):
    return 'ayol' if _mean(ns) >= 0.5 else 'erkak'


def _w_mean(ns, w):
    s = sum(w) or 1.0
    return sum(k * f for k, (f, _) in zip(w, ns)) / s


def olchamga_kv(ns):
    """sqrt(h) og'irlik — hozirgi koddagi o'chiq variant."""
    m = _w_mean(ns, [math.sqrt(max(1.0, h)) for _, h in ns])
    return 'ayol' if m >= 0.5 else 'erkak'


def olchamga_kvadrat(ns):
    m = _w_mean(ns, [max(1.0, h) ** 2 for _, h in ns])
    return 'ayol' if m >= 0.5 else 'erkak'


def eng_katta(ns):
    f = max(ns, key=lambda t: t[1])[0]
    return 'ayol' if f >= 0.5 else 'erkak'


def eng_katta_2(ns):
    top = sorted(ns, key=lambda t: -t[1])[:2]
    m = sum(f for f, _ in top) / len(top)
    return 'ayol' if m >= 0.5 else 'erkak'


def _pol(ns, pol):
    """Faqat `pol` px dan katta kroplarni ishlatadi."""
    return [t for t in ns if t[1] >= pol]


def pol_80(ns):
    s = _pol(ns, 80)
    return 'noaniq' if not s else ('ayol' if _mean(s) >= 0.5 else 'erkak')


def pol_100(ns):
    s = _pol(ns, 100)
    return 'noaniq' if not s else ('ayol' if _mean(s) >= 0.5 else 'erkak')


def pol_120(ns):
    s = _pol(ns, 120)
    return 'noaniq' if not s else ('ayol' if _mean(s) >= 0.5 else 'erkak')


def pol80_ogirlik(ns):
    """TAVSIYA: 80 px dan katta namunalar, h^2 og'irlik bilan."""
    s = _pol(ns, 80)
    if not s:
        return 'noaniq'
    m = _w_mean(s, [h ** 2 for _, h in s])
    return 'ayol' if m >= 0.5 else 'erkak'


def pol80_ogirlik_tasma(ns):
    """Yuqoridagidek, lekin 0.5 ga juda yaqin bo'lsa noaniq."""
    s = _pol(ns, 80)
    if not s:
        return 'noaniq'
    m = _w_mean(s, [h ** 2 for _, h in s])
    return 'ayol' if m >= 0.56 else 'erkak' if m <= 0.44 else 'noaniq'


def _top_mean(ns, k):
    top = sorted(ns, key=lambda t: -t[1])[:k]
    return sum(f for f, _ in top) / len(top), max(h for _, h in ns)


def eng_katta_3(ns):
    m, _ = _top_mean(ns, 3)
    return 'ayol' if m >= 0.5 else 'erkak'


def _k2_pol(ns, pol):
    """Eng katta 2 krop; lekin eng kattasi ham `pol` dan kichik bo'lsa — noaniq."""
    m, mx = _top_mean(ns, 2)
    if mx < pol:
        return 'noaniq'
    return 'ayol' if m >= 0.5 else 'erkak'


def k2_pol60(ns):
    return _k2_pol(ns, 60)


def k2_pol70(ns):
    return _k2_pol(ns, 70)


def k2_pol90(ns):
    return _k2_pol(ns, 90)


def k2_pol70_tasma(ns):
    """TAVSIYA nomzodi: eng katta 2 krop + 70 px poli + tor o'lik tasma."""
    m, mx = _top_mean(ns, 2)
    if mx < 70:
        return 'noaniq'
    return 'ayol' if m >= 0.53 else 'erkak' if m <= 0.47 else 'noaniq'


VARIANTLAR = [
    ('ilovadagidek (0.45/0.55)', ilovadagidek),
    ('hozirgi kod (tarqoqlik)', hozirgi),
    ('oddiy o‘rtacha, 0.5', tasmasiz),
    ('og‘irlik sqrt(h)', olchamga_kv),
    ('og‘irlik h²', olchamga_kvadrat),
    ('faqat eng katta krop', eng_katta),
    ('eng katta 2 krop', eng_katta_2),
    ('pol 80 px', pol_80),
    ('pol 100 px', pol_100),
    ('pol 120 px', pol_120),
    ('pol 80 px + h² og‘irlik', pol80_ogirlik),
    ('pol 80 + h² + tasma 0.44/0.56', pol80_ogirlik_tasma),
    ('eng katta 3 krop', eng_katta_3),
    ('eng katta 2 + pol 60 px', k2_pol60),
    ('eng katta 2 + pol 70 px', k2_pol70),
    ('eng katta 2 + pol 90 px', k2_pol90),
    ('eng katta 2 + pol 70 + tasma', k2_pol70_tasma),
]


def main():
    att = AttrClassifier.create_or_none(os.path.join(ROOT, 'modellar',
                                                     'pa100k_attr.onnx'))
    assert att is not None, AttrClassifier.last_error

    # Har bir odam uchun har bir kerakli o'lchamdagi javobni oldindan hisoblaymiz
    kerak = sorted({h for v in TREK_TURLARI.values() for h in v})
    jadval = {}
    for fn, jins in yorliqlar():
        img = Image.open(os.path.join(KROP, fn)).convert('RGB')
        row = {}
        for h in kerak:
            w = max(4, round(img.width * h / img.height))
            a = att.classify(img.resize((w, h), Image.BILINEAR),
                             Box(0, 0, float(w), float(h)))
            if a is not None:
                row[h] = a.female
        jadval[fn] = (jins, row)

    treklar = []
    for fn, (jins, row) in jadval.items():
        for tur, hs in TREK_TURLARI.items():
            ns = [(row[h], float(h)) for h in hs if h in row]
            if len(ns) >= 2:
                treklar.append((tur, jins, ns))

    print(f"{len(treklar)} ta trek ({len(jadval)} odam × {len(TREK_TURLARI)} holat)\n")

    hdr = (f"{'variant':32s} {'javob':>6s} {'aniqlik':>8s} {'TO‘G‘RI':>8s} "
           f"{'xato':>5s} {'noaniq':>7s}")
    print(hdr); print('-' * len(hdr))
    natija = []
    for nom, fn_ in VARIANTLAR:
        javob = togri = 0
        for _, jins, ns in treklar:
            v = fn_(ns)
            if v == 'noaniq':
                continue
            javob += 1
            togri += (v == jins)
        n = len(treklar)
        natija.append((togri, nom, javob, n))
        print(f"{nom:32s} {javob/n:6.0%} "
              f"{(togri/javob if javob else float('nan')):8.0%} "
              f"{togri:8d} {javob-togri:5d} {(n-javob)/n:7.0%}")

    eng = max(natija)
    print(f"\nEng ko'p TO'G'RI javob: «{eng[1]}» — {eng[0]}/{eng[3]}")

    # Trek turi bo'yicha
    print(f"\nTrek turi bo'yicha (tavsiya: eng katta 2 + pol 70 px):")
    print(f"{'trek turi':16s} {'n':>4s} {'javob':>6s} {'aniqlik':>8s}")
    print('-' * 38)
    for tur in TREK_TURLARI:
        sel = [t for t in treklar if t[0] == tur]
        javob = togri = 0
        for _, jins, ns in sel:
            v = k2_pol70(ns)
            if v != 'noaniq':
                javob += 1; togri += (v == jins)
        print(f"{tur:16s} {len(sel):4d} {javob/len(sel):6.0%} "
              f"{(togri/javob if javob else float('nan')):8.0%}")


if __name__ == '__main__':
    main()
