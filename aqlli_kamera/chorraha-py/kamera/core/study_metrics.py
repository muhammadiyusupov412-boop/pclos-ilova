"""StudyMetrics.kt — QISMAN oyna.

⚠ DIQQAT: bu modul APK dan TO'LIQ ko'chirilmadi. U ilovadagi eng katta modul
(1623 dalvik buyrug'i) va uning kutish zonasi / konflikt mantiqining hamma
tafsiloti dekompilyatsiyadan aniq o'qilmadi.

Aniq ma'lum bo'lgan narsalar (CSV sarlavhalaridan va qisman koddan):
    piyoda_otish.csv    : vaqt,trek_id,yosh_guruhi,jins,kutish_s,otish_s,tezlik_m_s
    transport_tezlik.csv: vaqt,trek_id,turi,tezlik_km_soat
    konfliktlar.csv     : vaqt,piyoda_trek,transport_trek,transport_turi,PET_s,tartib,xavf
    xulosa.csv da       : kutish_85%, v85, PET<3s / <2s / <1s

Quyidagi mantiq SHU sarlavhalarga qarab qayta qurildi. Ilovaniki bilan bir xil
bo'lmasligi mumkin — raqamlarni ilova chiqargani bilan solishtirib tekshiring.

YAXSHILANISH (ground.py): endi masofa va tezlik HAQIQIY metrda hisoblanadi.
Ilovada ular `crosswalk_len_m` / `speed_dist_m` ga tayanardi — ikkisini ham
foydalanuvchi qo'lda o'lchab kiritishi kerak edi, kiritmasa butun modul
umuman ishga tushmasdi. Endi o'lchov bo'y kalibrlashidan avtomatik chiqadi:

    piksel yo'l saqlanadi -> sessiya oxirida yer tekisligi quriladi ->
    yo'l metrga o'tkaziladi -> tezlik m/s

Shuning uchun tezlik `finalize_ground()` da hisoblanadi, chiziq kesilgan
paytda emas: bo'y chizig'i faqat sessiya oxirida tayyor bo'ladi.
"""
import csv
import math
import os
from dataclasses import dataclass, field
from statistics import median
from datetime import datetime
from typing import Dict, List, Optional, Sequence

from .box import Pt
from .track import Track
from . import coco

# Piyoda "kutyapti" deb hisoblanadigan tezlik chegarasi (normallashgan birlik/kadr)
WAIT_SPEED_EPS = 0.0015
# PET xavf darajalari (soniya)
PET_HIGH, PET_MED, PET_LOW = 1.0, 2.0, 3.0

# Yer tekisligi bilan ishlaydigan chegaralar
CONFLICT_DIST_M = 3.0       # konflikt deb hisoblanadigan haqiqiy yaqinlik, m
STANDING_MS = 0.25          # shundan sekin qadam "turgan" deb olinadi, m/s
SLOW_WALKER_MS = 1.00       # HCM: sekin yuruvchi chegarasi, m/s
MAX_YOL_NAMUNA = 400_000    # piksel yo'llari uchun umumiy chegara
# Mantiqiy chegaralar (buzilgan trek natijani ifloslamasin)
MIN_PATH_M, MAX_SPEED_MS = 1.0, 4.0


@dataclass
class PedCrossing:
    ts: float
    track_id: int
    age: str = ''
    gender: str = ''
    wait_s: Optional[float] = None
    cross_s: Optional[float] = None
    speed_ms: Optional[float] = None
    # ── yer tekisligidan (ground.py) ──
    height_m: Optional[float] = None        # bo'y, metr
    free_speed_ms: Optional[float] = None   # faqat yurgan qadamlar bo'yicha
    path_m: Optional[float] = None          # bosib o'tgan yo'l, metr
    depth_share: Optional[float] = None     # natija f taxminiga qanchalik bog'liq
    slow: bool = False                      # < SLOW_WALKER_MS


@dataclass
class VehSpeed:
    ts: float
    track_id: int
    kind: str
    kmh: float


@dataclass
class Conflict:
    ts: float
    ped_id: int
    veh_id: int
    veh_kind: str
    pet_s: float
    order: str          # 'piyoda transportdan keyin' | 'transport piyodadan keyin'
    risk: str           # 'yuqori' | 'o'rta' | 'past'
    dist_m: Optional[float] = None   # haqiqiy yaqinlik, metr (ground.py)
    px: float = 0.0                  # piksel holatlar — keyin metrga o'tkazish uchun
    py: float = 0.0
    vx: float = 0.0
    vy: float = 0.0


class StudyMetrics:
    def __init__(self, study, log, use_ground: bool = True):
        self.study = study
        self.log = log
        # Yer tekisligi sessiya OXIRIDA quriladi (bo'y chizig'i shundagina
        # tayyor). Shuning uchun piksel yo'llari saqlab turiladi.
        self.use_ground = use_ground
        self.ground = None
        self._yol: Dict[int, List[Tuple[float, float, float, float]]] = {}
        self._namuna = 0
        self._odam: Dict[int, bool] = {}
        self.ground_note: str = ''

        self._first_seen: Dict[int, float] = {}
        self._enter_ts: Dict[int, float] = {}
        self._enter_pt: Dict[int, Pt] = {}
        self._last_pt: Dict[int, Pt] = {}
        self._last_ts: Dict[int, float] = {}
        self._still_since: Dict[int, float] = {}
        self._zone_ts: Dict[int, float] = {}        # oxirgi marta konflikt zonasida
        self._zone_kind: Dict[int, int] = {}

        self._veh_crossed: List[Tuple[float, int, int]] = []
        self.crossings: List[PedCrossing] = []
        self.veh_speeds: List[VehSpeed] = []
        self.conflicts: List[Conflict] = []
        self.waits: List[float] = []
        self.walk_speeds: List[float] = []
        self.free_speeds: List[float] = []
        self.heights: List[float] = []
        self.veh_kmh: List[float] = []

    # ─────────────────────── har kadrda ───────────────────────
    def update(self, tracks: Sequence[Track], width: int, height: int, ts: float) -> None:
        for t in tracks:
            foot = t.foot
            p = Pt(foot.x / float(width), foot.y / float(height))
            prev = self._last_pt.get(t.id)
            prev_ts = self._last_ts.get(t.id)
            self._first_seen.setdefault(t.id, ts)

            if prev is not None and prev_ts is not None and ts > prev_ts:
                step = math.hypot(p.x - prev.x, p.y - prev.y)
                if t.is_person:
                    if step < WAIT_SPEED_EPS:
                        self._still_since.setdefault(t.id, prev_ts)
                    else:
                        if t.id in self._still_since and t.id not in self._enter_ts:
                            # turib qolgan edi, endi yurdi -> o'tish boshlandi
                            self._enter_ts[t.id] = ts
                            self._enter_pt[t.id] = p
                            self.waits.append(ts - self._still_since.pop(t.id))
                        elif t.id not in self._enter_ts:
                            self._enter_ts[t.id] = ts
                            self._enter_pt[t.id] = p

            self._last_pt[t.id] = p
            self._last_ts[t.id] = ts

            # Yer tekisligi uchun PIKSEL yo'l (oyoq nuqtasi + ramka balandligi)
            if self.use_ground and self._namuna < MAX_YOL_NAMUNA:
                self._yol.setdefault(t.id, []).append(
                    (ts, foot.x, foot.y, t.box.h))
                self._odam[t.id] = t.is_person
                self._namuna += 1

        self._check_conflicts(tracks, width, height, ts)

    def _check_conflicts(self, tracks, width, height, ts) -> None:
        """PET: piyoda va transport AYNI nuqtadan ketma-ket o'tsa, orasidagi vaqt."""
        peds = [t for t in tracks if t.is_person and not t.is_rider]
        vehs = [t for t in tracks if not t.is_person]
        for pt_ in peds:
            pf = pt_.foot
            for vt in vehs:
                vf = vt.foot
                d_px = math.hypot(pf.x - vf.x, pf.y - vf.y)
                near = (vt.box.w + vt.box.h) * 0.5
                if d_px > near:
                    continue
                prev_v = self._zone_ts.get(vt.id)
                prev_p = self._zone_ts.get(pt_.id)
                self._zone_ts[pt_.id] = ts
                self._zone_ts[vt.id] = ts
                self._zone_kind[vt.id] = vt.cls
                pet = None
                order = ''
                if prev_v is not None and ts - prev_v > 0.3:
                    pet, order = ts - prev_v, 'piyoda transportdan keyin'
                elif prev_p is not None and ts - prev_p > 0.3:
                    pet, order = ts - prev_p, 'transport piyodadan keyin'
                if pet is not None and pet <= PET_LOW:
                    risk = ('yuqori' if pet < PET_HIGH else
                            "o'rta" if pet < PET_MED else 'past')
                    self.conflicts.append(Conflict(
                        ts, pt_.id, vt.id, coco.vehicle_name(vt.cls),
                        round(pet, 2), order, risk,
                        px=pf.x, py=pf.y, vx=vf.x, vy=vf.y))

    # ─────────────────────── chiziqni kesganda ───────────────────────
    def on_ped_crossed(self, track_id: int, ts: float,
                       age: str = '', gender: str = '') -> PedCrossing:
        """CountingEngine chiziq kesilganda chaqiradi.

        Kutish/o'tish vaqti va tezlik SHU paytda hisoblanishi kerak — keyinroq
        trek o'chib, forget() holatni tozalab yuboradi.
        """
        enter = self._enter_ts.get(track_id)
        cross_s = (ts - enter) if enter is not None else None
        speed = None
        # Ilovadagi yo'l: o'tish uzunligi QO'LDA berilgan bo'lsa. Yer tekisligi
        # ishlatilsa, tezlik finalize_ground() da aniqroq qayta hisoblanadi.
        if cross_s and cross_s > 0 and self.study is not None \
                and self.study.crosswalk_len_m:
            speed = self.study.crosswalk_len_m / cross_s
            self.walk_speeds.append(speed)
        wait = None
        if track_id in self._still_since:
            wait = ts - self._still_since[track_id]
        pc = PedCrossing(ts, track_id, age, gender,
                         round(wait, 2) if wait else None,
                         round(cross_s, 2) if cross_s else None,
                         round(speed, 2) if speed else None)
        self.crossings.append(pc)
        # Yosh/jins chiziq kesilganda hali ma'lum emas — CountingEngine
        # keyinroq (finalize paytida) shu obyektni to'ldiradi.
        return pc

    def on_veh_crossed(self, track_id: int, ts: float, cls: int) -> None:
        self._veh_crossed.append((ts, track_id, cls))
        enter = self._enter_ts.get(track_id) or self._first_seen.get(track_id)
        dist = self.study.speed_dist_m if self.study is not None else None
        if enter is None or ts <= enter or not dist:
            return          # yer tekisligi bo'lsa finalize_ground() hisoblaydi
        kmh = (dist / (ts - enter)) * 3.6
        if 1.0 < kmh < 200.0:
            self.veh_kmh.append(kmh)
            self.veh_speeds.append(VehSpeed(ts, track_id, coco.vehicle_name(cls), round(kmh, 1)))

    def forget(self, track_id: int) -> None:
        # DIQQAT: `_yol` TOZALANMAYDI — yer tekisligi sessiya oxirida
        # quriladi va o'shanda butun yo'l kerak bo'ladi.
        for d in (self._first_seen, self._enter_ts, self._enter_pt, self._last_pt,
                  self._last_ts, self._still_since, self._zone_ts, self._zone_kind):
            d.pop(track_id, None)

    # ─────────────── yer tekisligi: sessiya oxirida ───────────────
    def build_ground(self, a: float, b: float, width: int, height: int,
                     fov_deg: Optional[float] = None,
                     f_px: Optional[float] = None):
        """Bo'y chizig'idan yer tekisligini quradi.

        `f_px` berilsa — to'g'ridan-to'g'ri ishlatiladi (eng aniq yo'l).
        Aks holda piyodalar populyatsiyasidan yechiladi; u ham chiqmasa
        `fov_deg` taxminiga tushadi (standart 65°).
        """
        from .ground import GroundPlane, focal_from_tracks, DEFAULT_FOV_DEG

        if not self.use_ground:
            self.ground_note = "o'chirilgan (ilova rejimi)"
            return None
        fov = DEFAULT_FOV_DEG if fov_deg is None else fov_deg
        manba = 'berilgan'
        if f_px is None:
            treklar = [[(t, u, v) for t, u, v, _ in yol]
                       for tid, yol in self._yol.items()
                       if self._odam.get(tid) and len(yol) >= 12]
            r = focal_from_tracks(a, b, width, height, treklar)
            if r is not None:
                f_px, fov, n = r[0], r[1], r[2]
                manba = f'{n} piyodadan yechildi'
            else:
                manba = (f"yechilmadi -> {fov:.0f}° taxmini "
                         f"(chuqurlikdagi tezlik xato bo'lishi mumkin)")
        gp = GroundPlane.from_line(a, b, width, height, fov_deg=fov, f_px=f_px,
                                   f_source='treklar' if 'yechildi' in manba
                                   else 'fov')
        self.ground = gp
        if gp is None:
            self.ground_note = "bo'y chizig'i yaroqsiz"
        else:
            self.ground_note = (f"kamera {gp.cam_height_m:.1f} m, "
                                f"fov {gp.fov_h_deg:.0f}°, fokus: {manba}")
        return gp

    def _steps_m(self, yol):
        """[(dt, masofa_m, |dX|, |dR|)] — yer bo'ylab qadamlar."""
        gp = self.ground
        out = []
        oldin = None
        for ts, u, v, _ in yol:
            cur = gp.ground_xy(u, v)
            if cur is None:
                oldin = None
                continue
            if oldin is not None and ts > oldin[0]:
                dx, dr = cur[0] - oldin[1], cur[1] - oldin[2]
                out.append((ts - oldin[0], math.hypot(dx, dr), abs(dx), abs(dr)))
            oldin = (ts, cur[0], cur[1])
        return out

    def finalize_ground(self) -> int:
        """Saqlangan piksel yo'llarini metrga o'tkazib, tezlikni qayta
        hisoblaydi. Qaytaradi: nechta o'tish yangilandi."""
        gp = self.ground
        if gp is None:
            return 0
        n = 0
        self.walk_speeds = []
        self.free_speeds: List[float] = []
        self.heights: List[float] = []
        for pc in self.crossings:
            yol = self._yol.get(pc.track_id)
            if not yol or len(yol) < 3:
                continue
            # bo'y: butun trek bo'yicha median (eng barqaror)
            hs = [h for h in (gp.height_m(v / float(gp.frame_h), bh)
                              for _, _, v, bh in yol) if h]
            if hs:
                pc.height_m = round(median(hs), 2)
                self.heights.append(pc.height_m)
            qadam = self._steps_m(yol)
            if not qadam:
                continue
            yo_l = sum(q[1] for q in qadam)
            vaqt = sum(q[0] for q in qadam)
            xs = sum(q[2] for q in qadam)
            rs = sum(q[3] for q in qadam)
            if vaqt <= 0 or yo_l < MIN_PATH_M:
                continue
            tez = yo_l / vaqt
            if not (0.0 < tez < MAX_SPEED_MS):
                continue        # buzilgan trek — natijani ifloslamasin
            pc.path_m = round(yo_l, 1)
            pc.depth_share = round(rs / (xs + rs), 2) if (xs + rs) > 0 else 0.0
            pc.speed_ms = round(tez, 2)
            # erkin tezlik: faqat HARAKATDAGI qadamlar (turib kutgan payt
            # o'rtachani pastga tortmasin — HCM aynan yurish tezligini so'raydi)
            yurgan = [q[1] / q[0] for q in qadam if q[0] > 0
                      and q[1] / q[0] >= STANDING_MS]
            if yurgan:
                erkin = median(yurgan)
                if erkin < MAX_SPEED_MS:
                    pc.free_speed_ms = round(erkin, 2)
                    self.free_speeds.append(pc.free_speed_ms)
                    pc.slow = pc.free_speed_ms < SLOW_WALKER_MS
            self.walk_speeds.append(pc.speed_ms)
            n += 1

        # transport tezligi
        self.veh_kmh = []
        self.veh_speeds = []
        for ts, tid, cls in self._veh_crossed:
            yol = self._yol.get(tid)
            if not yol or len(yol) < 3:
                continue
            qadam = self._steps_m(yol)
            yo_l = sum(q[1] for q in qadam)
            vaqt = sum(q[0] for q in qadam)
            if vaqt <= 0 or yo_l < MIN_PATH_M:
                continue
            kmh = (yo_l / vaqt) * 3.6
            if 1.0 < kmh < 200.0:
                self.veh_kmh.append(kmh)
                self.veh_speeds.append(
                    VehSpeed(ts, tid, coco.vehicle_name(cls), round(kmh, 1)))

        # konfliktlar: piksel yaqinligi o'rniga HAQIQIY metr
        qoldi = []
        for c in self.conflicts:
            d = gp.distance_m(c.px, c.py, c.vx, c.vy)
            if d is None:
                qoldi.append(c)             # baho berib bo'lmadi — saqlaymiz
                continue
            c.dist_m = round(d[0], 1)
            if d[0] <= CONFLICT_DIST_M:
                qoldi.append(c)
        self.conflicts = qoldi
        return n

    # ─────────────────────── xulosa uchun ───────────────────────
    @staticmethod
    def percentile(values: Sequence[float], q: float) -> Optional[float]:
        if not values:
            return None
        s = sorted(values)
        k = (len(s) - 1) * q
        lo, hi = int(math.floor(k)), int(math.ceil(k))
        return s[lo] if lo == hi else s[lo] + (s[hi] - s[lo]) * (k - lo)

    def summary_fields(self) -> Dict[str, object]:
        def avg(v):
            return round(sum(v) / len(v), 2) if v else ''
        def pct(v, q):
            r = self.percentile(v, q)
            return round(r, 2) if r is not None else ''
        erkin = self.free_speeds or self.walk_speeds
        v15 = self.percentile(erkin, 0.15)
        out = {
            'kuzatilgan_otishlar_soni': len(self.crossings),
            'kutish_ortacha_s': avg(self.waits),
            'kutish_85%_s': pct(self.waits, 0.85),
            'kutish_maks_s': round(max(self.waits), 2) if self.waits else '',
            'otish_vaqti_ortacha_s': avg([c.cross_s for c in self.crossings if c.cross_s]),
            'piyoda_tezligi_ortacha_m_s': avg(self.walk_speeds),
            'piyoda_yurish_tezligi_ortacha_m_s': avg(self.free_speeds),
            'piyoda_tezligi_15%_m_s (HCM loyiha tezligi)': (
                round(v15, 2) if v15 is not None else ''),
            'sekin_yuruvchilar_ulushi (<1.0 m/s)': (
                f"{sum(1 for c in self.crossings if c.slow)/len(self.crossings):.0%}"
                if self.crossings else ''),
            'piyoda_boyi_ortacha_m': avg(self.heights),
            'transport_tezligi_ortacha_km_soat': avg(self.veh_kmh),
            'transport_tezligi_85%_km_soat (v85)': pct(self.veh_kmh, 0.85),
            'konfliktlar_PET<3s': sum(1 for c in self.conflicts if c.pet_s < 3.0),
            'konfliktlar_PET<2s': sum(1 for c in self.conflicts if c.pet_s < 2.0),
            'konfliktlar_PET<1s (yuqori xavf)': sum(1 for c in self.conflicts if c.pet_s < 1.0),
        }
        # HCM: svetofor piyoda fazasi = o'tish uzunligi / 15%-tezlik.
        # O'tish uzunligi yer tekisligidan chiqadi (eng uzun kuzatilgan yo'l).
        if v15 and v15 > 0:
            uzun = [c.path_m for c in self.crossings if c.path_m]
            w = self.percentile(uzun, 0.85) if uzun else None
            if w:
                out['otish_uzunligi_85%_m'] = round(w, 1)
                out['HCM_piyoda_fazasi_s (uzunlik/15%-tezlik)'] = round(w / v15, 1)
        if self.ground is not None:
            g = self.ground
            out['kamera_balandligi_m'] = round(g.cam_height_m, 1)
            out['kamera_fov_daraja'] = round(g.fov_h_deg, 1)
            out['kamera_fokus_manbasi'] = g.f_source
            d = [c.depth_share for c in self.crossings if c.depth_share is not None]
            if d:
                out['chuqurlik_ulushi_ortacha'] = round(sum(d) / len(d), 2)
        if self.ground_note:
            out['yer_tekisligi'] = self.ground_note
        return out

    # ─────────────────────── CSV yozish ───────────────────────
    # Sarlavhalar APK dagi satrlardan olingan (fayl boshidagi izohga qarang).
    CROSSINGS_HEADER = ['vaqt', 'trek_id', 'yosh_guruhi', 'jins',
                        'kutish_s', 'otish_s', 'tezlik_m_s',
                        # ── yangi (ground.py) ──
                        'boy_m', 'yurish_tezligi_m_s', 'yol_m',
                        'sekin', 'chuqurlik_ulushi']
    VEH_SPEED_HEADER = ['vaqt', 'trek_id', 'turi', 'tezlik_km_soat']
    CONFLICTS_HEADER = ['vaqt', 'piyoda_trek', 'transport_trek',
                        'transport_turi', 'PET_s', 'tartib', 'xavf',
                        'masofa_m']

    @staticmethod
    def _ts(t: float) -> str:
        return datetime.fromtimestamp(t).strftime('%Y-%m-%d %H:%M:%S')

    @staticmethod
    def _n(v) -> str:
        """None -> bo'sh katak (ilovadagidek)."""
        return '' if v is None else str(v)

    def write_csvs(self, out_dir: str) -> Dict[str, str]:
        """piyoda_otish.csv, transport_tezlik.csv, konfliktlar.csv.

        Ma'lumot bo'lmasa ham faqat sarlavha bilan yoziladi — boshqa
        yozuvchilar ham shunday qiladi.
        """
        def dump(name, header, rows):
            path = os.path.join(out_dir, name)
            with open(path, 'w', newline='', encoding='utf-8-sig') as f:
                w = csv.writer(f, lineterminator='\n')
                w.writerow(header)
                w.writerows(rows)
            return path

        return {
            'piyoda_otish.csv': dump(
                'piyoda_otish.csv', self.CROSSINGS_HEADER,
                [[self._ts(c.ts), c.track_id, c.age, c.gender,
                  self._n(c.wait_s), self._n(c.cross_s), self._n(c.speed_ms),
                  self._n(c.height_m), self._n(c.free_speed_ms),
                  self._n(c.path_m), ('ha' if c.slow else ''),
                  self._n(c.depth_share)]
                 for c in sorted(self.crossings, key=lambda c: c.ts)]),
            'transport_tezlik.csv': dump(
                'transport_tezlik.csv', self.VEH_SPEED_HEADER,
                [[self._ts(v.ts), v.track_id, v.kind, v.kmh]
                 for v in sorted(self.veh_speeds, key=lambda v: v.ts)]),
            'konfliktlar.csv': dump(
                'konfliktlar.csv', self.CONFLICTS_HEADER,
                [[self._ts(c.ts), c.ped_id, c.veh_id, c.veh_kind,
                  c.pet_s, c.order, c.risk, self._n(c.dist_m)]
                 for c in sorted(self.conflicts, key=lambda c: c.ts)]),
        }
