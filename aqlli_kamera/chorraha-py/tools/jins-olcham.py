"""Krop o'lchami jins javobiga qanchalik ta'sir qiladi?

Har bir yorliqlangan kropni turli o'lchamga kichraytirib, modeldan
qayta so'raymiz. Odam o'sha-o'sha — faqat piksel soni kamayadi.

    .venv/bin/python tools/jins-olcham.py
"""
import os, statistics as st, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from PIL import Image
from kamera.attr_classifier import AttrClassifier
from kamera.core.box import Box

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KROP = os.path.join(ROOT, 'tests', '.natija', 'jins-kroplar')
BALANDLIKLAR = [480, 320, 240, 180, 140, 110, 90, 70, 55, 40]


def yorliqlar():
    out = []
    for line in open(os.path.join(ROOT, 'tests', 'jins-yorliq.tsv'), encoding='utf-8'):
        line = line.strip()
        if line and not line.startswith('#') and not line.startswith('fayl'):
            fn, j = line.split('\t'); out.append((fn, j))
    return out


def main():
    att = AttrClassifier.create_or_none(os.path.join(ROOT, 'modellar', 'pa100k_attr.onnx'))
    rows = []
    for fn, jins in yorliqlar():
        img = Image.open(os.path.join(KROP, fn)).convert('RGB')
        seq = {}
        for h in BALANDLIKLAR:
            if h > img.height:
                continue
            w = max(4, round(img.width * h / img.height))
            sm = img.resize((w, h), Image.BILINEAR)
            a = att.classify(sm, Box(0, 0, float(w), float(h)))
            if a is not None:
                seq[h] = a.female
        rows.append((fn, jins, seq))

    print(f"{'balandlik':>10s} {'n':>4s} {'aniqlik':>8s} {'erkak o‘rt':>11s}"
          f" {'ayol o‘rt':>10s} {'0.5 ga yaqinlar':>16s}")
    print('-' * 64)
    for h in BALANDLIKLAR:
        sel = [(j, s[h]) for _, j, s in rows if h in s]
        if len(sel) < 5:
            continue
        t = sum(1 for j, f in sel if (f >= .5) == (j == 'ayol'))
        er = [f for j, f in sel if j == 'erkak']
        ay = [f for j, f in sel if j == 'ayol']
        chek = sum(1 for _, f in sel if 0.35 < f < 0.65)
        print(f"{h:10d} {len(sel):4d} {t/len(sel):8.0%} {st.mean(er):11.3f}"
              f" {st.mean(ay):10.3f} {chek/len(sel):16.0%}")

    print("\nBitta odamning javobi o'lcham bo'yicha qanchalik o'zgaradi:")
    sp = []
    for fn, jins, s in rows:
        v = [s[h] for h in BALANDLIKLAR if h in s]
        if len(v) > 2:
            sp.append((max(v) - min(v), fn, jins, v))
    sp.sort(reverse=True)
    print(f"  o'rtacha tarqoqlik {st.mean([x[0] for x in sp]):.3f}, "
          f"median {st.median([x[0] for x in sp]):.3f}")
    print("\n  eng beqaror 5 ta:")
    for s_, fn, jins, v in sp[:5]:
        print(f"   {fn:22s} [{jins:6s}] tarqoqlik={s_:.3f}  "
              + ' '.join(f'{x:.2f}' for x in v))

    print("\n  Faqat KATTA kroplar (>=140 px) bo'yicha:")
    sp2 = []
    for fn, jins, s in rows:
        v = [s[h] for h in BALANDLIKLAR if h in s and h >= 140]
        if len(v) > 2:
            sp2.append(max(v) - min(v))
    if sp2:
        print(f"   o'rtacha tarqoqlik {st.mean(sp2):.3f}, median {st.median(sp2):.3f}")


if __name__ == '__main__':
    main()
