"""Appearance.kt oynasi — to'silgandan keyin qayta tanish uchun rang imzosi.

Re-ID neyron tarmog'i EMAS: krop 6x9 to'rga siqiladi, RGB qiymatlari
vektorga aylanadi (162 o'lcham) va L2 normallashtiriladi.
"""
from typing import Optional
import numpy as np
from PIL import Image
from .box import Box

GW, GH = 6, 9
DIM = GW * GH * 3


def signature(frame: Image.Image, box: Box) -> Optional[np.ndarray]:
    """Kotlin: fun of(frame: Bitmap, box: Box): FloatArray?"""
    w, h = frame.size
    x1 = int(min(max(box.x1, 0), w - 1))
    y1 = int(min(max(box.y1, 0), h - 1))
    x2 = int(min(max(box.x2, x1 + 1), w))
    y2 = int(min(max(box.y2, y1 + 1), h))
    if (x2 - x1) < 4 or (y2 - y1) < 6:
        return None
    small = frame.crop((x1, y1, x2, y2)).resize((GW, GH), Image.BILINEAR)
    v = (np.asarray(small, np.float32) / 255.0).reshape(-1)
    n = float(np.linalg.norm(v))
    return (v / n) if n > 0 else None


def similarity(a: Optional[np.ndarray], b: Optional[np.ndarray]) -> float:
    """Kotlin: fun similarity(a: FloatArray?, b: FloatArray?): Float"""
    if a is None or b is None or a.shape != b.shape:
        return 0.0
    return float(np.dot(a, b))


def blend(old: Optional[np.ndarray], new: Optional[np.ndarray],
          alpha: float = 0.35) -> Optional[np.ndarray]:
    """Kotlin: fun blend(old, new, alpha): FloatArray?"""
    if new is None:
        return old
    if old is None:
        return new.copy()
    out = (1 - alpha) * old + alpha * new
    n = float(np.linalg.norm(out))
    return (out / n) if n > 0 else out
