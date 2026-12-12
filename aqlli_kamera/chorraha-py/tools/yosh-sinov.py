"""Yuklangan rasmlarda yosh boshini sinaydi: bola/keksani ajrata oladimi?

    .venv/bin/python tools/yosh-sinov.py
"""
import os
import sys
import statistics as st

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from PIL import Image

from kamera.attr_classifier import AttrClassifier
from kamera.detector import Detector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMGS = os.path.join(ROOT, 'tests', 'yosh-rasmlar')
MODELS = os.path.join(ROOT, 'modellar')


def main():
    det = Detector(os.path.join(MODELS, 'yolo11n_416.onnx'))
    att = AttrClassifier.create_or_none(os.path.join(MODELS, 'pa100k_attr.onnx'))
    assert att is not None, AttrClassifier.last_error

    natija = {}
    for guruh in ('bola', 'kattalar', 'keksa'):
        d = os.path.join(IMGS, guruh)
        if not os.path.isdir(d):
            continue
        rows = []
        for fn in sorted(os.listdir(d)):
            img = Image.open(os.path.join(d, fn)).convert('RGB')
            for de in det.detect(img):
                if de.cls != 0 or de.box.h < 60:
                    continue
                a = att.classify(img, de.box)
                if a is not None:
                    rows.append((fn, de.box.h, a))
        natija[guruh] = rows
        print(f'{guruh:9s} {len(rows):3d} ta odam kropi')

    print()
    hdr = (f"{'rasm guruhi':12s} {'n':>4s} {'bola':>8s} {'kattalar':>9s}"
           f" {'keksa':>8s}   g'olib taqsimoti")
    print(hdr); print('-' * (len(hdr) + 8))
    for guruh, rows in natija.items():
        if not rows:
            continue
        gal = {'bola': 0, 'kattalar': 0, 'keksa': 0}
        for _, _, a in rows:
            b = max(a.child, a.adult, a.elderly)
            gal['bola' if b == a.child else 'keksa' if b == a.elderly else 'kattalar'] += 1
        print(f"{guruh:12s} {len(rows):4d} "
              f"{st.mean([a.child for _, _, a in rows]):8.3f} "
              f"{st.mean([a.adult for _, _, a in rows]):9.3f} "
              f"{st.mean([a.elderly for _, _, a in rows]):8.3f}   "
              f"bola {gal['bola']}, kattalar {gal['kattalar']}, keksa {gal['keksa']}")

    print("\neng yuqori 'bola' ehtimollari:")
    hamma = [(a.child, g, fn, h, a) for g, rs in natija.items() for fn, h, a in rs]
    for v, g, fn, h, a in sorted(hamma, reverse=True)[:8]:
        print(f"  {v:.3f}  [{g}] {fn} h={h:.0f}px  (kattalar={a.adult:.3f})")
    print("\neng yuqori 'keksa' ehtimollari:")
    hamma = [(a.elderly, g, fn, h, a) for g, rs in natija.items() for fn, h, a in rs]
    for v, g, fn, h, a in sorted(hamma, reverse=True)[:8]:
        print(f"  {v:.3f}  [{g}] {fn} h={h:.0f}px  (kattalar={a.adult:.3f})")


if __name__ == '__main__':
    main()
