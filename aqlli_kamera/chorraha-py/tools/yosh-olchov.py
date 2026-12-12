"""Yosh boshining (PA-100K 19/20/21) haqiqiy chiqishini o'lchaydi.

    .venv/bin/python tools/yosh-olchov.py
"""
import os
import sys
import statistics as st

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from PIL import Image

from kamera.attr_classifier import AttrClassifier
from kamera.detector import Detector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, 'modellar')
SCENES = [('sahna', 'tests/sahna/frames'),
          ('olomon', 'tests/sahna-olomon/frames'),
          ('ilova', 'tests/sahna-ilova/frames')]


def main():
    det = Detector(os.path.join(MODELS, 'yolo11n_416.onnx'))
    att = AttrClassifier.create_or_none(os.path.join(MODELS, 'pa100k_attr.onnx'))
    assert att is not None, AttrClassifier.last_error

    rows = []
    for nom, rel in SCENES:
        d = os.path.join(ROOT, rel)
        files = sorted(os.listdir(d))[::10]        # har 10-kadr
        for fn in files:
            img = Image.open(os.path.join(d, fn)).convert('RGB')
            for det_ in det.detect(img):
                if det_.cls != 0 or det_.box.h < 60:
                    continue
                a = att.classify(img, det_.box)
                if a is not None:
                    rows.append((nom, det_.box.h, a))

    print(f"{len(rows)} ta krop\n")
    hdr = f"{'':8s} {'min':>7s} {'o‘rta':>7s} {'maks':>7s} {'eng kop':>9s}"
    print(hdr); print('-' * len(hdr))
    for nom, get in (('bola', lambda a: a.child),
                     ('kattalar', lambda a: a.adult),
                     ('keksa', lambda a: a.elderly),
                     ('ayol', lambda a: a.female)):
        v = [get(a) for _, _, a in rows]
        print(f"{nom:8s} {min(v):7.3f} {st.mean(v):7.3f} {max(v):7.3f}"
              f" {sum(1 for x in v if x > 0.5):6d} ta >0.5")

    gal = {'bola': 0, 'kattalar': 0, 'keksa': 0}
    for _, _, a in rows:
        b = max(a.child, a.adult, a.elderly)
        gal['bola' if b == a.child else 'keksa' if b == a.elderly else 'kattalar'] += 1
    print(f"\ng'olib (argmax): {gal}")

    # Kattalardan boshqasi yutgan holatlar
    print("\nkattalardan boshqasi yutgan kroplar:")
    n = 0
    for nom, h, a in rows:
        b = max(a.child, a.adult, a.elderly)
        if b != a.adult:
            n += 1
            if n <= 10:
                print(f"  {nom:7s} h={h:4.0f}px  bola={a.child:.3f} "
                      f"kattalar={a.adult:.3f} keksa={a.elderly:.3f}")
    print(f"  jami {n} ta")

    # Balandlikka bog'liqlik
    print("\nkrop balandligi bo'yicha (o'rtacha):")
    print(f"{'balandlik':>12s} {'n':>5s} {'bola':>7s} {'kattalar':>9s} {'keksa':>7s}")
    bins = [(60, 120), (120, 200), (200, 300), (300, 450), (450, 9999)]
    for lo, hi in bins:
        sel = [a for _, h, a in rows if lo <= h < hi]
        if not sel:
            continue
        print(f"{lo:5d}-{hi if hi < 9999 else 0:<6d} {len(sel):5d} "
              f"{st.mean([a.child for a in sel]):7.3f} "
              f"{st.mean([a.adult for a in sel]):9.3f} "
              f"{st.mean([a.elderly for a in sel]):7.3f}")


if __name__ == '__main__':
    main()
