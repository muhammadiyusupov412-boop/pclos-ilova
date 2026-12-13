"""Jins boshini o'lchaydi: ajrata oladimi, qaysi chegara eng yaxshi,
flip-TTA yordam beradimi, krop o'lchami qanchalik muhim.

    .venv/bin/python tools/jins-olchov.py

Yorliqlar `tests/jins-yorliq.tsv` da — har bir krop ko'z bilan tekshirilgan.
"""
import os
import statistics as st
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import numpy as np
from PIL import Image

from kamera.attr_classifier import AttrClassifier
from kamera.core.box import Box

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KROP = os.path.join(ROOT, 'tests', '.natija', 'jins-kroplar')
YORLIQ = os.path.join(ROOT, 'tests', 'jins-yorliq.tsv')
MODELS = os.path.join(ROOT, 'modellar')


def auc(pos, neg):
    if not pos or not neg:
        return float('nan')
    y = sum(1.0 if p > n else 0.5 if p == n else 0.0 for p in pos for n in neg)
    return y / (len(pos) * len(neg))


def yorliqlar():
    out = []
    for line in open(YORLIQ, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#') or line.startswith('fayl'):
            continue
        fn, jins = line.split('\t')
        out.append((fn, jins))
    return out


def full_box(img):
    return Box(0.0, 0.0, float(img.width), float(img.height))


def main():
    att = AttrClassifier.create_or_none(os.path.join(MODELS, 'pa100k_attr.onnx'))
    assert att is not None, AttrClassifier.last_error

    rows = []
    for fn, jins in yorliqlar():
        img = Image.open(os.path.join(KROP, fn)).convert('RGB')
        # krop allaqachon kesilgan — butun rasmni beramiz
        a = att.classify(img, full_box(img))
        af = att.classify(img.transpose(Image.FLIP_LEFT_RIGHT), full_box(img))
        if a is None or af is None:
            continue
        rows.append(dict(fayl=fn, jins=jins, h=img.height,
                         f=a.female, f_flip=af.female,
                         f_tta=(a.female + af.female) / 2.0))

    ay = [r for r in rows if r['jins'] == 'ayol']
    er = [r for r in rows if r['jins'] == 'erkak']
    print(f"{len(rows)} krop: {len(er)} erkak, {len(ay)} ayol\n")

    print("Ajratish qobiliyati (ayol ehtimoli ayollarda yuqoriroqmi?)")
    print(f"{'usul':14s} {'AUC':>6s}")
    print('-' * 22)
    for nom, kalit in (('xom', 'f'), ('faqat flip', 'f_flip'), ('TTA (o‘rtacha)', 'f_tta')):
        print(f"{nom:14s} {auc([r[kalit] for r in ay], [r[kalit] for r in er]):6.3f}")

    print(f"\n{'':14s} {'o‘rtacha':>9s} {'median':>8s} {'min':>7s} {'maks':>7s}")
    print('-' * 50)
    for nom, sel in (('erkak', er), ('ayol', ay)):
        v = [r['f_tta'] for r in sel]
        print(f"{nom:14s} {st.mean(v):9.3f} {st.median(v):8.3f} "
              f"{min(v):7.3f} {max(v):7.3f}")

    # Chegara va "noaniq" tasmasi
    print("\nChegara tasmasi: [past, yuqori] oralig'i -> noaniq")
    print(f"{'past':>6s} {'yuqori':>7s} {'javob berildi':>14s} "
          f"{'javob berilganda aniqlik':>25s}")
    print('-' * 56)
    for lo, hi in ((0.50, 0.50), (0.45, 0.55), (0.40, 0.60),
                   (0.35, 0.65), (0.30, 0.70), (0.25, 0.75)):
        javob = togri = 0
        for r in rows:
            f = r['f_tta']
            if f >= hi:
                javob += 1; togri += (r['jins'] == 'ayol')
            elif f <= lo:
                javob += 1; togri += (r['jins'] == 'erkak')
        print(f"{lo:6.2f} {hi:7.2f} {javob/len(rows):13.0%} "
              f"{(togri/javob if javob else float('nan')):25.0%}")

    print("\nFlip bilan xom o'rtasidagi farq (bir xil odam, bir xil kadr):")
    d = [abs(r['f'] - r['f_flip']) for r in rows]
    print(f"  o'rtacha {st.mean(d):.3f}   median {st.median(d):.3f}   "
          f"maks {max(d):.3f}")
    print("  Bu modelning O'Z ichki shovqini — kadr ham, odam ham o'zgarmagan.")

    print("\nKrop balandligi bo'yicha aniqlik (chegara 0.5):")
    print(f"{'balandlik':>14s} {'n':>4s} {'aniqlik':>8s}")
    for lo, hi in ((90, 200), (200, 400), (400, 10000)):
        sel = [r for r in rows if lo <= r['h'] < hi]
        if not sel:
            continue
        t = sum(1 for r in sel
                if (r['f_tta'] >= 0.5) == (r['jins'] == 'ayol'))
        print(f"{lo:6d}-{hi if hi < 10000 else 0:<7d} {len(sel):4d} {t/len(sel):8.0%}")

    print("\nXato bo'lganlar (chegara 0.5, TTA):")
    for r in sorted(rows, key=lambda r: r['f_tta']):
        if (r['f_tta'] >= 0.5) != (r['jins'] == 'ayol'):
            print(f"  {r['fayl']:22s} haqiqiy={r['jins']:6s} ayol_ehtimol={r['f_tta']:.3f}")


if __name__ == '__main__':
    main()
