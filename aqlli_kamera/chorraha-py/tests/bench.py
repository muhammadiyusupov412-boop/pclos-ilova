"""kamera modulini ground-truth sahnasida sinaydi.

Prototip emas — `kamera/` paketidagi haqiqiy kod ishlatiladi.
Har bir sanoq hodisasi ground-truth aktyoriga vaqt va balandlik bo'yicha
moslanadi, natijada TP / FP / FN chiqadi.
"""
import json
import os
import sys
import time
from typing import List

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from PIL import Image

from kamera.analyzer import Analyzer
from kamera.attr_classifier import AttrClassifier
from kamera.detector import Detector
from kamera.run_config import RunConfig
from kamera.site_setup import SiteSetup
from kamera.core.attr import AttrDecide

HERE = os.path.dirname(os.path.abspath(__file__))
SCENE = os.path.join(HERE, 'sahna')
OUTDIR = os.path.join(HERE, '.natija')
MODELS = os.environ.get('KAMERA_MODELS', '/home/xolid/chorraha-kuchaytirish/modellar')
FRAME_TOL, HEIGHT_TOL = 25, 0.28


def load_gt(path):
    gt = json.load(open(path))
    return gt, [a for a in gt['actors'] if a['crosses']]


def run(name, frames_dir, gt, actors, *, tile=1, tracker='orig',
        jins='yangi', fps=10):
    """jins: 'ilova'  — APK dagidek: hamma namunaning o'rtachasi, 0.45/0.55
             'yangi'  — eng katta 2 krop, 0.5 chegara, 60 px pol
    """
    if jins == 'ilova':
        AttrDecide.gender_low, AttrDecide.gender_high = 0.45, 0.55
        AttrDecide.gender_top_k = 10 ** 6
        AttrDecide.min_trust_height_px = 0.0
    else:
        AttrDecide.gender_low = AttrDecide.gender_high = 0.50
        AttrDecide.gender_top_k = 2
        AttrDecide.min_trust_height_px = 60.0
    AttrDecide.min_samples_for_gender = 1

    det = Detector(os.path.join(MODELS, 'yolo11n_416.onnx'))
    att = AttrClassifier.create_or_none(os.path.join(MODELS, 'pa100k_attr.onnx'))
    cfg = RunConfig(site='sinov', fps=fps, tile_grid=tile)
    out = os.path.join(OUTDIR, name.replace(' ', '_').replace('+', 'p'))
    an = Analyzer(det, att, cfg, SiteSetup.default(), out,
                  source='sinov sahnasi', process_fps=fps, tracker_mode=tracker)

    n = gt['frame_count']
    t0 = time.time()
    for i in range(n):
        img = Image.open(os.path.join(frames_dir, f'{i:04d}.png')).convert('RGB')
        an.process(img, i / float(fps))
    an.finish()
    secs = time.time() - t0

    events = [e for e in an.log.events if e.obj == 'piyoda']
    return score(name, events, actors, fps, secs, n, an)


def score(name, events, actors, fps, secs, nframes, an):
    free = list(range(len(actors)))
    tp, fp = 0, []
    matched = []
    for e in sorted(events, key=lambda x: x.ts):
        ef = round(e.ts * fps)
        best, bd = None, None
        for i in free:
            a = actors[i]
            if a['cross_frame'] is None:
                continue
            df = abs(a['cross_frame'] - ef)
            # balandlikni hodisadan bilmaymiz -> faqat kadr bo'yicha
            if df <= FRAME_TOL and (bd is None or df < bd):
                best, bd = i, df
        if best is None:
            fp.append(e)
        else:
            free.remove(best)
            tp += 1
            matched.append((actors[best], e))
    fn = [actors[i] for i in free]
    gender_ok = sum(1 for _, e in matched if e.gender != 'noaniq')
    prec = tp / (tp + len(fp)) if tp + len(fp) else 0
    rec = tp / len(actors) if actors else 0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0
    return dict(name=name, tp=tp, fp=len(fp), fn=len(fn), precision=round(prec, 3),
                recall=round(rec, 3), f1=round(f1, 3), gender_ok=gender_ok,
                missed=[a['name'] for a in fn], fps=round(nframes / secs, 2),
                tracks=an.engine.tracker.next_id - 1)


def main(crowd=False):
    scene = os.path.join(HERE, 'sahna-olomon' if crowd else 'sahna')
    gt, actors = load_gt(os.path.join(scene, 'ground-truth.json'))
    frames_dir = os.path.join(scene, 'frames')
    print(f"Ground truth: {len(actors)} ta piyoda chiziqni kesadi "
          f"({', '.join(str(a['height_px']) + 'px' for a in actors)})\n")

    cfgs = ([('ORIG tracker', dict(tile=2, tracker='orig')),
             ('Re-ID tracker', dict(tile=2, tracker='plus'))]
            if crowd else
            [('ORIG (ilovadagidek)', dict(tile=1, tracker='orig', jins='ilova')),
             ('+ yangi jins qarori', dict(tile=1, tracker='orig', jins='yangi')),
             ('+ tiling 2x2', dict(tile=2, tracker='orig', jins='yangi')),
             ('+ tiling + Re-ID', dict(tile=2, tracker='plus', jins='yangi'))])
    rows: List[dict] = []
    for nm, kw in cfgs:
        print(f"▶ {nm} ...", flush=True)
        r = run(nm, frames_dir, gt, actors, **kw)
        rows.append(r)
        print(f"   TP {r['tp']}  FP {r['fp']}  FN {r['fn']}  F1 {r['f1']}  "
              f"jins {r['gender_ok']}  treklar {r['tracks']}  {r['fps']} kadr/s")
        if r['missed']:
            print(f"   yo'qotildi: {', '.join(r['missed'])}")
        print()

    print('=' * 84)
    print(f"{'variant':<24} {'TP':>3} {'FP':>3} {'FN':>3} {'aniqlik':>8} "
          f"{'to‘liqlik':>10} {'F1':>6} {'jins':>5} {'treklar':>8} {'kadr/s':>8}")
    print('-' * 84)
    for r in rows:
        print(f"{r['name']:<24} {r['tp']:>3} {r['fp']:>3} {r['fn']:>3} "
              f"{r['precision']:>8.2f} {r['recall']:>10.2f} {r['f1']:>6.2f} "
              f"{r['gender_ok']:>5} {r['tracks']:>8} {r['fps']:>8.1f}")
    json.dump(rows, open(os.path.join(OUTDIR, 'natija.json'), 'w'), indent=2, ensure_ascii=False)


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--crowd', action='store_true')
    os.makedirs(OUTDIR, exist_ok=True)
    main(ap.parse_args().crowd)
