"""Matcher.kt oynasi — Hungarian + tashqi ko'rinish bilan moslashtirish."""
import math
from typing import List, Optional, Sequence
import numpy as np
from scipy.optimize import linear_sum_assignment

from .detection import Detection
from . import coco
from .appearance import similarity

APP_WEIGHT = 0.35
MIN_SCORE = 0.02
IMPOSSIBLE = 1_000_000.0


def assign(tracks, dets: Sequence[Detection], frame: int, iou_threshold: float,
           det_app: Sequence[Optional[np.ndarray]],
           app_weight: float = APP_WEIGHT) -> List[int]:
    """Kotlin: fun assign(...): IntArray — har bir trek uchun aniqlanish indeksi yoki -1"""
    if not tracks or not dets:
        return [-1] * len(tracks)

    cost = np.full((len(tracks), len(dets)), IMPOSSIBLE, dtype=np.float64)

    for ti, t in enumerate(tracks):
        p = t.predicted(frame)
        diag = math.hypot(p.w, p.h)
        missed = min(max(frame - t.last_frame, 0), 8)
        reach = diag * (0.6 + 0.25 * missed)
        for di, d in enumerate(dets):
            if (d.cls == coco.PERSON) != t.is_person:
                continue
            iou = p.iou(d.box)
            dist = math.hypot(p.cx - d.box.cx, p.cy - d.box.cy)
            if iou <= 0.0 and dist > reach:
                continue
            geo = max(iou, (1.0 - dist / (reach + 1e-6)) * 0.5 if reach > 0 else 0.0)
            sim = max(0.0, similarity(t.appearance, det_app[di] if di < len(det_app) else None))
            score = (1.0 - app_weight) * geo + app_weight * sim
            if score >= MIN_SCORE:
                cost[ti, di] = 1.0 - score

    rows, cols = linear_sum_assignment(cost)
    out = [-1] * len(tracks)
    for r, c in zip(rows, cols):
        if cost[r, c] < 1.0 - MIN_SCORE:
            out[r] = int(c)
    return out
