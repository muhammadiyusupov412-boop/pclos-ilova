"""Kadrga ustma-ust belgilar chizish — natijali VIDEO yozish uchun.

Nega kerak: talab "ma'lumotini va videosini yuklab olsa bo'lishi kerak".
`RunConfig.record_video` maydoni bor edi, lekin uni HECH KIM ishlatmasdi —
ya'ni video chiqarish umuman amalga oshirilmagan edi.

Kotlin tomonida bu `Canvas` + `MediaCodec`/`MediaMuxer` ga tushadi; chizish
mantig'i (ranglar, yorliq joylashuvi, nimani ko'rsatish) shu yerdagidek.
"""
import os
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

# Ranglar (BGR emas, RGB)
C_PED = (46, 204, 113)        # tasdiqlangan piyoda
C_PED_NEW = (120, 140, 130)   # hali tasdiqlanmagan
C_RIDER = (243, 156, 18)      # haydovchi/velosipedchi — sanalmaydi
C_VEH = (52, 152, 219)        # transport
C_LINE_PED = (231, 76, 60)
C_LINE_VEH = (155, 89, 182)
C_BOLA = (241, 196, 15)       # bola — ajralib tursin

_FONT_YO_LLAR = (
    '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
)


def font(size: int):
    for p in _FONT_YO_LLAR:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


def _label(d, x, y, matn, rang, ft, W, H, ichida=False):
    """Yorliqni kadrdan chiqib ketmaydigan qilib chizadi."""
    tb = d.textbbox((0, 0), matn, font=ft)
    lw = min(float(W) - 2.0, tb[2] - tb[0] + 10)
    lh = (tb[3] - tb[1]) + 7
    ly = y if ichida else (y - lh if y - lh >= 0 else min(y, H - lh))
    ly = max(0.0, min(ly, H - lh))
    lx = max(0.0, min(x, W - lw))
    d.rectangle([lx, ly, lx + lw, ly + lh], fill=rang)
    d.text((lx + 5, ly + 3), matn, fill=(255, 255, 255), font=ft)


def draw_frame(img: Image.Image, analyzer, frame_no: int,
               scale: float = 1.0, ft=None, ft_sm=None,
               sarlavha: Optional[str] = None) -> Image.Image:
    """Kadrni belgilar bilan chizib, YANGI rasm qaytaradi.

    Ko'rsatiladi: sanash chiziqlari, kuzatuv ramkalari, trek raqami,
    yosh/jins (namuna yetarli bo'lsa) va jami sanoq.
    """
    if scale != 1.0:
        img = img.resize((max(1, int(img.width * scale)),
                          max(1, int(img.height * scale))), Image.BILINEAR)
    else:
        img = img.copy()
    W, H = img.size
    ft = ft or font(max(11, int(H / 55)))
    ft_sm = ft_sm or font(max(10, int(H / 65)))
    d = ImageDraw.Draw(img)

    for ln in analyzer.setup.count_lines():
        col = (C_LINE_PED if ln.mode == 1 else
               C_LINE_VEH if ln.mode == 2 else (200, 200, 200))
        d.line([(ln.a.x * W, ln.a.y * H), (ln.b.x * W, ln.b.y * H)],
               fill=col, width=3)
        _label(d, ln.a.x * W + 4, max(2.0, ln.a.y * H - 18), ln.name,
               (0, 0, 0), ft_sm, W, H, ichida=True)

    eng = analyzer.engine
    tr = eng.tracker
    for t in tr.tracks:
        if t.last_frame != frame_no:
            continue
        conf = tr.confirmed(t)
        if not t.is_person:
            col, nom = C_VEH, 'transport'
        elif t.is_rider:
            col, nom = C_RIDER, 'haydovchi'
        elif conf:
            col, nom = C_PED, 'piyoda'
        else:
            col, nom = C_PED_NEW, 'yangi'
        b = t.box
        d.rectangle([b.x1 * scale, b.y1 * scale, b.x2 * scale, b.y2 * scale],
                    outline=col, width=3 if conf else 1)
        yj = ''
        if eng.attrs.get(t.id):
            v = eng.attr_result(t.id)
            if v:
                yj = f' {v[0]}/{v[1]}'
                if v[0] == 'bola':
                    col = C_BOLA
        matn = f'#{t.id}{yj}' if (nom == 'piyoda' and yj) else f'#{t.id} {nom}{yj}'
        _label(d, b.x1 * scale, b.y1 * scale, matn, col, ft, W, H)

    if sarlavha:
        _label(d, 6, 6, sarlavha, (0, 0, 0), ft, W, H, ichida=True)
    return img


def hisob_matni(analyzer) -> str:
    """Yuqori chapdagi jami hisob."""
    ev = analyzer.log.events
    p = sum(1 for e in ev if e.obj == 'piyoda')
    v = sum(1 for e in ev if e.obj == 'transport')
    er = sum(1 for e in ev if e.gender == 'erkak')
    ay = sum(1 for e in ev if e.gender == 'ayol')
    bola = sum(1 for e in ev if e.obj == 'piyoda' and e.category == 'bola')
    return (f'piyoda {p}  (erkak {er} / ayol {ay} / bola {bola})'
            f'   transport {v}')
