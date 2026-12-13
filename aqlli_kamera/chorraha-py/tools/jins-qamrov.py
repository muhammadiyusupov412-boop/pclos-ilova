"""Haqiqiy sahnalarda nechta piyoda jins javobini oladi?

Aniqlikni o'lchab bo'lmaydi (sahna sprite'larining jinsi menga ham noaniq),
lekin QAMROV ni o'lchash mumkin: nechta sanalgan piyoda javob oldi.

    .venv/bin/python tools/jins-qamrov.py
"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from PIL import Image
from kamera.analyzer import Analyzer
from kamera.attr_classifier import AttrClassifier
from kamera.core.attr import AttrDecide
from kamera.detector import Detector
from kamera.run_config import RunConfig, MODE_BOTH
from kamera.site_setup import SiteSetup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAHNALAR = [('ground-truth', 'tests/sahna/frames', 10),
            ('olomon', 'tests/sahna-olomon/frames', 20),
            ('bo‘y', 'tests/sahna-boy/frames', 12)]


def yurgiz(rel, fps, tile, **sozlama):
    eski = {k: getattr(AttrDecide, k) for k in sozlama}
    for k, v in sozlama.items():
        setattr(AttrDecide, k, v)
    try:
        det = Detector(os.path.join(ROOT, 'modellar', 'yolo11n_416.onnx'))
        att = AttrClassifier.create_or_none(os.path.join(ROOT, 'modellar', 'pa100k_attr.onnx'))
        cfg = RunConfig(site='q', interval_min=15, fps=fps, conf=0.35,
                        mode=MODE_BOTH, tile_grid=tile)
        an = Analyzer(det, att, cfg, SiteSetup.default(),
                      os.path.join(ROOT, 'tests', '.natija', 'qamrov'),
                      source='q', process_fps=fps, tracker_mode='plus',
                      keep_best=sozlama.get('_keep', True))
        d = os.path.join(ROOT, rel)
        t0 = time.time()
        for i, fn in enumerate(sorted(os.listdir(d))):
            an.process(Image.open(os.path.join(d, fn)).convert('RGB'), 1e9 + i / fps)
        an.finish()
        ped = [e for e in an.log.events if e.obj == 'piyoda']
        kat = [max((x.crop_height_px for x in an.engine.attrs.get(e.track_id, [])),
                   default=0.0) for e in ped]
        return ped, kat, time.time() - t0
    finally:
        for k, v in eski.items():
            setattr(AttrDecide, k, v)


def main():
    hdr = (f"{'sahna':14s} {'variant':26s} {'piyoda':>7s} {'javob':>6s} "
           f"{'erkak':>6s} {'ayol':>5s} {'noaniq':>7s} {'kadr/s':>7s}")
    print(hdr); print('-' * len(hdr))
    for nom, rel, fps in SAHNALAR:
        for vnom, sz in (
                ('ESKI (tarqoqlik 0.30)', dict(gender_low=0.45, gender_high=0.55,
                                               gender_top_k=99,
                                               min_trust_height_px=0.0)),
                ('YANGI (eng katta 2, pol 60)', dict()),
        ):
            ped, kat, dt = yurgiz(rel, fps, 2, **sz)
            j = [e for e in ped if e.gender in ('erkak', 'ayol')]
            print(f"{nom:14s} {vnom:26s} {len(ped):7d} "
                  f"{(len(j)/len(ped) if ped else 0):6.0%} "
                  f"{sum(1 for e in j if e.gender=='erkak'):6d} "
                  f"{sum(1 for e in j if e.gender=='ayol'):5d} "
                  f"{len(ped)-len(j):7d} {len(os.listdir(os.path.join(ROOT,rel)))/dt:7.1f}")
        print()


if __name__ == '__main__':
    main()
