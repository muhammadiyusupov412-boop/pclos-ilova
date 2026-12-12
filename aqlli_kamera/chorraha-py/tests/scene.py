"""Ground-truth li sinov sahnasini quradi.

Har bir piyodaning qachon sanash chizig'ini kesib o'tishi oldindan hisoblanadi,
shuning uchun quvurning xatosini aniq o'lchash mumkin.

Sahna ataylab qiyin:
  - turli masofa (511 px dan 60 px gacha)
  - bir-birini to'sib o'tuvchi juftlik
  - yonlama yuruvchi (chiziqni kesmaydi — soxta sanoqni tekshirish uchun)

    python3 tests/scene.py            # sahna + ground-truth.json
    python3 tests/scene.py --crowd    # olomon sahnasi (10 piyoda)
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from PIL import Image, ImageFilter

from kamera.detector import Detector

HERE = os.path.dirname(os.path.abspath(__file__))
ASSET = os.path.join(HERE, 'assets', 'bus.jpg')
MODELS = os.environ.get('KAMERA_MODELS',
                        '/home/xolid/chorraha-kuchaytirish/modellar')

W, H, FPS = 1280, 960, 10
LINE_Y = 0.60

# (nom, sprite, masshtab, x0, x1, y0, y1, kirish kadri, chiqish kadri)
NORMAL = [
    ('A_katta',       0, 1.00, 230, 250, -150, 1100,  0, 200),
    ('B_orta',        1, 0.55, 520, 505, -100, 1050, 10, 200),
    ('C_kichik',      2, 0.32, 735, 745,  -40, 1000, 20, 200),
    ('D_juda_kichik', 3, 0.20, 900, 905,  -20,  980, 30, 200),
    ('E_juft1',       0, 0.62, 380, 430, -120, 1050, 40, 200),
    ('F_juft2',       1, 0.60, 450, 400,  -80, 1020, 46, 200),
    ('G_yonlama',     2, 0.48,  60, 1240, 430,  430, 60, 200),
]


def _crowd():
    out = []
    for k in range(5):
        out.append((f'P{k}', k % 4, 0.52 + 0.06 * (k % 3),
                    300 + k * 150, 320 + k * 150, -120 - k * 30, 1080, 0, 200))
    for k in range(5):
        out.append((f'Q{k}', (k + 1) % 4, 0.50 + 0.05 * (k % 3),
                    360 + k * 150, 340 + k * 150, 1080 + k * 25, -120, 0, 200))
    return out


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


def build(actors, out_dir, secs):
    img, spr = sprites()
    pav = img.crop((0, int(img.height * 0.80), img.width, img.height)) \
             .resize((W, H), Image.BILINEAR)
    bg = pav.filter(ImageFilter.GaussianBlur(1.0))

    frames_dir = os.path.join(out_dir, 'frames')
    os.makedirs(frames_dir, exist_ok=True)
    for f in os.listdir(frames_dir):
        os.remove(os.path.join(frames_dir, f))

    n = FPS * secs
    line_px = LINE_Y * H
    gt = {'frame_count': n, 'fps': FPS, 'w': W, 'h': H,
          'line_y_norm': LINE_Y, 'actors': []}

    paths = {}
    for name, idx, sc, x0, x1, y0, y1, f0, f1 in actors:
        sp = spr[idx % len(spr)]
        sw, sh = max(4, int(sp.width * sc)), max(8, int(sp.height * sc))
        pts = {}
        for i in range(n):
            if i < f0 or i > f1:
                continue
            t = (i - f0) / max(1, (f1 - f0))
            pts[i] = (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
        paths[name] = (sp, sw, sh, pts)

        cross, prev = None, None
        for i in sorted(pts):
            foot = pts[i][1] + sh / 2
            if prev is not None and ((prev < line_px <= foot) or (foot < line_px <= prev)):
                cross = i
            prev = foot
        gt['actors'].append({'name': name, 'height_px': sh,
                             'cross_frame': cross, 'crosses': cross is not None})

    for i in range(n):
        fr = bg.copy()
        for name, idx, sc, *_ in sorted(actors, key=lambda a: a[2]):
            sp, sw, sh, pts = paths[name]
            if i not in pts:
                continue
            cx, cy = pts[i]
            fr.paste(sp.resize((sw, sh), Image.BILINEAR),
                     (int(cx - sw / 2), int(cy - sh / 2)))
        fr.save(os.path.join(frames_dir, f'{i:04d}.png'))

    with open(os.path.join(out_dir, 'ground-truth.json'), 'w', encoding='utf-8') as f:
        json.dump(gt, f, indent=2, ensure_ascii=False)

    crossers = [a for a in gt['actors'] if a['crosses']]
    print(f"{n} kadr, {W}x{H}, {FPS} fps -> {frames_dir}")
    print(f"chiziq: y = {line_px:.0f} px\n")
    print(f"{'aktyor':<16} {'balandlik':>10} {'kesadimi':>10} {'kadr':>6}")
    print('-' * 46)
    for a in gt['actors']:
        print(f"{a['name']:<16} {a['height_px']:>8}px "
              f"{('HA' if a['crosses'] else 'yo‘q'):>10} "
              f"{a['cross_frame'] if a['cross_frame'] is not None else '—':>6}")
    print(f"\nGROUND TRUTH: {len(crossers)} ta piyoda chiziqni kesadi")
    return gt


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--crowd', action='store_true', help='olomon sahnasi')
    ap.add_argument('--out', default=None)
    a = ap.parse_args()
    out = a.out or os.path.join(HERE, 'sahna-olomon' if a.crowd else 'sahna')
    build(_crowd() if a.crowd else NORMAL, out, 20 if a.crowd else 24)
