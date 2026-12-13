"""Namunani QACHON olish kerak? Trek boshidami yoki eng katta krop paytida?

Hozirgi kod: har 3 kadrda, 5 ta namuna olinadi va TO'XTAYDI. Odam
yaqinlashib kelayotgan bo'lsa — hammasi eng kichik kroplardan olinadi.

    .venv/bin/python tools/jins-namuna.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from PIL import Image
from kamera.attr_classifier import AttrClassifier
from kamera.core.box import Box

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KROP = os.path.join(ROOT, 'tests', '.natija', 'jins-kroplar')
KADR, HAR, N = 90, 3, 5          # 90 kadrlik trek, har 3-kadr, 5 namuna


def yorliqlar():
    out = []
    for line in open(os.path.join(ROOT, 'tests', 'jins-yorliq.tsv'), encoding='utf-8'):
        line = line.strip()
        if line and not line.startswith('#') and not line.startswith('fayl'):
            fn, j = line.split('\t'); out.append((fn, j))
    return out


def olcham(i, h0, h1):
    return h0 + (h1 - h0) * i / (KADR - 1)


YOLLAR = {                       # (boshlang'ich px, oxirgi px)
    'yaqinlashadi 60->240': (60, 240),
    'uzoqlashadi 240->60': (240, 60),
    'yaqinlashadi 90->300': (90, 300),
    'deyarli o‘zgarmas 120->140': (120, 140),
}


def main():
    att = AttrClassifier.create_or_none(os.path.join(ROOT, 'modellar', 'pa100k_attr.onnx'))
    odamlar = []
    for fn, jins in yorliqlar():
        odamlar.append((fn, jins, Image.open(os.path.join(KROP, fn)).convert('RGB')))

    kesh = {}
    def soz(img, fn, h):
        h = max(16, int(round(h)))
        k = (fn, h)
        if k not in kesh:
            w = max(4, round(img.width * h / img.height))
            a = att.classify(img.resize((w, h), Image.BILINEAR), Box(0, 0, float(w), float(h)))
            kesh[k] = a.female if a else None
        return kesh[k]

    print(f"Trek {KADR} kadr, har {HAR}-kadrda namuna, jami {N} ta saqlanadi.")
    print("Qaror: eng katta 2 krop o'rtachasi, chegara 0.5\n")
    hdr = (f"{'yo‘l':28s} {'namuna usuli':22s} {'olingan px':>22s} {'aniqlik':>8s}")
    print(hdr); print('-' * len(hdr))

    for nom, (h0, h1) in YOLLAR.items():
        kadrlar = list(range(0, KADR, HAR))
        birinchi = [olcham(i, h0, h1) for i in kadrlar[:N]]
        eng_katta = sorted((olcham(i, h0, h1) for i in kadrlar), reverse=True)[:N]
        for usul, hs in (('birinchi 5 (hozirgi)', birinchi),
                         ('eng katta 5 (yangi)', eng_katta)):
            togri = 0
            for fn, jins, img in odamlar:
                vals = [(soz(img, fn, h), h) for h in hs]
                vals = [v for v in vals if v[0] is not None]
                top = sorted(vals, key=lambda t: -t[1])[:2]
                m = sum(f for f, _ in top) / len(top)
                togri += (('ayol' if m >= 0.5 else 'erkak') == jins)
            rng = f"{min(hs):.0f}–{max(hs):.0f}"
            print(f"{nom:28s} {usul:22s} {rng:>22s} "
                  f"{togri/len(odamlar):8.0%}")
        print()


if __name__ == '__main__':
    main()
