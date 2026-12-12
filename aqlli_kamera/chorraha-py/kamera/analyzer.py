"""Analyzer.kt oynasi — detector + classifier + engine ni bog'laydi.

Kotlin: class Analyzer(detector, attr, cfg, setup, dir, source, processFps)
"""
import os
import time
from datetime import datetime
from typing import List, Optional

from PIL import Image

from .core.attr import Attr
from .core.box import Box
from .core.counting_engine import CountingEngine
from .core.session_log import SessionLog
from .core import summary as summary_mod
from .detector import Detector
from .attr_classifier import AttrClassifier
from .run_config import RunConfig, MODE_VEH, MODE_PED
from .site_setup import SiteSetup


class Analyzer:
    def __init__(self, detector: Detector, attr: Optional[AttrClassifier],
                 cfg: RunConfig, setup: SiteSetup, out_dir: str,
                 source: str, process_fps: int = 10,
                 tracker_mode: str = 'orig', device: str = 'desktop (python)',
                 use_stature: bool = True, keep_best: bool = True,
                 use_ground: bool = True, fov_deg: Optional[float] = None,
                 focal_px: Optional[float] = None):
        self.detector = detector
        self.attr = attr
        self.cfg = cfg
        self.setup = setup
        self.dir = out_dir
        self.source = source
        self.process_fps = process_fps
        self.device = device

        os.makedirs(out_dir, exist_ok=True)
        self.log = SessionLog(out_dir, cfg.interval_min)
        self.engine = CountingEngine(
            setup.count_lines(), self.log,
            max_age=max(10, process_fps * 3),
            study=setup.study(cfg),
            tracker_mode=tracker_mode,
            use_stature=use_stature,
            keep_best_samples=keep_best,
            use_ground=use_ground and use_stature,
            fov_deg=fov_deg, focal_px=focal_px)

        self.frame = 0
        self.start_ms: Optional[float] = None
        self.last_ms: Optional[float] = None

    # Kotlin: private fun filterDets(dets)
    def _filter_dets(self, dets):
        if self.cfg.mode == MODE_VEH:
            return [d for d in dets if d.cls != 0]
        return dets

    # Kotlin: fun process(bmp: Bitmap, ts: Long)
    def process(self, img: Image.Image, ts: float) -> None:
        if self.frame == 0:
            self.start_ms = ts
        self.last_ms = ts
        self.frame += 1

        if self.cfg.tile_grid > 1:
            raw = self.detector.detect_tiled(img, self.cfg.tile_grid)
        else:
            raw = self.detector.detect(img)
        dets = self._filter_dets(raw)

        src = None
        if self.cfg.mode != MODE_VEH and self.attr is not None:
            def src(track_id: int, box: Box) -> Optional[Attr]:
                return self.attr.classify(img, box)

        w, h = img.size
        self.engine.process(dets, self.frame, w, h, ts, src, frame_img=img)

    # Kotlin: fun finish()
    def finish(self) -> dict:
        self.engine.flush()
        meta = self._meta()
        duration = 0.0
        if self.start_ms is not None and self.last_ms is not None:
            duration = (self.last_ms - self.start_ms) / 60.0

        out = {
            'malumot.txt': summary_mod.write_info(self.dir, meta, self.setup.count_lines()),
            'hodisalar.csv': self.log.write_events(),
            'intervallar.csv': self.log.write_intervals(),
            'xulosa.csv': summary_mod.write(
                self.dir, summary_mod.build(meta, self.log,
                                            self.engine.metrics, duration)),
        }
        # StudyMetrics o'z uchta faylini yozadi (piyoda_otish, transport_tezlik,
        # konfliktlar) — ilovada ham shu uchta fayl bor.
        if self.engine.metrics is not None:
            out.update(self.engine.metrics.write_csvs(self.dir))
        return out

    def _meta(self) -> dict:
        end = datetime.fromtimestamp(self.last_ms or time.time())
        return {
            'chorraha': self.cfg.site,
            'manba': self.source,
            'rejim': self.cfg.mode_name,
            'tugadi': end.strftime('%Y-%m-%d %H:%M:%S'),
            'interval_daqiqa': self.cfg.interval_min,
            'tahlil_kadr_s': self.process_fps,
            'ishonch_chegara': self.cfg.conf,
            'ob_havo': self.setup.weather,
            'yoritilganlik': self.setup.lighting,
            'boshqaruv_turi': self.setup.control_type,
            'yosh_jins_modeli': summary_mod.MODEL_ATTR,
            'aniqlash_modeli': (summary_mod.MODEL_DET +
                                (f', {self.cfg.tile_grid}x{self.cfg.tile_grid} tiling'
                                 if self.cfg.tile_grid > 1 else '')),
            'qurilma': self.device,
        }
