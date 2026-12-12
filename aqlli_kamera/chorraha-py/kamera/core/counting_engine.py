"""CountingEngine.kt oynasi.

Kotlin: class CountingEngine(lines, log, attrSamples = 5, minCropHeightPx = 72f?,
                             maxAttrPerFrame = 2, maxAge = 30, study: StudySetup?)

APK dan aniqlangan standart qiymatlar (defaults-mask = 28 dan):
    attrSamples      = 5
    minCropHeightPx  = 60.0f
    maxAttrPerFrame  = 2
Atribut namunasi olish sharti:
    samples < 5  AND  box.h >= 60  AND  (frame - lastSampleFrame) >= 3
"""
from dataclasses import replace
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from .attr import Attr, AttrSample, AttrDecide, AttrVerdict, UNKNOWN
from .box import Pt
from .count_event import CountEvent
from .detection import Detection
from .line_counter import CountLine, LineCounter
from .session_log import SessionLog
from .stature import StaturePrior
from .track import Track
from .tracker import Tracker
from . import coco

ATTR_SAMPLES = 5
MIN_CROP_HEIGHT_PX = 60.0
MAX_ATTR_PER_FRAME = 2
SAMPLE_EVERY_FRAMES = 3

# attrSource imzosi: (track_id, box) -> Attr | None
AttrSource = Callable[[int, 'object'], Optional[Attr]]


class CountingEngine:
    def __init__(self, lines: Sequence[CountLine], log: SessionLog,
                 attr_samples: int = ATTR_SAMPLES,
                 min_crop_height_px: float = MIN_CROP_HEIGHT_PX,
                 max_attr_per_frame: int = MAX_ATTR_PER_FRAME,
                 max_age: int = 30,
                 study=None,
                 tracker_mode: str = 'orig',
                 use_stature: bool = True,
                 keep_best_samples: bool = True,
                 use_ground: bool = True,
                 fov_deg: Optional[float] = None,
                 focal_px: Optional[float] = None):
        self.log = log
        self.attr_samples = attr_samples
        self.min_crop_height_px = min_crop_height_px
        self.max_attr_per_frame = max_attr_per_frame
        # True: 5 ta to'lgach ham kattaroq krop uchrasa almashtiriladi
        self.keep_best_samples = keep_best_samples
        self.tracker = Tracker(max_age_frames=max_age, mode=tracker_mode)
        self.counters = [LineCounter(l) for l in lines]
        self.lines = list(lines)

        self.attrs: Dict[int, List[AttrSample]] = {}
        self.last_sample_frame: Dict[int, int] = {}
        # (hodisa, trek_id, StudyMetrics yozuvi | None)
        self.pending: List[Tuple[CountEvent, int, object]] = []

        # Bo'y orqali yosh (APK da YO'Q) — PA-100K ning yosh boshi amalda
        # ishlamagani uchun qo'shildi. tools/yosh-ajratish.py ga qarang.
        self.stature = StaturePrior() if use_stature else None

        # Yer tekisligi (ground.py): masofa va tezlik metrda. Shuning uchun
        # StudyMetrics endi `study` BERILMASA ham ishga tushadi — ilovada u
        # qo'lda o'lchangan masofa bo'lmasa umuman ishlamay qolardi.
        self.use_ground = use_ground
        self.fov_deg = fov_deg
        self.focal_px = focal_px
        # (x1, y1, x2, y2, metr) — yerdagi ikki nuqta va haqiqiy masofa.
        # Berilsa, fokus masofasi shundan ANIQ yechiladi.
        self.known_distance = None
        self.frame_size = (0, 0)
        self.metrics = None
        if study is not None or use_ground:
            from .study_metrics import StudyMetrics
            self.metrics = StudyMetrics(study, log, use_ground=use_ground)

    # ─────────────────────── asosiy ───────────────────────
    def process(self, dets: Sequence[Detection], frame: int, width: int, height: int,
                ts: float, attr_source: Optional[AttrSource] = None,
                frame_img=None) -> None:
        """Kotlin: fun process(dets, frame, w, h, ts, attrSource)"""
        removed = self.tracker.update(dets, frame, frame_img)
        self.frame_size = (width, height)

        budget = self.max_attr_per_frame
        for t in self.tracker.tracks:
            if t.last_frame != frame or not self.tracker.confirmed(t):
                continue

            # ── atribut namunasi ──
            #
            # APK: 5 ta namuna olingach TO'XTAYDI. Odam kameraga yaqinlashib
            # kelayotgan bo'lsa, hammasi eng KICHIK kroplardan olinadi —
            # aynan model eng yomon ishlaydigan joydan. O'lchangan: 60->240 px
            # yo'lda "birinchi 5" 84%, "eng katta 5" 89% beradi.
            #
            # Shuning uchun: 5 ta to'lgach ham kuzatishda davom etamiz, lekin
            # modelni FAQAT hozirgi ramka saqlanganlarning eng kichigidan
            # kattaroq bo'lsa chaqiramiz — ya'ni qo'shimcha hisob deyarli yo'q,
            # faqat namunalar yaxshilanadi.
            if attr_source is not None and t.is_person and not t.is_rider and budget > 0:
                samples = self.attrs.setdefault(t.id, [])
                since = frame - self.last_sample_frame.get(t.id, -100)
                joy_bor = len(samples) < self.attr_samples
                yaxshiroq = (not joy_bor and self.keep_best_samples
                             and samples
                             and t.box.h > min(x.crop_height_px for x in samples))
                if ((joy_bor or yaxshiroq)
                        and t.box.h >= self.min_crop_height_px
                        and since >= SAMPLE_EVERY_FRAMES):
                    a = attr_source(t.id, t.box)
                    if a is not None:
                        if joy_bor:
                            samples.append(AttrSample(a, t.box.h))
                        else:
                            # eng kichigini almashtiramiz
                            k = min(range(len(samples)),
                                    key=lambda i: samples[i].crop_height_px)
                            samples[k] = AttrSample(a, t.box.h)
                    self.last_sample_frame[t.id] = frame
                    budget -= 1

            # ── bo'y kuzatuvi (geometriya uchun) ──
            if self.stature is not None and t.is_person and not t.is_rider:
                b = t.box
                # Kadr chetiga tegib turgan ramka kesilgan bo'lishi mumkin —
                # bunday o'lcham chiziqni moslashda ishlatilmaydi.
                clipped = (b.x1 <= 1.0 or b.y1 <= 1.0
                           or b.x2 >= width - 1.0 or b.y2 >= height - 1.0)
                self.stature.observe(t.id, b.y2 / float(height),
                                     b.h / float(height), clipped)

            # ── chiziqni kesish ──
            if t.is_rider:
                continue
            foot = t.foot
            fp = Pt(foot.x / float(width), foot.y / float(height))
            for c in self.counters:
                if not c.line.accepts(t.is_person):
                    continue
                cross = c.update(t.id, fp)
                if cross is None:
                    continue
                if not t.is_person:
                    self.log.add(CountEvent(ts, t.id, 'transport',
                                            coco.vehicle_name(t.cls), '', 1.0,
                                            cross.line, cross.direction))
                    if self.metrics is not None:
                        self.metrics.on_veh_crossed(t.id, ts, t.cls)
                else:
                    # Yosh/jins hali ma'lum emas — navbatga qo'yamiz.
                    # Lekin kutish/o'tish vaqti va tezlik HOZIR hisoblanishi
                    # kerak: trek o'chganda StudyMetrics holatni tozalaydi.
                    pc = (self.metrics.on_ped_crossed(t.id, ts)
                          if self.metrics is not None else None)
                    self.pending.append((CountEvent(ts, t.id, 'piyoda', UNKNOWN, UNKNOWN,
                                                    0.0, cross.line, cross.direction),
                                         t.id, pc))

        if self.metrics is not None:
            live = [t for t in self.tracker.tracks
                    if t.last_frame == frame and self.tracker.confirmed(t)]
            self.metrics.update(live, width, height, ts)

        removed_ids = {t.id for t in removed}
        self._finalize(removed_ids, force=False, have_attr=attr_source is not None)
        for tid in removed_ids:
            if self.metrics is not None:
                self.metrics.forget(tid)
            # DIQQAT: stature.forget() CHAQIRILMAYDI — chiziq sessiya oxirida
            # hamma trek bo'yicha moslanadi, shuning uchun ma'lumot saqlanadi.
            for c in self.counters:
                c.forget(tid)
            self.last_sample_frame.pop(tid, None)

    # Kotlin: private fun finalize(ids: Set<Int>, force: Boolean, haveAttr: Boolean)
    def _finalize(self, ids: Set[int], force: bool, have_attr: bool) -> None:
        keep: List[Tuple[CountEvent, int, object]] = []
        for ev, tid, pc in self.pending:
            n = len(self.attrs.get(tid, []))
            # keep_best_samples yoqilganda namunalar trek tugaguncha
            # yaxshilanib boradi, shuning uchun 5 ta to'lishi yetarli emas —
            # trek o'chishini yoki sessiya oxirini kutamiz.
            ready = (force or (tid in ids) or (not have_attr)
                     or (n >= self.attr_samples and not self.keep_best_samples))
            if not ready:
                keep.append((ev, tid, pc))
                continue
            v = AttrDecide.decide(self.attrs.get(tid, []))
            self.log.add(ev.with_verdict(v.age, v.gender, v.age_confidence, v.female_prob))
            if pc is not None:
                pc.age, pc.gender = v.age, v.gender
        self.pending = keep
        for tid in ids:
            self.attrs.pop(tid, None)

    # Kotlin: fun flush()
    def flush(self) -> None:
        self._finalize(set(), force=True, have_attr=True)
        self._apply_stature()
        self._apply_ground()

    def _apply_ground(self) -> int:
        """Bo'y chizig'idan yer tekisligini qurib, masofa/tezlikni metrga
        o'tkazadi va hodisalarga bo'y (m) va tezlik (m/s) ni yozadi.

        Nega oxirida: chiziq (a, b) faqat hamma piyoda ko'rilgandan keyin
        tayyor bo'ladi, tezlik esa aynan o'sha chiziqqa tayanadi.
        """
        m = self.metrics
        w, h = self.frame_size
        if m is None or not self.use_ground or self.stature is None or w <= 0:
            return 0
        if self.stature.a is None or not self.stature.ready:
            m.ground_note = (self.stature.suspect_reason or
                             f"bo'y chizig'i moslanmadi "
                             f"(treklar={self.stature.n_tracks})")
            return 0
        f_px = self.focal_px
        if f_px is None and self.known_distance is not None:
            from .ground import focal_from_known_distance
            x1, y1, x2, y2, d = self.known_distance
            f_px = focal_from_known_distance(self.stature.a, self.stature.b,
                                             w, h, x1, y1, x2, y2, d)
            if f_px is None:
                m.ground_note = ("berilgan masofadan fokus yechilmadi "
                                 "(nuqtalar bir xil chuqurlikdami?)")
        gp = m.build_ground(self.stature.a, self.stature.b, w, h,
                            fov_deg=self.fov_deg, f_px=f_px)
        if gp is None:
            return 0
        n = m.finalize_ground()
        # hodisalarga bo'y (m) va tezlik (m/s)
        boy = {c.track_id: c.height_m for c in m.crossings if c.height_m}
        tez = {c.track_id: (c.free_speed_ms or c.speed_ms) for c in m.crossings}
        for i, e in enumerate(self.log.events):
            if e.obj != 'piyoda':
                continue
            b_ = boy.get(e.track_id)
            t_ = tez.get(e.track_id)
            if b_ is None and t_ is None:
                continue
            self.log.events[i] = replace(
                e, height_m=(b_ if b_ is not None else e.height_m),
                speed_ms=(t_ if t_ is not None else e.speed_ms))
        return n

    def _apply_stature(self) -> int:
        """Sessiya oxirida bo'y chizig'ini moslab, yoshni qayta ko'rib chiqadi.

        Nega oxirida: chiziq qancha ko'p piyoda ko'rsa shuncha aniq bo'ladi.
        Birinchi piyoda kesib o'tganda hali 2 ta namuna bor — unga qarab
        qaror qilib bo'lmaydi.

        Faqat BOLA yo'nalishida ustidan yoziladi: model hech qachon "bola"
        demaydi (o'lchangan), geometriya esa bolani 99% aniqlik bilan topadi.
        Geometriya "keksa" ni UMUMAN ayta olmaydi.
        """
        if self.stature is None or not self.stature.fit():
            return 0
        n = 0
        for i, e in enumerate(self.log.events):
            if e.obj != 'piyoda':
                continue
            v = self.stature.verdict_for(e.track_id)
            if not v.reliable:
                continue
            if v.age == 'bola' and e.category != 'bola':
                self.log.events[i] = e.with_stature('bola', round(v.ratio, 3))
                n += 1
            else:
                # Nisbatni baribir yozamiz — tekshirish uchun kerak
                self.log.events[i] = replace(e, stature_ratio=round(v.ratio, 3))
        return n

    # Kotlin: fun attrResult(id: Int): Pair<String, String>?
    def attr_result(self, track_id: int) -> Optional[Tuple[str, str]]:
        s = self.attrs.get(track_id)
        if not s:
            return None
        v = AttrDecide.decide(s)
        return (v.age, v.gender)
