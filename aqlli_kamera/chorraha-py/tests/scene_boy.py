"""Perspektivasi TO'G'RI sahna — bo'y orqali yosh aniqlashni sinash uchun.

Boshqa sahnalarda har bir aktyor doimiy masshtabda yuradi. Haqiqiy kamerada
esa odam yaqinlashgani sari kadrdagi balandligi O'SADI. Shuning uchun
`StaturePrior` ni ular ustida sinab bo'lmaydi.

Bu yerda piksel balandlik teshikli kamera qonuniga bo'ysunadi:

    piksel_balandlik(y_oyoq) = (A·y_oyoq + B) · (haqiqiy_boy / 1.70)

Shuning uchun kattalar bitta chiziqda yotadi, bolalar esa undan pastda.

CHEKLOV: sprite'lar kattalar rasmidan olingan va kichraytirilgan — ya'ni bu
"kichik kattalar". Sinov GEOMETRIYA matematikasini tekshiradi, haqiqiy
bolaning tana nisbatlarini emas.

    python3 tests/scene_boy.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from PIL import Image, ImageFilter

from kamera.detector import Detector

HERE = os.path.dirname(os.path.abspath(__file__))
ASSET = os.path.join(HERE, 'assets', 'bus.jpg')
MODELS = os.environ.get('KAMERA_MODELS',
                        os.path.join(HERE, '..', 'modellar'))
OUT = os.path.join(HERE, 'sahna-boy')

W, H, FPS, FRAMES = 1280, 960, 12, 240
LINE_Y = 0.60

# Kamera geometriyasi (normallashgan birlikda): 1.70 m odamning balandligi
A, B = 0.42, 0.06
KATTA_M = 1.70

# (nom, sprite, haqiqiy_boy_m, x_boshi, x_oxiri, y_boshi, y_oxiri, kirish kadri)
AKTYORLAR = [
    ('K01', 0, 1.70, 180, 200, 0.10, 1.15,   0),
    ('K02', 1, 1.75, 330, 350, 0.05, 1.10,  14),
    ('K03', 2, 1.65, 470, 450, 0.12, 1.18,  28),
    ('B04', 3, 1.20, 600, 610, 0.08, 1.12,  42),   # bola ≈7 yosh
    ('K05', 0, 1.80, 740, 720, 0.06, 1.14,  56),
    ('K06', 1, 1.68, 880, 900, 0.10, 1.16,  70),
    ('B07', 2, 1.30, 1010, 1000, 0.07, 1.10,  84),  # bola ≈9 yosh
    ('K08', 3, 1.72, 1140, 1120, 0.09, 1.15,  98),
    ('K09', 0, 1.66, 250, 270, 0.08, 1.12, 112),
    ('K10', 1, 1.78, 410, 400, 0.11, 1.17, 126),
    ('B11', 2, 1.45, 560, 570, 0.06, 1.10, 140),   # bola ≈11 yosh — chegarada
    ('K12', 3, 1.70, 700, 690, 0.10, 1.14, 154),
    ('K13', 0, 1.73, 840, 860, 0.07, 1.13, 168),
    ('O14', 1, 1.60, 980, 970, 0.09, 1.15, 182),   # o'smir — topilmasligi kerak
    ('K15', 2, 1.69, 1120, 1100, 0.08, 1.12, 196),
    ('K16', 3, 1.76, 320, 340, 0.06, 1.10, 210),
]

DAVOM = 110          # har bir aktyor necha kadr yuradi


def sprites():
    img = Image.open(ASSET).convert('RGB')
    det = Detector(os.path.join(MODELS, 'yolo11n_416.onnx'))
    people = sorted([d for d in det.detect(img) if d.cls == 0],
                    key=lambda d: -d.box.h)
    out = []
    for d in people:
        b = d.box
        out.append(img.crop((max(0, int(b.x1)), max(0, int(b.y1)),
                             min(img.width, int(b.x2)), min(img.height, int(b.y2)))))
    return img, out


def kutilgan_px(y_norm, boy_m):
    """Teshikli kamera: oyoq nuqtasi y da boy_m bo'yli odamning piksel balandligi."""
    return (A * y_norm + B) * (boy_m / KATTA_M) * H


def main():
    img, spr = sprites()
    pav = img.crop((0, int(img.height * 0.80), img.width, img.height)) \
             .resize((W, H), Image.BILINEAR)
    bg = pav.filter(ImageFilter.GaussianBlur(1.0))

    frames_dir = os.path.join(OUT, 'frames')
    os.makedirs(frames_dir, exist_ok=True)
    for f in os.listdir(frames_dir):
        os.remove(os.path.join(frames_dir, f))

    line_px = LINE_Y * H
    gt = {'frame_count': FRAMES, 'fps': FPS, 'w': W, 'h': H,
          'line_y_norm': LINE_Y, 'A': A, 'B': B, 'katta_m': KATTA_M,
          'aktyorlar': []}

    yollar = {}
    for nom, idx, boy, x0, x1, y0, y1, f0 in AKTYORLAR:
        pts = {}
        for i in range(FRAMES):
            if i < f0 or i > f0 + DAVOM:
                continue
            t = (i - f0) / float(DAVOM)
            yf = y0 + (y1 - y0) * t                   # oyoq nuqtasi, normallashgan
            if yf > 1.25:
                continue
            h_px = kutilgan_px(yf, boy)
            pts[i] = (x0 + (x1 - x0) * t, yf * H, h_px)
        yollar[nom] = (spr[idx % len(spr)], pts)

        cross, prev = None, None
        for i in sorted(pts):
            foot = pts[i][1]
            if prev is not None and ((prev < line_px <= foot) or (foot < line_px <= prev)):
                cross = i
            prev = foot
        gt['aktyorlar'].append({
            'nom': nom, 'boy_m': boy,
            'yosh': 'bola' if boy <= 1.45 else 'kattalar',
            'kutilgan_nisbat': round(boy / KATTA_M, 3),
            'kesish_kadri': cross, 'kesadi': cross is not None,
            'balandlik_chiziqda_px': round(kutilgan_px(LINE_Y, boy))})

    for i in range(FRAMES):
        fr = bg.copy()
        korinadigan = [(nom, yollar[nom][1][i][2]) for nom in yollar if i in yollar[nom][1]]
        for nom, _ in sorted(korinadigan, key=lambda t: t[1]):   # kichikdan kattaga
            sp, pts = yollar[nom]
            cx, cy, h_px = pts[i]
            sh = max(8, int(round(h_px)))
            sw = max(4, int(round(sp.width * sh / sp.height)))
            fr.paste(sp.resize((sw, sh), Image.BILINEAR),
                     (int(cx - sw / 2), int(cy - sh)))        # cy = OYOQ nuqtasi
        fr.save(os.path.join(frames_dir, f'{i:04d}.png'))

    with open(os.path.join(OUT, 'ground-truth.json'), 'w', encoding='utf-8') as f:
        json.dump(gt, f, indent=2, ensure_ascii=False)

    print(f"{FRAMES} kadr, {W}x{H}, {FPS} fps -> {frames_dir}")
    print(f"geometriya: h_px(y) = ({A}·y + {B})·(boy/1.70)·{H}")
    print(f"chiziq: y = {line_px:.0f} px\n")
    print(f"{'aktyor':<8} {'bo‘y m':>7} {'yosh':>9} {'nisbat':>7} "
          f"{'chiziqda px':>12} {'kesadi':>7}")
    print('-' * 56)
    for a in gt['aktyorlar']:
        print(f"{a['nom']:<8} {a['boy_m']:>7.2f} {a['yosh']:>9} "
              f"{a['kutilgan_nisbat']:>7.2f} {a['balandlik_chiziqda_px']:>12} "
              f"{('HA' if a['kesadi'] else 'yo‘q'):>7}")
    bolalar = [a['nom'] for a in gt['aktyorlar'] if a['yosh'] == 'bola' and a['kesadi']]
    print(f"\nGROUND TRUTH: {len(bolalar)} ta bola kesib o'tadi: {', '.join(bolalar)}")


if __name__ == '__main__':
    main()
