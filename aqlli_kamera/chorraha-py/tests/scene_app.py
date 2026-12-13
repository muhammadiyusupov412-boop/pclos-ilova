"""Emulyatordagi haqiqiy ilova bilan solishtirish uchun ishlatilgan videoni tiklaydi.

Bu video Android emulyatorida «Chorraha Ko'zi» ilovasida tahlil qilingan va uning
natijasi `tests/ilova-natijasi.md` da saqlangan. Python oynasi shu videoni
tahlil qilganda o'sha raqamlarni berishi kerak.

    python3 tests/scene_app.py              # kadrlar + chorraha-test2.mp4
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from PIL import Image, ImageFilter

from kamera.detector import Detector

HERE = os.path.dirname(os.path.abspath(__file__))
ASSET = os.path.join(HERE, 'assets', 'bus.jpg')
MODELS = os.environ.get('KAMERA_MODELS',
                        '/home/xolid/chorraha-kuchaytirish/modellar')
OUT = os.path.join(HERE, 'sahna-ilova')

W, H, FPS, SECS = 1280, 960, 10, 9

# (sprite indeksi, masshtab, x-markaz, boshlang'ich y-markaz, tezlik px/kadr)
ACTORS = [
    (0, 1.00, 250, -140, 14),
    (1, 0.55, 520, -60, 11),
    (2, 0.32, 760, -20, 9),
    (3, 0.20, 980, 10, 7),
]


def main():
    img = Image.open(ASSET).convert('RGB')
    det = Detector(os.path.join(MODELS, 'yolo11n_416.onnx'))
    people = sorted([d for d in det.detect(img) if d.cls == 0], key=lambda d: -d.box.h)
    spr = []
    for d in people:
        b = d.box
        spr.append(img.crop((max(0, int(b.x1)), max(0, int(b.y1)),
                             min(img.width, int(b.x2)), min(img.height, int(b.y2)))))

    pav = img.crop((0, int(img.height * 0.80), img.width, img.height)) \
             .resize((W, H), Image.BILINEAR)
    bg = pav.filter(ImageFilter.GaussianBlur(1.0))

    frames = os.path.join(OUT, 'frames')
    os.makedirs(frames, exist_ok=True)
    for f in os.listdir(frames):
        os.remove(os.path.join(frames, f))

    n = FPS * SECS
    heights = []
    for i in range(n):
        fr = bg.copy()
        for idx, sc, cx, y0, spd in ACTORS:
            sp = spr[idx % len(spr)]
            sw, sh = max(4, int(sp.width * sc)), max(8, int(sp.height * sc))
            if i == 0:
                heights.append(sh)
            cy = int(y0 + spd * i)
            fr.paste(sp.resize((sw, sh), Image.BILINEAR), (cx - sw // 2, cy - sh // 2))
        fr.save(os.path.join(frames, f'{i:04d}.png'))

    mp4 = os.path.join(OUT, 'chorraha-test2.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-framerate', str(FPS),
                    '-i', os.path.join(frames, '%04d.png'),
                    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', mp4],
                   check=True)
    print(f"{n} kadr, {W}x{H}, {FPS} fps")
    print(f"piyoda balandliklari: {heights} px")
    print(f"video: {mp4}")


if __name__ == '__main__':
    main()
