"""Bo'y orqali yosh aniqlashni UCHIDAN-UCHIGA sinaydi.

tests/sahna-boy dagi perspektivasi to'g'ri sahnani to'liq quvurdan
o'tkazadi (detektor -> tracker -> dvigatel -> geometriya) va natijani
ground-truth bilan solishtiradi.

    .venv/bin/python tools/boy-oxirigacha.py
    .venv/bin/python tools/boy-oxirigacha.py --tile 2
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from PIL import Image

from kamera.analyzer import Analyzer
from kamera.attr_classifier import AttrClassifier
from kamera.detector import Detector
from kamera.run_config import RunConfig, MODE_BOTH
from kamera.site_setup import SiteSetup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAHNA = os.path.join(ROOT, 'tests', 'sahna-boy')
MODELS = os.path.join(ROOT, 'modellar')


def yurgiz(tile, tracker, use_stature, limit=0):
    gt = json.load(open(os.path.join(SAHNA, 'ground-truth.json'), encoding='utf-8'))
    det = Detector(os.path.join(MODELS, 'yolo11n_416.onnx'))
    att = AttrClassifier.create_or_none(os.path.join(MODELS, 'pa100k_attr.onnx'))
    setup = SiteSetup.default()
    cfg = RunConfig(site='boy-sinov', interval_min=15, fps=gt['fps'], conf=0.35,
                    mode=MODE_BOTH, tile_grid=tile)
    out = os.path.join(ROOT, 'tests', '.natija', 'boy')
    an = Analyzer(det, att, cfg, setup, out, source='sahna-boy',
                  process_fps=gt['fps'], tracker_mode=tracker)
    an.engine.stature = an.engine.stature if use_stature else None

    d = os.path.join(SAHNA, 'frames')
    files = sorted(os.listdir(d))[:limit or None]
    t0 = time.time()
    for i, fn in enumerate(files):
        an.process(Image.open(os.path.join(d, fn)).convert('RGB'), 1.0e9 + i / gt['fps'])
    an.finish()
    return gt, an, len(files), time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tile', type=int, default=1)
    ap.add_argument('--tracker', default='plus')
    ap.add_argument('--limit', type=int, default=0)
    a = ap.parse_args()

    bolalar_gt = {x['nom'] for x in a and json.load(
        open(os.path.join(SAHNA, 'ground-truth.json'), encoding='utf-8'))['aktyorlar']
        if x['yosh'] == 'bola' and x['kesadi']}

    natijalar = []
    for nom, st in (('geometriyasiz (hozirgi ilova)', False),
                    ('geometriya bilan', True)):
        gt, an, nk, dt = yurgiz(a.tile, a.tracker, st, a.limit)
        hod = [e for e in an.log.events if e.obj == 'piyoda']
        bola = [e for e in hod if e.category == 'bola']
        sp = an.engine.stature
        natijalar.append((nom, hod, bola, sp, nk, dt))

    print(f"\nSahna: {len(bolalar_gt)} ta bola kesib o'tadi "
          f"({', '.join(sorted(bolalar_gt))}); jami 14 ta piyoda kesadi")
    print(f"Sozlama: tile={a.tile}  tracker={a.tracker}\n")

    hdr = (f"{'variant':32s} {'sanoq':>6s} {'bola':>5s} {'kattalar':>9s} "
           f"{'keksa':>6s} {'kadr/s':>7s}")
    print(hdr); print('-' * len(hdr))
    for nom, hod, bola, sp, nk, dt in natijalar:
        k = sum(1 for e in hod if e.category == 'kattalar')
        ke = sum(1 for e in hod if e.category == 'keksa')
        print(f"{nom:32s} {len(hod):6d} {len(bola):5d} {k:9d} {ke:6d} {nk/dt:7.1f}")

    nom, hod, bola, sp, nk, dt = natijalar[-1]
    print(f"\nMoslangan chiziq: a={sp.a:.4f} b={sp.b:.4f}  "
          f"(haqiqiy A={0.42} B={0.06})")
    print(f"  moslik sifati = {sp.fit_quality:.3f}   treklar = {sp.n_tracks}   "
          f"bolalar ulushi = {sp.child_share:.0%}   shubhali = {sp.suspect}")

    print(f"\n{'trek':>5s} {'toifa':>9s} {'manba':>11s} {'boy_nisbat':>11s}")
    print('-' * 40)
    for e in sorted(hod, key=lambda e: e.ts):
        r = '' if e.stature_ratio != e.stature_ratio else f'{e.stature_ratio:.3f}'
        print(f"{e.track_id:5d} {e.category:>9s} {e.age_source:>11s} {r:>11s}")

    # Ground truth bilan solishtirish: nisbatni aktyorga bog'lab bo'lmaydi
    # (trek ID lar boshqa), shuning uchun SONLAR bo'yicha solishtiramiz.
    print(f"\nKutilgan nisbatlar: bola 0.71 / 0.77 / 0.85,  "
          f"kattalar 0.94–1.06")
    topildi = len(bola)
    print(f"\nNATIJA: {topildi} ta bola topildi (kutilgan {len(bolalar_gt)})")
    soxta = [e for e in bola if e.stature_ratio == e.stature_ratio
             and e.stature_ratio > 0.90]
    if soxta:
        print(f"  OGOHLANTIRISH: {len(soxta)} ta shubhali (nisbat > 0.90)")


if __name__ == '__main__':
    main()
