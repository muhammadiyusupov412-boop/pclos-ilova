"""Yosh boshida UMUMAN signal bormi? AUC bilan o'lchaydi.

AUC 0.5 = tanga tashlash (signal yo'q). 1.0 = mukammal ajratish.
Agar signal bor-u, faqat miqyosi noto'g'ri bo'lsa — kalibrlash yordam beradi.
Agar AUC ~0.5 bo'lsa — hech qanday chegara yoki kalibrlash qutqarmaydi.

    .venv/bin/python tools/yosh-ajratish.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from PIL import Image

from kamera.attr_classifier import AttrClassifier
from kamera.detector import Detector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMGS = os.path.join(ROOT, 'tests', 'yosh-rasmlar')
MODELS = os.path.join(ROOT, 'modellar')
KROP = os.path.join(ROOT, 'tests', '.natija', 'yosh-kroplar')


def auc(pos, neg):
    """Mann-Whitney U orqali ROC-AUC."""
    if not pos or not neg:
        return float('nan')
    yut = 0.0
    for p in pos:
        for n in neg:
            yut += 1.0 if p > n else 0.5 if p == n else 0.0
    return yut / (len(pos) * len(neg))


def main():
    det = Detector(os.path.join(MODELS, 'yolo11n_416.onnx'))
    att = AttrClassifier.create_or_none(os.path.join(MODELS, 'pa100k_attr.onnx'))
    os.makedirs(KROP, exist_ok=True)

    data = {}
    for guruh in ('bola', 'keksa'):
        d = os.path.join(IMGS, guruh)
        rows = []
        for fn in sorted(os.listdir(d)):
            img = Image.open(os.path.join(d, fn)).convert('RGB')
            for k, de in enumerate(det.detect(img)):
                if de.cls != 0 or de.box.h < 60:
                    continue
                a = att.classify(img, de.box)
                if a is None:
                    continue
                b = de.box
                img.crop((max(0, int(b.x1)), max(0, int(b.y1)),
                          min(img.width, int(b.x2)), min(img.height, int(b.y2)))) \
                   .save(os.path.join(KROP, f'{guruh}-{fn[:-4]}-{k}.png'))
                rows.append(a)
        data[guruh] = rows

    b, k = data['bola'], data['keksa']
    print(f"bola guruhi: {len(b)} krop, keksa guruhi: {len(k)} krop\n")
    print("Qaysi chiqish bola va keksani ajratadi?")
    print(f"{'chiqish':14s} {'AUC':>6s}   izoh")
    print('-' * 46)
    for nom, get in (('child', lambda a: a.child),
                     ('elderly', lambda a: a.elderly),
                     ('adult', lambda a: a.adult),
                     ('child-elderly', lambda a: a.child - a.elderly),
                     ('child/(c+e)', lambda a: a.child / max(1e-9, a.child + a.elderly))):
        v = auc([get(x) for x in b], [get(x) for x in k])
        izoh = ('signal yo‘q' if abs(v - 0.5) < 0.12 else
                'zaif signal' if abs(v - 0.5) < 0.22 else 'signal bor')
        print(f"{nom:14s} {v:6.3f}   {izoh}")

    print("\nKalibrlash yordam beradimi? (PA-100K prior: bola ~3%, keksa ~5%)")
    print("Prior bo'linishi monoton — AUC o'zgarmaydi, faqat chegara siljiydi.")
    print(f"  bola:  max={max(x.child for x in b+k):.3f} — hech qachon 0.5 dan oshmaydi")
    print(f"  keksa: max={max(x.elderly for x in b+k):.3f}")
    print(f"\nkroplar: {KROP}")


if __name__ == '__main__':
    main()
