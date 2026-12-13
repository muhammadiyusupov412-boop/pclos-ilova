"""Detector.kt oynasi + TiledDetect.kt.

Kotlin: class Detector(ctx: Context, asset: String = "yolo11n_416.onnx", size: Int = 416)

APK dan aniqlangan: letterbox rang (114,114,114), /255 normallashtirish (mean/std YO'Q),
conf 0.35, NMS IoU 0.50, faqat Coco.TRACKED sinflari.
"""
from typing import List, Optional, Sequence
import numpy as np
import onnxruntime as ort
from PIL import Image

from .core.box import Box
from .core.detection import Detection
from .core import coco

PAD_COLOR = (114, 114, 114)


class Detector:
    def __init__(self, model_path: str, size: int = 416,
                 conf_threshold: float = 0.35, iou_threshold: float = 0.50,
                 providers: Optional[Sequence[str]] = None):
        self.size = size
        self.conf_threshold = conf_threshold
        self.iou_threshold = iou_threshold
        self.session = ort.InferenceSession(
            model_path, providers=list(providers or ['CPUExecutionProvider']))
        self.input_name = self.session.get_inputs()[0].name
        self._cls_rows = sorted(coco.TRACKED)

    # ─────────────── Kotlin: private fun letterbox ───────────────
    def _letterbox(self, img: Image.Image):
        w, h = img.size
        s = min(self.size / w, self.size / h)
        nw, nh = w * s, h * s
        dx, dy = (self.size - nw) / 2.0, (self.size - nh) / 2.0
        canvas = Image.new('RGB', (self.size, self.size), PAD_COLOR)
        canvas.paste(img.resize((round(nw), round(nh)), Image.BILINEAR),
                     (round(dx), round(dy)))
        return canvas, s, dx, dy

    def _infer(self, img: Image.Image) -> List[Detection]:
        lb, s, dx, dy = self._letterbox(img)
        x = np.transpose(np.asarray(lb, np.float32) / 255.0, (2, 0, 1))[None]
        out = self.session.run(None, {self.input_name: x})[0][0]      # [84, N]

        scores = out[[c + 4 for c in self._cls_rows], :]
        best_i = scores.argmax(axis=0)
        best_v = scores.max(axis=0)
        keep = np.nonzero(best_v > self.conf_threshold)[0]

        dets: List[Detection] = []
        for j in keep:
            c = self._cls_rows[best_i[j]]
            cx, cy, bw, bh = out[0, j], out[1, j], out[2, j], out[3, j]
            dets.append(Detection(
                Box(float((cx - bw / 2 - dx) / s), float((cy - bh / 2 - dy) / s),
                    float((cx + bw / 2 - dx) / s), float((cy + bh / 2 - dy) / s)),
                int(c), float(best_v[j])))
        return dets

    # ─────────────── Kotlin: private fun nms ───────────────
    def _nms(self, dets: List[Detection]) -> List[Detection]:
        rest = sorted(dets, key=lambda d: -d.score)
        keep: List[Detection] = []
        while rest:
            d = rest.pop(0)
            keep.append(d)
            rest = [o for o in rest
                    if not (o.cls == d.cls and d.box.iou(o.box) > self.iou_threshold)]
        return keep

    # ─────────────── Kotlin: fun detect(bmp: Bitmap) ───────────────
    def detect(self, img: Image.Image) -> List[Detection]:
        return self._nms(self._infer(img))

    # ─────────────── TiledDetect.kt ───────────────
    OVERLAP = 0.18
    EDGE_MARGIN = 3.0

    def detect_tiled(self, img: Image.Image, grid: int = 2) -> List[Detection]:
        """Butun kadr + grid x grid bo'laklar. grid=1 bo'lsa oddiy detect.

        O'lchangan: to'liqlik 0.67 -> 0.83, F1 0.80 -> 0.91, lekin 5 barobar sekin.
        3x3 YOMONROQ natija berdi — 2x2 da qoling.
        """
        if grid <= 1:
            return self.detect(img)

        out = list(self._infer(img))
        fw, fh = img.size
        tw, th = fw / grid, fh / grid
        ox, oy = tw * self.OVERLAP, th * self.OVERLAP

        for ty in range(grid):
            for tx in range(grid):
                x0 = max(0, int(tx * tw - ox))
                y0 = max(0, int(ty * th - oy))
                x1 = min(fw, int((tx + 1) * tw + ox))
                y1 = min(fh, int((ty + 1) * th + oy))
                if x1 - x0 < 32 or y1 - y0 < 32:
                    continue
                for d in self._infer(img.crop((x0, y0, x1, y1))):
                    b = d.box
                    m = self.EDGE_MARGIN
                    # bo'lakning ICHKI chetiga tegsa — kesilgan, tashlaymiz
                    if ((b.x1 <= m and x0 > 0) or (b.x2 >= (x1 - x0) - m and x1 < fw) or
                            (b.y1 <= m and y0 > 0) or (b.y2 >= (y1 - y0) - m and y1 < fh)):
                        continue
                    out.append(Detection(
                        Box(b.x1 + x0, b.y1 + y0, b.x2 + x0, b.y2 + y0), d.cls, d.score))
        return self._nms(out)
