"""AttrClassifier.kt oynasi.

Kotlin: class AttrClassifier private constructor(session: OrtSession)
        companion object { fun createOrNull(ctx): AttrClassifier? }

APK dan aniqlangan: krop box.expand(0.1), min 8x16 px, 192x256 bilinear,
ImageNet mean/std, chiqish indekslari 19/20/21/22.
"""
from typing import Optional
import numpy as np
import onnxruntime as ort
from PIL import Image

from .core.box import Box
from .core.attr import Attr

W, H = 192, 256
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)

# PA-100K indekslari
IDX_AGE_OVER60 = 19
IDX_AGE_18_60 = 20
IDX_AGE_LESS18 = 21
IDX_FEMALE = 22


class AttrClassifier:
    # Kotlin'da bu `null` qaytarib jim yiqilardi — bu yerda sabab saqlanadi
    last_error: Optional[str] = None

    def __init__(self, session: ort.InferenceSession):
        self.session = session
        self.input_name = session.get_inputs()[0].name

    @classmethod
    def create_or_none(cls, model_path: str,
                       providers=None) -> Optional['AttrClassifier']:
        """Kotlin: fun createOrNull(ctx: Context): AttrClassifier?

        APK da bu funksiya har qanday xatoni YUTADI va null qaytaradi — shuning
        uchun model yuklanmasa yosh/jins jimgina yo'qoladi. Bu yerda sabab
        `last_error` da saqlanadi.
        """
        try:
            s = ort.InferenceSession(model_path,
                                     providers=list(providers or ['CPUExecutionProvider']))
            return cls(s)
        except Exception as e:                      # noqa: BLE001 — Kotlin'dagidek keng
            cls.last_error = f"{type(e).__name__}: {e}"
            return None

    def classify(self, frame: Image.Image, box: Box) -> Optional[Attr]:
        """Kotlin: fun classify(frame: Bitmap, box: Box): Attr?"""
        b = box.expand(0.1)
        fw, fh = frame.size
        x1 = int(min(max(b.x1, 0), fw - 1))
        y1 = int(min(max(b.y1, 0), fh - 1))
        x2 = int(min(max(b.x2, x1 + 1), fw))
        y2 = int(min(max(b.y2, y1 + 1), fh))
        if (x2 - x1) < 8 or (y2 - y1) < 16:
            return None

        crop = frame.crop((x1, y1, x2, y2)).resize((W, H), Image.BILINEAR)
        a = (np.asarray(crop, np.float32) / 255.0 - MEAN) / STD
        x = np.transpose(a, (2, 0, 1))[None]
        out = self.session.run(None, {self.input_name: x})[0][0]

        # APK dagi heuristika: qiymatlar [0,1] dan tashqarida bo'lsa sigmoid
        if ((out < 0) | (out > 1)).any():
            out = 1.0 / (1.0 + np.exp(-out))

        return Attr(child=float(out[IDX_AGE_LESS18]),
                    adult=float(out[IDX_AGE_18_60]),
                    elderly=float(out[IDX_AGE_OVER60]),
                    female=float(out[IDX_FEMALE]))
