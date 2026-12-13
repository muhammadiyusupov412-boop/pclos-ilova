"""Yer tekisligi — bo'y kalibrlashidan HAQIQIY metrga o'tish.

APK da YO'Q. Nega kerak bo'ldi
──────────────────────────────
Ilovada piyoda tezligi `crosswalk_len_m`, transport tezligi `speed_dist_m` ga
tayanadi — ikkisini ham FOYDALANUVCHI qo'lda o'lchab kiritishi kerak.
Kiritmasa `SiteSetup.study()` None qaytaradi va butun StudyMetrics
(kutish vaqti, tezlik, PET, konflikt) umuman ishga tushmaydi. Amalda demak
hech kim o'lchamagan -> hech narsa hisoblanmagan.

Lekin `stature.py` allaqachon sahnaning geometriyasini o'rganib olgan:

    piksel_balandlik(y) = a·y + b        (1.70 m odam uchun, y — normallangan qator)

Bu chiziqning o'zida kameraning butun kalibrlashi yashiringan.

Matematika
──────────
Bitta vertikal ustunning kadrdagi balandligi (klassik natija):

    H / h_kam = (y_oyoq − y_ufq) ⁄ ... ,  ya'ni  piksel_balandlik = (H/h_kam)·(v − v₀)

Demak chiziqning koeffitsiyentlari to'g'ridan-to'g'ri ma'no beradi:

    a  = H_kattalar / h_kam      ->   h_kam = 1.70 / a      (kamera balandligi, m!)
    v₀ = −b/a                    ->   ufq qatori

Yer ustidagi nuqtaning koordinatasi (u, v) piksel:

    chuqurlik   R = f · h_kam / (v − v₀)
    yon siljish X = (u − u_markaz) · R / f = (u − u_markaz) · h_kam / (v − v₀)

DIQQAT, eng muhim nuqta: **X da f qisqaradi.** Ya'ni kameradan YON tomonga
bo'lgan masofa fokus masofasini BILMASDAN ham aniq hisoblanadi — faqat bo'y
chizig'i yetarli. Chuqurlik (R) esa f ni talab qiladi.

Shuning uchun:
  • yon harakat          -> kalibrlashsiz, aniq;
  • kameraga yaqinlashish -> f kerak. f ni ikki yo'l bilan olamiz:
      1) ko'rish burchagidan (standart 65°, telefon asosiy kamerasi);
      2) O'Z-O'ZINI KALIBRLASH: piyoda yo'lda tezligini deyarli
         o'zgartirmaydi, shuning uchun "tezligi eng barqaror chiqadigan" f
         to'g'ri f ga yaqin (`focal_from_tracks`).

Har bir o'lchov uchun `depth_share` ham qaytariladi — natija f taxminiga
qanchalik bog'liqligini o'shandan ko'rish mumkin.
"""
import math
from dataclasses import dataclass
from statistics import median
from typing import List, Optional, Sequence, Tuple

ADULT_M = 1.70              # kattalarning o'rtacha bo'yi (stature.py bilan bir xil)
DEFAULT_FOV_DEG = 65.0      # telefon asosiy kamerasi, gorizontal
MIN_V_GAP = 0.02            # ufqdan shuncha pastda bo'lsin (normallangan)


@dataclass(frozen=True)
class GroundPlane:
    """Bo'y chizig'idan qurilgan yer tekisligi.

    `a`, `b` — stature.py dagi chiziq (normallangan y va balandlik uchun).
    """
    a: float
    b: float
    frame_w: int
    frame_h: int
    f_px: float
    f_source: str = 'fov'           # 'fov' | 'treklar'
    fov_deg: float = DEFAULT_FOV_DEG

    # ───────────────────────── qurish ─────────────────────────
    @staticmethod
    def from_line(a: float, b: float, frame_w: int, frame_h: int,
                  fov_deg: float = DEFAULT_FOV_DEG,
                  f_px: Optional[float] = None,
                  f_source: str = 'fov') -> Optional['GroundPlane']:
        if a <= 1e-9 or frame_w <= 0 or frame_h <= 0:
            return None             # chiziq yotiq yoki teskari -> geometriya yo'q
        if f_px is None:
            yarim = math.radians(max(5.0, min(170.0, fov_deg)) / 2.0)
            f_px = (frame_w / 2.0) / math.tan(yarim)
        if not (f_px > 0.0) or not math.isfinite(f_px):
            return None
        return GroundPlane(a, b, frame_w, frame_h, f_px, f_source, fov_deg)

    # ───────────────────────── asosiy kattaliklar ─────────────────────────
    @property
    def cam_height_m(self) -> float:
        """Kamera balandligi, metr. Chorrahada odatda 3–8 m."""
        return ADULT_M / self.a

    @property
    def horizon_y(self) -> float:
        """Ufq qatori, normallangan (0..1). Manfiy = kadr tepasidan yuqorida."""
        return -self.b / self.a

    @property
    def fov_h_deg(self) -> float:
        return math.degrees(2.0 * math.atan((self.frame_w / 2.0) / self.f_px))

    @property
    def tilt_deg(self) -> float:
        """Kameraning pastga egilishi. Ufq kadrning qayerdaligidan chiqadi."""
        dv = (0.5 - self.horizon_y) * self.frame_h
        return math.degrees(math.atan(dv / self.f_px))

    def expected_px(self, y: float) -> float:
        """y qatorida 1.70 m odamning kutilgan piksel balandligi."""
        return (self.a * y + self.b) * self.frame_h

    def mpp(self, y: float) -> Optional[float]:
        """Yon yo'nalishdagi metr/piksel. f ga BOG'LIQ EMAS."""
        e = self.expected_px(y)
        return (ADULT_M / e) if e > 1e-6 else None

    # ───────────────────────── bo'y ─────────────────────────
    def height_m(self, y_foot: float, pix_h_px: float) -> Optional[float]:
        """Odamning haqiqiy bo'yi, metr.

        Nisbat emas, metr: diplomda "nisbat 0.73" dan ko'ra "1.24 m" tushunarli.
        """
        e = self.expected_px(y_foot)
        if e <= 1e-6 or pix_h_px <= 0.0:
            return None
        return ADULT_M * pix_h_px / e

    # ───────────────────────── yer koordinatasi ─────────────────────────
    def ground_xy(self, u_px: float, v_px: float) -> Optional[Tuple[float, float]]:
        """Piksel -> (yon siljish X m, chuqurlik R m). Kamera nadiri — boshi."""
        dv = (v_px / float(self.frame_h) - self.horizon_y)
        if dv < MIN_V_GAP:
            return None             # ufqqa juda yaqin: masofa cheksizga ketadi
        dv_px = dv * self.frame_h
        R = self.f_px * self.cam_height_m / dv_px
        X = (u_px - self.frame_w / 2.0) * self.cam_height_m / dv_px
        return X, R

    def distance_m(self, u1: float, v1: float,
                   u2: float, v2: float) -> Optional[Tuple[float, float]]:
        """Yer bo'ylab masofa. Qaytaradi (metr, chuqurlik_ulushi).

        `chuqurlik_ulushi` — natijaning qanchasi f taxminiga tayanadi:
        0.0 = butunlay yon harakat (kalibrlashsiz aniq),
        1.0 = butunlay kameraga qarab harakat (f muhim).
        """
        p1 = self.ground_xy(u1, v1)
        p2 = self.ground_xy(u2, v2)
        if p1 is None or p2 is None:
            return None
        dx, dr = p2[0] - p1[0], p2[1] - p1[1]
        d = math.hypot(dx, dr)
        if d <= 0.0:
            return 0.0, 0.0
        return d, abs(dr) / (abs(dx) + abs(dr))

    def path_m(self, pts: Sequence[Tuple[float, float]]) -> Optional[Tuple[float, float]]:
        """Siniq chiziq bo'ylab umumiy yo'l. (metr, chuqurlik_ulushi)."""
        tot = dsum = xsum = 0.0
        prev = None
        for u, v in pts:
            cur = self.ground_xy(u, v)
            if cur is None:
                prev = None
                continue
            if prev is not None:
                dx, dr = cur[0] - prev[0], cur[1] - prev[1]
                tot += math.hypot(dx, dr)
                xsum += abs(dx)
                dsum += abs(dr)
            prev = cur
        if tot <= 0.0:
            return None
        return tot, (dsum / (xsum + dsum) if (xsum + dsum) > 0 else 0.0)


# ──────────────── f ni BITTA ma'lum masofadan topish ────────────────
def focal_from_known_distance(a: float, b: float, frame_w: int, frame_h: int,
                              u1: float, v1: float, u2: float, v2: float,
                              dist_m: float) -> Optional[float]:
    """Yerdagi ikki nuqta va ular orasidagi HAQIQIY masofadan f ni yechadi.

    Eng oson va eng aniq yo'l: foydalanuvchi kadrda yer ustidagi ikki
    nuqtani ko'rsatadi va orasidagi masofani aytadi (yo'l chizig'ining
    uzunligi, zebra kengligi, ustunlar orasi — ruletka bilan bir marta).

    Yechim yopiq ko'rinishda:
        ΔX  — f siz hisoblanadi
        ΔR  = f·Δρ
        D² = ΔX² + f²·Δρ²     ->     f = √((D² − ΔX²) / Δρ²)

    Shart: ikki nuqta har xil CHUQURLIKDA bo'lsin (kadrda har xil qatorda),
    aks holda Δρ = 0 va f qisqarib ketadi.
    """
    if a <= 1e-9 or dist_m <= 0.0 or frame_h <= 0:
        return None
    h_cam = ADULT_M / a
    v0_px = (-b / a) * frame_h
    uc = frame_w / 2.0
    dv1, dv2 = v1 - v0_px, v2 - v0_px
    gap = MIN_V_GAP * frame_h
    if dv1 <= gap or dv2 <= gap:
        return None
    dX = h_cam * ((u2 - uc) / dv2 - (u1 - uc) / dv1)
    drho = h_cam * (1.0 / dv2 - 1.0 / dv1)
    if abs(drho) < 1e-9:
        return None                 # bir xil chuqurlik -> f aniqlanmaydi
    qoldiq = dist_m * dist_m - dX * dX
    if qoldiq <= 0.0:
        return None                 # berilgan masofa yon siljishdan ham kichik
    f = math.sqrt(qoldiq) / abs(drho)
    if not (0.05 * frame_w < f < 50.0 * frame_w):
        return None
    return f


# ───────────────────── f ni treklardan topish ─────────────────────
# Nega kerak: yon siljish (X) fokus masofasini TALAB QILMAYDI, chuqurlik (R)
# esa to'g'ridan-to'g'ri f ga proporsional. Ya'ni f ni bilmasak, tiklangan
# sahna chuqurlik o'qi bo'ylab noma'lum koeffitsiyentga CHO'ZILGAN bo'ladi.
#
# Birinchi urinish — "piyoda bir tekis yuradi" sharti — ISHLAMADI, va nega
# ishlamasligi muhim: to'g'ri chiziqda bir tekis yurgan odamning yo'li
# chuqurlik o'qi cho'zilganda ham to'g'ri chiziq va bir tekis tezlik bo'lib
# qoladi. Ya'ni bitta trekdan f PRINTSIPIAL ravishda chiqmaydi. (Aniq
# yo'llarda tekshirildi: "yechilmadi". Shovqinli yo'llarda esa tasodifiy
# javob berib qo'yardi — bu yanada yomon.)
#
# ISHLAYDIGAN shart — POPULYATSIYA darajasida:
#
#     kamera KO'NDALANGIGA yurgan piyodaning tezligi f dan qat'iy nazar
#     to'g'ri chiqadi; kameraga QARAB yurganining tezligi esa f ga
#     proporsional xato bo'ladi. Lekin o'rtacha piyoda tezligi yurish
#     yo'nalishiga bog'liq emas.
#
# Demak f ni shunday tanlaymiz: o'lchangan tezlik trekning chuqurlik
# ulushiga BOG'LIQ BO'LMASIN. Buning uchun tezlikni chuqurlik ulushiga
# regressiya qilib, qiyaligini nolga keltiramiz. Qiyalik f bo'yicha monoton,
# shuning uchun oddiy ikkiga bo'lish usuli yetarli.
#
# Sharti: sahnada HAR XIL yo'nalishda yurgan piyodalar bo'lishi (ulush
# tarqoqligi). Hammasi bir yo'nalishda yursa — f chiqmaydi va shuni
# ochiq aytadi.

MIN_STEPS = 5                 # trekda shundan kam qadam bo'lsa ishlatilmaydi
SMOOTH_WIN = 5                # piksel yo'lni silliqlash oynasi
STRIDE = 2                    # qadam uzunligi (kadr)
MIN_TRACKS_FOR_FOCAL = 8      # populyatsiya shartiga shuncha trek kerak
MIN_SHARE_SPREAD = 0.25       # chuqurlik ulushlari shuncha tarqalsin
REF_FOV = 60.0                # ulushni hisoblash uchun qo'zg'almas havola


def _smooth(vals: List[float], win: int = SMOOTH_WIN) -> List[float]:
    """Markazlashgan siljuvchi o'rtacha — ramka titrashini kamaytiradi."""
    n = len(vals)
    if n < 3 or win < 2:
        return list(vals)
    yarim = win // 2
    out = []
    for i in range(n):
        lo, hi = max(0, i - yarim), min(n, i + yarim + 1)
        out.append(sum(vals[lo:hi]) / (hi - lo))
    return out


def _steps(a: float, b: float, frame_w: int, frame_h: int,
           pts: Sequence[Tuple[float, float, float]]
           ) -> Optional[Tuple[List[Tuple[float, float, float]], float]]:
    """Trekni (dX, dρ, dt) qadamlariga ajratadi.

    dX — yon siljish, metr (f ga BOG'LIQ EMAS).
    dρ — chuqurlik siljishining f siz qismi: ΔR = f·dρ.
    Qaytaradi (qadamlar, umumiy_vaqt).
    """
    if len(pts) < (MIN_STEPS + 1) * STRIDE:
        return None
    h_cam = ADULT_M / a
    v0_px = (-b / a) * frame_h
    uc = frame_w / 2.0
    ts = [p[0] for p in pts]
    us = _smooth([p[1] for p in pts])
    vs = _smooth([p[2] for p in pts])
    out = []
    for i in range(0, len(pts) - STRIDE, STRIDE):
        j = i + STRIDE
        dt = ts[j] - ts[i]
        dv1, dv2 = vs[i] - v0_px, vs[j] - v0_px
        gap = MIN_V_GAP * frame_h
        if dt <= 0 or dv1 <= gap or dv2 <= gap:
            continue
        out.append((h_cam * ((us[j] - uc) / dv2 - (us[i] - uc) / dv1),
                    h_cam * (1.0 / dv2 - 1.0 / dv1), dt))
    if len(out) < MIN_STEPS:
        return None
    return out, sum(s[2] for s in out)


def _speed_share(steps: Sequence[Tuple[float, float, float]], f: float,
                 total_t: float) -> Tuple[float, float]:
    """Berilgan f uchun (tezlik m/s, chuqurlik ulushi)."""
    yol = xs = rs = 0.0
    for dX, dr, _ in steps:
        dR = f * dr
        yol += math.hypot(dX, dR)
        xs += abs(dX)
        rs += abs(dR)
    return (yol / total_t if total_t > 0 else 0.0,
            rs / (xs + rs) if (xs + rs) > 0 else 0.0)


def _slope(pairs: Sequence[Tuple[float, float]]) -> Optional[float]:
    """Eng kichik kvadratlar qiyaligi: tezlik ~ ulush."""
    n = len(pairs)
    if n < 3:
        return None
    mx = sum(p[0] for p in pairs) / n
    my = sum(p[1] for p in pairs) / n
    sxx = sum((p[0] - mx) ** 2 for p in pairs)
    if sxx <= 1e-12:
        return None
    return sum((p[0] - mx) * (p[1] - my) for p in pairs) / sxx


def focal_from_tracks(a: float, b: float, frame_w: int, frame_h: int,
                      tracks: Sequence[Sequence[Tuple[float, float, float]]]
                      ) -> Optional[Tuple[float, float, int]]:
    """Fokus masofasini piyodalar populyatsiyasidan topadi.

    `tracks` — har biri [(ts, u_px, v_px), ...] (oyoq nuqtasi, piksel).
    Qaytaradi (f_px, mos fov_deg, ishlatilgan trek soni) yoki None.
    """
    if a <= 1e-9:
        return None
    tayyor = [r for r in (_steps(a, b, frame_w, frame_h, t) for t in tracks)
              if r is not None]
    if len(tayyor) < MIN_TRACKS_FOR_FOCAL:
        return None

    # Havola ulushi: qo'zg'almas f da hisoblanadi, shuning uchun qidiruv
    # davomida regressor o'zgarmaydi.
    f_ref = (frame_w / 2.0) / math.tan(math.radians(REF_FOV / 2.0))
    ulush = [_speed_share(st, f_ref, T)[1] for st, T in tayyor]
    if (max(ulush) - min(ulush)) < MIN_SHARE_SPREAD:
        return None                 # hamma bir yo'nalishda yurgan

    def qiyalik(f: float) -> Optional[float]:
        return _slope([(u, _speed_share(st, f, T)[0])
                       for u, (st, T) in zip(ulush, tayyor)])

    lo, hi = 0.15 * frame_w, 15.0 * frame_w
    q_lo, q_hi = qiyalik(lo), qiyalik(hi)
    if q_lo is None or q_hi is None or q_lo > 0.0 or q_hi < 0.0:
        return None                 # ildiz oraliqda yo'q
    for _ in range(50):
        mid = math.sqrt(lo * hi)    # log shkalada o'rta
        q = qiyalik(mid)
        if q is None:
            return None
        if q < 0.0:
            lo = mid
        else:
            hi = mid
        if hi / lo < 1.0005:
            break
    f = math.sqrt(lo * hi)
    fov = math.degrees(2.0 * math.atan((frame_w / 2.0) / f))
    return f, fov, len(tayyor)
