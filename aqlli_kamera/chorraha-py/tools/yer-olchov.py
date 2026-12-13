"""Yer tekisligi kalibrlashini O'LCHAYDI: bo'y metrda, tezlik m/s da.

`tests/sahna-tezlik` — haqiqiy teshikli kamera bilan render qilingan sahna:
har bir aktyorning bo'yi (m), tezligi (m/s) va kadr-kadr piksel yo'li ANIQ
ma'lum. Trek aktyorga YO'L bo'yicha moslanadi (kesish kadri bo'yicha emas —
u yarmini xato moslagan edi).

Tekshiriladi:
  1. bo'y chizig'i (a, b) -> kamera balandligi
  2. fokus masofasi: 65° taxmini vs treklardan algebraik yechim
  3. bo'y metrda qanchalik aniq (f ga bog'liq emas)
  4. tezlik m/s da qanchalik aniq
  5. sekin yuruvchilar ajratiladimi

    .venv/bin/python tools/yer-olchov.py
"""
import json
import math
import os
import sys
from statistics import median

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from PIL import Image

from kamera.core.ground import GroundPlane, focal_from_tracks
from kamera.core.stature import StaturePrior
from kamera.core.tracker import Tracker
from kamera.detector import Detector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAHNA = os.path.join(ROOT, 'tests', 'sahna-tezlik')
MODELS = os.environ.get('KAMERA_MODELS', os.path.join(ROOT, 'modellar'))
KESH = os.path.join(ROOT, 'tests', '.natija', 'tezlik-treklar.json')


def kuzat(gt):
    """Har trek uchun [(kadr, ts, u_oyoq, v_oyoq, piksel_balandlik), ...]."""
    if os.path.exists(KESH):
        d = json.load(open(KESH, encoding='utf-8'))
        return {int(k): [tuple(x) for x in v] for k, v in d['yollar'].items()}, \
               d['a'], d['b'], d['sifat'], d['n']
    det = Detector(os.path.join(MODELS, 'yolo11n_416.onnx'))
    tr = Tracker(max_age_frames=30)
    W, H, fps = gt['w'], gt['h'], gt['fps']
    yollar, sp = {}, StaturePrior()
    for i in range(gt['frame_count']):
        img = Image.open(os.path.join(SAHNA, 'frames', f'{i:04d}.png')).convert('RGB')
        tr.update([d for d in det.detect(img) if d.cls == 0], i, img)
        for t in tr.tracks:
            if t.last_frame != i or not tr.confirmed(t) or not t.is_person:
                continue
            b = t.box
            yollar.setdefault(t.id, []).append((i, i / float(fps), t.foot.x, b.y2, b.h))
            clipped = (b.x1 <= 1 or b.y1 <= 1 or b.x2 >= W - 1 or b.y2 >= H - 1)
            sp.observe(t.id, b.y2 / H, b.h / H, clipped)
    sp.fit()
    os.makedirs(os.path.dirname(KESH), exist_ok=True)
    json.dump({'yollar': {str(k): v for k, v in yollar.items()},
               'a': sp.a, 'b': sp.b, 'sifat': sp.fit_quality, 'n': sp.n_tracks},
              open(KESH, 'w', encoding='utf-8'))
    return yollar, sp.a, sp.b, sp.fit_quality, sp.n_tracks


def mosla(gt, yollar):
    """Trekni aktyorga piksel yo'li bo'yicha moslaydi (eng yaqin o'rtacha masofa)."""
    akt = {a['nom']: {i: (u, v) for i, u, v, _, _, _ in a['yol']} for a in gt['aktyorlar']}
    juft = []
    for tid, p in yollar.items():
        if len(p) < 8:
            continue
        for nom, yol in akt.items():
            umum = [(u, v, yol[i]) for i, _, u, v, _ in p if i in yol]
            if len(umum) < max(8, len(p) * 0.5):
                continue
            d = median([math.hypot(u - gu, v - gv) for u, v, (gu, gv) in umum])
            juft.append((d, tid, nom, len(umum)))
    juft.sort()
    mos, band_t, band_a = {}, set(), set()
    for d, tid, nom, n in juft:
        if tid in band_t or nom in band_a or d > 60:
            continue
        mos[nom] = (tid, yollar[tid], d, n)
        band_t.add(tid); band_a.add(nom)
    return mos


def tezlik(gp, p):
    r = gp.path_m([(u, v) for _, _, u, v, _ in p])
    dt = p[-1][1] - p[0][1]
    if r is None or dt <= 0:
        return None, None
    return r[0] / dt, r[1]


def main():
    gt = json.load(open(os.path.join(SAHNA, 'ground-truth.json'), encoding='utf-8'))
    W, H, kam = gt['w'], gt['h'], gt['kamera']
    yollar, a, b, sifat, n_tr = kuzat(gt)
    akt = [x for x in gt['aktyorlar'] if x['kesadi']]
    mos = mosla(gt, yollar)
    print(f"{len(yollar)} trek -> {len(mos)}/{len(akt)} aktyorga moslandi "
          f"(median piksel xatosi "
          f"{median([v[2] for v in mos.values()]):.1f} px)\n")

    # ───── 1. bo'y chizig'i ─────
    print("1. BO'Y CHIZIG'I")
    print(f"{'':14s} {'a':>9s} {'b':>9s} {'h_kamera m':>11s} {'ufq y':>8s}")
    print('-' * 54)
    gp_true = GroundPlane.from_line(kam['a'], kam['b'], W, H, f_px=kam['f_px'])
    print(f"{'haqiqiy':14s} {kam['a']:9.4f} {kam['b']:9.4f} "
          f"{gp_true.cam_height_m:11.2f} {gp_true.horizon_y:8.3f}")
    if a is None:
        print("  moslanmadi!"); return 1
    gp65 = GroundPlane.from_line(a, b, W, H)
    print(f"{'o‘lchangan':14s} {a:9.4f} {b:9.4f} "
          f"{gp65.cam_height_m:11.2f} {gp65.horizon_y:8.3f}")
    print(f"{'xato':14s} {abs(a-kam['a'])/kam['a']:8.1%} {'':9s} "
          f"{abs(gp65.cam_height_m-kam['h_kam_m'])/kam['h_kam_m']:10.1%}")
    print(f"  moslik sifati {sifat:.3f}, {n_tr} trek\n")

    # ───── 2. fokus ─────
    print("2. FOKUS MASOFASI")
    treklar = [[(t, u, v) for _, t, u, v, _ in p] for p in yollar.values() if len(p) > 20]
    fk = focal_from_tracks(a, b, W, H, treklar)
    print(f"{'manba':22s} {'f px':>8s} {'fov°':>7s} {'xato':>8s}")
    print('-' * 48)
    print(f"{'haqiqiy':22s} {kam['f_px']:8.0f} {kam['fov_h_deg']:7.1f} {'—':>8s}")
    print(f"{'taxmin (fov 65°)':22s} {gp65.f_px:8.0f} {gp65.fov_h_deg:7.1f} "
          f"{(gp65.f_px-kam['f_px'])/kam['f_px']:+8.1%}")
    variantlar = [('taxmin 65°', gp65)]
    if fk:
        print(f"{'treklardan (algebra)':22s} {fk[0]:8.0f} {fk[1]:7.1f} "
              f"{(fk[0]-kam['f_px'])/kam['f_px']:+8.1%}   ({fk[2]} trek)")
        variantlar.append(('treklardan', GroundPlane.from_line(
            a, b, W, H, f_px=fk[0], f_source='treklar')))
    else:
        print(f"{'treklardan (algebra)':22s} {'—':>8s}   (aralash trek yetmadi)")
    variantlar.append(('haqiqiy f', GroundPlane.from_line(a, b, W, H, f_px=kam['f_px'])))

    # ───── 3. bo'y ─────
    print(f"\n3. BO'Y (metr) — f ga bog'liq emas")
    print(f"{'aktyor':<6} {'haqiqiy':>8} {'o‘lchangan':>11} {'xato':>7} {'baho':>9}")
    print('-' * 46)
    xato = []
    for x in akt:
        if x['nom'] not in mos:
            print(f"{x['nom']:<6} {x['boy_m']:>8.2f} {'—':>11} {'—':>7} {'topilmadi':>9}")
            continue
        p = mos[x['nom']][1]
        hs = [z for z in (gp65.height_m(v / H, h) for _, _, _, v, h in p) if z]
        m = median(hs)
        xato.append(abs(m - x['boy_m']))
        print(f"{x['nom']:<6} {x['boy_m']:>8.2f} {m:>11.2f} {m-x['boy_m']:>+7.2f} "
              f"{('BOLA' if m <= 1.46 else 'kattalar'):>9}")
    if xato:
        print(f"\n  o'rtacha xato {sum(xato)/len(xato):.3f} m, maks {max(xato):.3f} m")

    # ───── 4. tezlik ─────
    print("\n4. TEZLIK (m/s)")
    hdr = (f"{'aktyor':<6} {'haqiqiy':>8} {'chuq.ul':>8} "
           + ' '.join(f"{n:>14}" for n, _ in variantlar))
    print(hdr); print('-' * len(hdr))
    xatolar = {n: [] for n, _ in variantlar}
    for x in akt:
        if x['nom'] not in mos:
            continue
        p = mos[x['nom']][1]
        _, ul = tezlik(variantlar[0][1], p)
        qator = f"{x['nom']:<6} {x['tezlik_m_s']:>8.2f} {(ul or 0):>8.2f} "
        for nom, gp in variantlar:
            s, _ = tezlik(gp, p)
            if s is None:
                qator += f"{'—':>14} "; continue
            xatolar[nom].append(abs(s - x['tezlik_m_s']) / x['tezlik_m_s'])
            qator += f"{s:>8.2f}{s/x['tezlik_m_s']-1:+6.0%}"
        print(qator)
    print()
    for nom, _ in variantlar:
        v = xatolar[nom]
        if v:
            print(f"  {nom:<12} median nisbiy xato {median(v):6.1%}  "
                  f"o'rtacha {sum(v)/len(v):6.1%}  maks {max(v):6.1%}")

    # ───── 5. sekin yuruvchilar ─────
    print("\n5. SEKIN YURUVCHILARNI AJRATISH (chegara 1.0 m/s)")
    for nom, gp in variantlar:
        tp = fp = fn = 0
        for x in akt:
            if x['nom'] not in mos:
                continue
            s, _ = tezlik(gp, mos[x['nom']][1])
            if s is None:
                continue
            sekin = s < 1.0
            tp += sekin and x['sekin']
            fp += sekin and not x['sekin']
            fn += (not sekin) and x['sekin']
        print(f"  {nom:<12} to'g'ri {tp}, yolg'on {fp}, o'tkazib yuborildi {fn}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
