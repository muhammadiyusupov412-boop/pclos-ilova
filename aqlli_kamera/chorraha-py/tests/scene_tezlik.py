"""HAQIQIY teshikli kamera sahnasi — tezlik va bo'y metrda tekshirish uchun.

`scene_boy.py` faqat piksel balandlikni to'g'ri chiqaradi; aktyorlar x bo'ylab
PIKSELDA chiziqli yuradi, ya'ni ularning metrdagi tezligi aniqlanmagan. Shuning
uchun u bilan `ground.py` ni sinab bo'lmaydi.

Bu yerda aktyorlar YER TEKISLIGIDA metrda yuradi va to'liq kamera modeli bilan
proyeksiya qilinadi:

    R  = chuqurlik (m),  X = yon siljish (m)
    v_oyoq = v0 + f·h_kam / R
    u_oyoq = W/2 + X·f / R
    piksel_balandlik = f·boy_m / R

Shuning uchun har bir aktyorning HAQIQIY tezligi (m/s) va HAQIQIY bo'yi (m)
ma'lum — o'lchov natijasini ular bilan solishtirish mumkin.

    python3 tests/scene_tezlik.py
"""
import json
import math
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from PIL import Image, ImageFilter

from kamera.detector import Detector

HERE = os.path.dirname(os.path.abspath(__file__))
ASSET = os.path.join(HERE, 'assets', 'bus.jpg')
MODELS = os.environ.get('KAMERA_MODELS', os.path.join(HERE, '..', 'modellar'))
OUT = os.path.join(HERE, 'sahna-tezlik')

W, H, FPS, FRAMES = 1280, 960, 12, 500
LINE_Y = 0.60

# ─── kamera (HAQIQIY qiymatlar — tekshirish uchun) ───
# Haqiqiy chorraha kamerasi: baland o'rnatilgan, zoom linza bilan ko'chaga
# qaraydi. Shunda 10–30 m masofadagi odam 100–300 px chiqadi — aniqlanadigan
# o'lcham. (Keng burchakli linzada 20 m dagi odam 40 px bo'ladi va YOLO uni
# umuman ko'rmaydi — birinchi urinishda shunday bo'ldi.)
H_KAM = 7.0          # kamera balandligi, m
F_PX = 1800.0        # fokus, piksel  -> gorizontal ko'rish burchagi ≈ 39.0°
V0 = -420.0          # ufq qatori, piksel (kadr tepasidan yuqorida)
KATTA_M = 1.70

# Chiziq qaysi chuqurlikda:  R = f·h / (v − v0)
LINE_R = F_PX * H_KAM / (LINE_Y * H - V0)

# (nom, sprite, boy_m, X0, R0, X1, R1, tezlik m/s, kirish kadri)
# R 24 -> 10 oralig'ida qoling: kadrdan chiqmasin, 100 px dan kichik bo'lmasin.
AKTYORLAR = [
    # chuqurlikda yuradi (f taxminiga eng sezgir)
    ('C1', 0, 1.72,  0.0, 24.0,  0.0, 10.0, 1.40,   0),
    ('C2', 1, 1.68,  3.0, 24.0,  3.0, 11.0, 1.20,  26),
    ('C3', 2, 1.75, -3.0, 24.0, -3.0, 11.0, 1.55,  52),
    # ko'proq yon tomonga (kalibrlashsiz ham aniq bo'lishi kerak)
    ('Y4', 3, 1.70, -3.5, 14.0,  3.5, 11.8, 1.35,  78),
    ('Y5', 0, 1.66,  3.5, 14.5, -3.5, 11.8, 1.45, 104),
    # diagonal
    ('D6', 1, 1.74, -5.0, 22.0,  3.0, 11.0, 1.30, 130),
    ('D7', 2, 1.71,  5.0, 22.0, -3.0, 12.0, 1.25, 156),
    # SEKIN yuruvchilar (keksa / harakati cheklangan) — ground truth
    ('S8', 3, 1.64,  0.0, 22.0,  0.0, 11.0, 0.80, 182),
    ('S9', 0, 1.67, -3.5, 21.0,  3.5, 12.0, 0.85, 208),
    # bola — bo'y ham, tezlik ham tekshiriladi
    ('B10', 1, 1.20, 3.5, 21.0, -3.5, 12.0, 1.15, 234),
    # tez yuruvchi
    ('T11', 2, 1.78, 0.0, 23.0, 0.0,  10.0, 1.90, 258),
    # Qo'shimcha kattalar: bo'y chizig'i moslanishi uchun kamida 12 trek
    # kerak (stature.MIN_TRACKS). Chorrahada kattalar ko'pchilik bo'ladi —
    # sahna ham shunday bo'lishi kerak.
    ('K12', 3, 1.69, -2.0, 23.0,  2.0, 10.5, 1.32, 284),
    ('K13', 0, 1.73,  2.0, 22.0, -2.0, 11.0, 1.41, 310),
    ('K14', 1, 1.66, -3.0, 20.0,  3.0, 12.0, 1.28, 336),
    ('K15', 2, 1.76,  0.0, 24.0,  0.0, 10.0, 1.48, 362),
    ('K16', 3, 1.71,  3.0, 21.0, -3.0, 11.5, 1.37, 388),
]



def proj(X, R, boy_m):
    """Yer nuqtasi -> (u_oyoq px, v_oyoq px, piksel balandlik)."""
    v = V0 + F_PX * H_KAM / R
    u = W / 2.0 + X * F_PX / R
    h = F_PX * boy_m / R
    return u, v, h


def sprites():
    img = Image.open(ASSET).convert('RGB')
    det = Detector(os.path.join(MODELS, 'yolo11n_416.onnx'))
    people = sorted([d for d in det.detect(img) if d.cls == 0], key=lambda d: -d.box.h)
    out = []
    for d in people:
        b = d.box
        out.append(img.crop((max(0, int(b.x1)), max(0, int(b.y1)),
                             min(img.width, int(b.x2)), min(img.height, int(b.y2)))))
    return img, out


def main():
    img, spr = sprites()
    pav = img.crop((0, int(img.height * 0.80), img.width, img.height)) \
             .resize((W, H), Image.BILINEAR)
    bg = pav.filter(ImageFilter.GaussianBlur(1.0))

    frames_dir = os.path.join(OUT, 'frames')
    os.makedirs(frames_dir, exist_ok=True)
    for f in os.listdir(frames_dir):
        os.remove(os.path.join(frames_dir, f))

    # Bo'y chizig'ining HAQIQIY koeffitsiyentlari (stature.py formatida):
    #   piksel_balandlik = (1.70/h_kam)·(v − v0)  ->  normallangan y uchun
    a_true = KATTA_M / H_KAM
    b_true = -KATTA_M * V0 / (H_KAM * H)

    gt = {'frame_count': FRAMES, 'fps': FPS, 'w': W, 'h': H, 'line_y_norm': LINE_Y,
          'kamera': {'h_kam_m': H_KAM, 'f_px': F_PX, 'v0_px': V0,
                     'fov_h_deg': round(math.degrees(2 * math.atan((W / 2) / F_PX)), 2),
                     'a': round(a_true, 5), 'b': round(b_true, 5),
                     'chiziq_R_m': round(LINE_R, 2)},
          'katta_m': KATTA_M, 'aktyorlar': []}

    yollar = {}
    line_px = LINE_Y * H
    for nom, idx, boy, X0, R0, X1, R1, tez, f0 in AKTYORLAR:
        yol_m = math.hypot(X1 - X0, R1 - R0)
        davom_s = yol_m / tez
        n_kadr = int(round(davom_s * FPS))
        pts = {}
        for k in range(n_kadr + 1):
            i = f0 + k
            if i >= FRAMES:
                break
            s = k / float(n_kadr)
            X, R = X0 + (X1 - X0) * s, R0 + (R1 - R0) * s
            u, v, h = proj(X, R, boy)
            if h < 8 or v < 0 or v > H * 1.3:
                continue
            pts[i] = (u, v, h, X, R)
        yollar[nom] = (spr[idx % len(spr)], pts)
        if pts:
            us = [p[0] for p in pts.values()]
            vs = [p[1] for p in pts.values()]
            if min(us) < 40 or max(us) > W - 40 or max(vs) > H - 10:
                print(f"  OGOHLANTIRISH {nom}: kadr chetiga chiqadi "
                      f"u=[{min(us):.0f},{max(us):.0f}] v_maks={max(vs):.0f}")

        cross, prev = None, None
        for i in sorted(pts):
            foot = pts[i][1]
            if prev is not None and ((prev < line_px <= foot) or (foot < line_px <= prev)):
                cross = i
            prev = foot
        gt['aktyorlar'].append({
            'nom': nom, 'boy_m': boy, 'tezlik_m_s': tez,
            'yosh': 'bola' if boy <= 1.45 else 'kattalar',
            'sekin': tez < 1.0,
            'yol_m': round(yol_m, 2), 'davom_s': round(davom_s, 2),
            'chuqurlik_ulushi': round(abs(R1 - R0) / (abs(X1 - X0) + abs(R1 - R0)), 2),
            'kesish_kadri': cross, 'kesadi': cross is not None,
            'balandlik_chiziqda_px': round(F_PX * boy / LINE_R),
            # Kadr-kadr piksel yo'li — o'lchov asboblari trekni aktyorga
            # ANIQ moslashi uchun (oldin kesish kadri bo'yicha taxmin
            # qilingan va yarmi xato moslangan edi).
            'yol': [[i, round(pts[i][0], 1), round(pts[i][1], 1),
                     round(pts[i][2], 1), round(pts[i][3], 2),
                     round(pts[i][4], 2)] for i in sorted(pts)]})

    for i in range(FRAMES):
        fr = bg.copy()
        bor = [(nom, yollar[nom][1][i][2]) for nom in yollar if i in yollar[nom][1]]
        for nom, _ in sorted(bor, key=lambda t: t[1]):      # kichikdan kattaga
            sp, pts = yollar[nom]
            u, v, h_px = pts[i][:3]
            sh = max(8, int(round(h_px)))
            sw = max(4, int(round(sp.width * sh / sp.height)))
            fr.paste(sp.resize((sw, sh), Image.BILINEAR), (int(u - sw / 2), int(v - sh)))
        fr.save(os.path.join(frames_dir, f'{i:04d}.png'))

    with open(os.path.join(OUT, 'ground-truth.json'), 'w', encoding='utf-8') as f:
        json.dump(gt, f, indent=2, ensure_ascii=False)

    mp4 = os.path.join(OUT, 'tezlik.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-framerate', str(FPS),
                    '-i', os.path.join(frames_dir, '%04d.png'),
                    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', mp4],
                   check=True)

    print(f"{FRAMES} kadr, {W}x{H}, {FPS} fps -> {frames_dir}")
    print(f"kamera: h={H_KAM} m  f={F_PX} px  (fov {gt['kamera']['fov_h_deg']}°)  "
          f"ufq v0={V0} px")
    print(f"bo'y chizig'i: a={a_true:.4f}  b={b_true:.4f}   "
          f"chiziq chuqurligi {LINE_R:.1f} m\n")
    print(f"{'aktyor':<7} {'bo‘y m':>7} {'tezlik':>7} {'yo‘l m':>7} {'chuq.ul':>8} "
          f"{'px':>5} {'kesadi':>7}")
    print('-' * 54)
    for a in gt['aktyorlar']:
        print(f"{a['nom']:<7} {a['boy_m']:>7.2f} {a['tezlik_m_s']:>7.2f} "
              f"{a['yol_m']:>7.1f} {a['chuqurlik_ulushi']:>8.2f} "
              f"{a['balandlik_chiziqda_px']:>5} "
              f"{('HA' if a['kesadi'] else 'yo‘q'):>7}")
    k = [a for a in gt['aktyorlar'] if a['kesadi']]
    print(f"\nGROUND TRUTH: {len(k)}/{len(AKTYORLAR)} kesib o'tadi; "
          f"sekin (<1.0 m/s): {[a['nom'] for a in k if a['sekin']]}; "
          f"bola: {[a['nom'] for a in k if a['yosh']=='bola']}")
    print(f"video: {mp4}")


if __name__ == '__main__':
    main()
