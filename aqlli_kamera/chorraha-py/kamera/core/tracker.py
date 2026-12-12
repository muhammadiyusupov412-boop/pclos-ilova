"""Tracker.kt oynasi + kuchaytirilgan variant.

Kotlin: class Tracker(iouThreshold: Float = 0.25f, maxAgeFrames: Int = 30, minHits: Int = 3)

ikki rejim:
    mode='orig' — APK dagi mantiqning aynan o'zi (ochko'z moslashtirish)
    mode='plus' — Matcher.kt: Hungarian + tashqi ko'rinish

O'lchangan (olomon sahnasi, 10 piyoda, 200 kadr):
    orig : 20 ta trek yaratildi
    plus : 15 ta trek yaratildi   (bo'linish 2 barobar kam)
Sanoq ikkalasida ham 8/10 — farq hosila ko'rsatkichlarda (tezlik, kutish, PET).
"""
import math
from typing import Dict, List, Optional, Sequence

from .box import Box
from .detection import Detection
from .track import Track
from . import coco

EPS = 1e-6
WEAK_SCORE = 0.01        # APK: 1008981770 = 0.01f
REACH_FACTOR = 0.6       # APK: diag * 0.6f
RIDER_EXPAND = 0.30      # APK: det.box.expand(0.30f).contains(foot)
RIDER_IOU = 0.20         # APK: det.box.iou(track.box) > 0.20f


class Tracker:
    def __init__(self, iou_threshold: float = 0.25, max_age_frames: int = 30,
                 min_hits: int = 3, mode: str = 'orig',
                 app_weight: float = 0.35, reid_max_age: int = 45):
        self.iou_threshold = iou_threshold
        self.max_age_frames = max_age_frames
        self.min_hits = min_hits
        self.mode = mode
        self.app_weight = app_weight
        self.reid_max_age = reid_max_age
        self.tracks: List[Track] = []
        self.next_id = 1

    # Kotlin: fun confirmed(t: Track): Boolean = t.hits >= minHits
    def confirmed(self, t: Track) -> bool:
        return t.hits >= self.min_hits

    @property
    def _age_limit(self) -> int:
        return self.reid_max_age if self.mode == 'plus' else self.max_age_frames

    # ─────────────────────── moslashtirish ───────────────────────
    def _assign_orig(self, dets: Sequence[Detection], frame: int) -> List[int]:
        """APK dagi ochko'z usul: nomzodlarni ballga qarab saralab, navbat bilan biriktiradi."""
        cand = []
        for ti, t in enumerate(self.tracks):
            p = t.predicted(frame)
            diag = math.hypot(p.w, p.h)
            for di, d in enumerate(dets):
                if (d.cls == coco.PERSON) != t.is_person:
                    continue
                v = p.iou(d.box)
                if v < self.iou_threshold:
                    dist = math.hypot(p.cx - d.box.cx, p.cy - d.box.cy)
                    if dist > diag * REACH_FACTOR:
                        continue
                    v = (1.0 - dist / (diag * REACH_FACTOR + EPS)) * WEAK_SCORE
                cand.append((v, ti, di))

        assign = [-1] * len(self.tracks)
        used_t, used_d = set(), set()
        for v, ti, di in sorted(cand, key=lambda x: -x[0]):
            if ti in used_t or di in used_d:
                continue
            used_t.add(ti)
            used_d.add(di)
            assign[ti] = di
        return assign

    def _assign_plus(self, dets: Sequence[Detection], frame: int,
                     det_app: Sequence[Optional['object']]) -> List[int]:
        """Matcher.kt: Hungarian + tashqi ko'rinish."""
        from .matcher import assign as hungarian_assign
        return hungarian_assign(self.tracks, dets, frame, self.iou_threshold,
                                det_app, self.app_weight)

    # ─────────────────────── asosiy ───────────────────────
    def update(self, dets: Sequence[Detection], frame: int,
               frame_img=None) -> List[Track]:
        """Kotlin: fun update(dets: List<Detection>, frame: Int): List<Track>
        Qaytaradi: o'chirilgan treklar."""
        det_app: List[Optional[object]] = [None] * len(dets)
        if self.mode == 'plus' and frame_img is not None:
            from .appearance import signature
            det_app = [signature(frame_img, d.box) for d in dets]

        if self.mode == 'plus':
            assign = self._assign_plus(dets, frame, det_app)
        else:
            assign = self._assign_orig(dets, frame)

        matched_d = set()
        for ti, di in enumerate(assign):
            if di < 0:
                continue
            matched_d.add(di)
            t = self.tracks[ti]
            d = dets[di]
            t.observe(d.box, d.cls, frame)
            if self.mode == 'plus':
                from .appearance import blend
                t.appearance = blend(t.appearance, det_app[di])

        # yangi treklar
        for di, d in enumerate(dets):
            if di in matched_d:
                continue
            t = Track(self.next_id, d.box, d.cls, frame)
            if self.mode == 'plus':
                t.appearance = det_app[di]
            self.tracks.append(t)
            self.next_id += 1

        self._vote_riders(dets, frame)

        removed = [t for t in self.tracks if frame - t.last_frame > self._age_limit]
        self.tracks = [t for t in self.tracks if frame - t.last_frame <= self._age_limit]
        return removed

    def _vote_riders(self, dets: Sequence[Detection], frame: int) -> None:
        """Velosiped/mototsikl ustidagi odamni 'haydovchi' deb belgilaydi.
        APK: faqat cls 1 (velosiped) va 3 (mototsikl) hisobga olinadi."""
        two_wheel = [d for d in dets if d.cls in (1, 3)]
        for t in self.tracks:
            if t.last_frame != frame or not t.is_person:
                continue
            t.person_votes += 1
            foot = t.foot
            on_bike = any(
                d.box.expand(RIDER_EXPAND).contains(foot.x, foot.y)
                or d.box.iou(t.box) > RIDER_IOU
                for d in two_wheel
            )
            if on_bike:
                t.rider_votes += 1
