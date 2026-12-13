"""Bo'y (stature) orqali yosh baholash — modelga bog'liq emas.

APK da YO'Q. O'lchov asosida qo'shildi: PA-100K ning yosh boshi amalda
ishlamaydi (tools/yosh-ajratish.py ga qarang — AUC 0.63, `bola` chiqishi
hech qachon 0.143 dan oshmadi). Shuning uchun yoshni tasvirdan emas,
SAHNA GEOMETRIYASIDAN olamiz.

Asos
────
Kamera qo'zg'almas, odamlar bitta tekis yer ustida yuradi. Shunday holatda
bo'yi H metr bo'lgan odamning kadrdagi piksel balandligi uning oyog'i turgan
nuqtaning kadr qatoriga (y) deyarli CHIZIQLI bog'liq:

    piksel_balandlik(y) ≈ a·y + b

Bu teshikli kamera (pinhole) uchun aniq natija. Demak, agar biz ko'p sonli
PIYODA kuzatib, shu chiziqni moslasak — o'rtacha kattalar bo'yi chiqadi.
Undan sezilarli past bo'lgan odam — bola.

    nisbat = piksel_balandlik / kutilgan_kattalar_balandligi(y)

1.70 m kattalarga nisbatan:
    1.20 m (≈7 yosh)  -> 0.71
    1.40 m (≈10 yosh) -> 0.82
    1.55 m (≈13 yosh) -> 0.91

Standart chegara 0.86 (≈1.46 m). U o'lchab tanlangan — pastga qarang.

MUHIM CHEKLOV: usul faqat KICHIK bolalarni topadi. 1.30 m dan past bo'lgan
bolalar 100% topiladi, 1.55 m (≈13 yosh) o'smir esa UMUMAN topilmaydi —
chunki u kattalar bilan bir xil bo'yda. Bu fizikaning cheklovi, kodning
kamchiligi emas.

Kalibrlash KERAK EMAS — chiziq kuzatilgan piyodalarning o'zidan moslanadi.
Buning sharti: piyodalarning ko'pchiligi kattalar bo'lishi (chorrahada
shunday). Agar olomonning yarmidan ko'pi bola bo'lsa, chiziq bolalarnikiga
moslanib qoladi va usul ishlamaydi — `fit_quality` shuni ko'rsatadi.

Mustahkamlik
────────────
Takroriy-median (Siegel) regressiyasi ishlatiladi: namunalarning ~50% i
chetdan chiqsa ham chiziq buzilmaydi. Oddiy eng kichik kvadratlar bir dona
noto'g'ri ramkadan ham chayqalib ketadi.

QIYALIKNI ANIQLASH (ikki usul)
──────────────────────────────
Chiziqning qiyaligi `ground.py` uchun juda muhim: kamera balandligi
h_kam = 1.70/a, va tezlik h_kam ga TO'G'RIDAN-TO'G'RI proporsional. Ya'ni
qiyalikdagi 5% xato tezlikda ham 5% xato.

Usul A (eski): har trekdan bitta vakil nuqta olinib, hammasiga bitta chiziq
moslanadi. Muammo — odamlarning bo'yi har xil (kattalarda σ ≈ 7 sm), shuning
uchun nuqtalar sochiladi va QIYALIK chayqaladi.

Usul B (asosiy): bitta odamning o'zi turli masofada ko'rinadi. Uning uchun
h = (H/h_kam)·(y − y₀), va H noma'lum bo'lsa ham ikki kuzatuvdan ufqni
yechib olish mumkin:

    y₀ = (y₁·h₂ − y₂·h₁) / (h₂ − h₁)

Ya'ni UFQ har bir odamdan ALOHIDA, uning bo'yini bilmasdan chiqadi — demak
bo'y tarqoqligi ufqqa umuman ta'sir qilmaydi. Keyin masshtab populyatsiyadan
olinadi (median kattalar bo'yi = 1.70 m).

O'lchandi (tools/boy-chiziq-olchov.py, h_kamera xatosi):
    piyoda   titrash   usul A    usul B
      25      1 px      3.1%      0.7%
      25      3 px      2.4%      0.8%
     100      1 px      2.8%      0.4%
     100      3 px      2.4%      0.5%
Shart: kuzatuvlar silliqlanishi (oyna 9) va trekda balandlik kamida 1.3
marta o'zgarishi. Faqat yon yurgan odamda balandlik o'zgarmaydi — bunday
sahnada usul B ishlamaydi va usul A ga qaytiladi.
"""
from dataclasses import dataclass
from statistics import median
from typing import Dict, List, Optional, Tuple

# 1.70 m kattalarga nisbatan chegaralar.
# 0.86 ni o'lchov tanladi (tools/boy-sinov.py, 30 ta sinov):
#   0.82 -> aniqlik 100.0%, to'liqlik 56%
#   0.86 -> aniqlik  99.4%, to'liqlik 71%   <-- tanlandi
#   0.94 -> aniqlik  87.3%, to'liqlik 94%   (kattalarni bola deb yuboradi)
CHILD_RATIO = 0.86          # ≈1.46 m va undan past -> bola
TALL_RATIO = 1.18           # bundan baland -> shubhali (ramka xato bo'lsa kerak)

# Chiziqni moslash uchun eng kam shartlar
MIN_TRACKS = 12             # shundan kam trek bo'lsa baho berilmaydi
MIN_Y_SPAN = 0.18           # oyoq nuqtalari kadr bo'yi bo'ylab shuncha tarqalsin
MAX_RESIDUAL = 0.22         # moslik sifati: o'rtacha nisbiy xato shundan kichik
MAX_CHILD_SHARE = 0.40      # shundan ko'pi "bola" chiqsa — kalibrlash shubhali
MAX_TALL_SHARE = 0.25       # shundan ko'pi "juda baland" chiqsa — ham shubhali
REFIT_MIN = 6               # bolalarni chiqarib qayta moslash uchun min nuqta

# Usul B (trek ichidan ufq) uchun
SMOOTH_WIN = 9              # kuzatuvlarni silliqlash oynasi (kadr)
MIN_H_RATIO = 1.30          # juftlikda balandlik shuncha marta farq qilsin
MIN_HORIZON_TRACKS = 3      # ufq uchun kamida shuncha trek
MIN_TRACK_OBS = 6           # trekda kamida shuncha kuzatuv


@dataclass(frozen=True)
class StatureVerdict:
    ratio: float            # kuzatilgan / kutilgan
    age: Optional[str]      # 'bola' | 'kattalar' | None (baho berib bo'lmaydi)
    reliable: bool
    reason: str = ''


class StaturePrior:
    """Kadr geometriyasidan kutilgan kattalar balandligini o'rganadi.

    Ishlatilishi:
        sp = StaturePrior()
        sp.observe(track_id, y_foot_norm, pix_h_norm)   # har kadrda
        ...
        sp.fit()
        v = sp.verdict(y_foot_norm, pix_h_norm)
    """

    def __init__(self, child_ratio: float = CHILD_RATIO,
                 min_tracks: int = MIN_TRACKS):
        self.child_ratio = child_ratio
        self.min_tracks = min_tracks
        # trek -> kuzatilgan (y, h) juftlari
        self._kuzatuv: Dict[int, List[Tuple[float, float]]] = {}
        self.a: Optional[float] = None
        self.b: Optional[float] = None
        self.fit_quality: float = float('nan')
        self.n_tracks: int = 0
        self.child_share: float = 0.0
        self.tall_share: float = 0.0
        self.suspect: bool = False      # kalibrlash noto'g'ri -> ishonmang
        self.suspect_reason: str = ''
        self.fit_method: str = ''       # 'trek-ichi' | 'siegel' | ''

    # ───────────────────────── yig'ish ─────────────────────────
    def observe(self, track_id: int, y_foot: float, pix_h: float,
                clipped: bool = False) -> None:
        """Bitta kuzatuv. Koordinatalar normallashgan (0..1).

        `clipped=True` — ramka kadr chetiga tegib turibdi, ya'ni balandlik
        kesilgan bo'lishi mumkin. Bunday kuzatuv chiziqni moslashda
        ISHLATILMAYDI.
        """
        if clipped or pix_h <= 0.0:
            return
        self._kuzatuv.setdefault(track_id, []).append((y_foot, pix_h))

    def forget(self, track_id: int) -> None:
        self._kuzatuv.pop(track_id, None)

    # ───────────────────────── moslash ─────────────────────────
    def _points(self) -> List[Tuple[float, float]]:
        """Har trekdan BITTA vakil nuqta — uzun treklar ovozni o'g'irlamasin."""
        pts = []
        for obs in self._kuzatuv.values():
            if len(obs) < 2:
                continue
            pts.append((median([o[0] for o in obs]),
                        median([o[1] for o in obs])))
        return pts

    @staticmethod
    def _siegel(pts: List[Tuple[float, float]]) -> Tuple[float, float]:
        """Takroriy-median regressiya: chetdan chiqqanlarga chidamli."""
        slopes = []
        for i, (xi, yi) in enumerate(pts):
            ind = [(yj - yi) / (xj - xi)
                   for j, (xj, yj) in enumerate(pts) if j != i and xj != xi]
            if ind:
                slopes.append(median(ind))
        if not slopes:
            return 0.0, median([p[1] for p in pts])
        a = median(slopes)
        b = median([y - a * x for x, y in pts])
        return a, b

    # ─────────────── usul B: ufq trek ICHIDAN ───────────────
    @staticmethod
    def _smooth(vals: List[float], win: int = SMOOTH_WIN) -> List[float]:
        """Markazlashgan siljuvchi o'rtacha. Ramka titrashi juftlik
        formulasida kuchayib ketadi, shuning uchun majburiy."""
        n = len(vals)
        if n < 3 or win < 2:
            return list(vals)
        k = win // 2
        out = []
        for i in range(n):
            lo, hi = max(0, i - k), min(n, i + k + 1)
            out.append(sum(vals[lo:hi]) / (hi - lo))
        return out

    @classmethod
    def _horizon_of(cls, obs: List[Tuple[float, float]]) -> Optional[float]:
        """Bitta trekdan ufq. Odamning bo'yini BILISH KERAK EMAS."""
        if len(obs) < MIN_TRACK_OBS:
            return None
        ys = cls._smooth([o[0] for o in obs])
        hs = cls._smooth([o[1] for o in obs])
        yechim = []
        n = len(ys)
        for i in range(n):
            for j in range(i + 1, n):
                h1, h2 = hs[i], hs[j]
                if h1 <= 0.0 or h2 <= 0.0:
                    continue
                if max(h1, h2) / min(h1, h2) < MIN_H_RATIO:
                    continue            # juda yaqin -> yechim beqaror
                d = h2 - h1
                if abs(d) < 1e-9:
                    continue
                yechim.append((ys[i] * h2 - ys[j] * h1) / d)
        return median(yechim) if len(yechim) >= 3 else None

    def _fit_within(self) -> Optional[Tuple[float, float]]:
        """Usul B: ufq trek ichidan, masshtab populyatsiyadan."""
        y0s = [u for u in (self._horizon_of(o) for o in self._kuzatuv.values())
               if u is not None]
        if len(y0s) < MIN_HORIZON_TRACKS:
            return None
        y0 = median(y0s)
        # Har trek uchun o'z masshtabi a_t = H_t / h_kam
        a_lar = []
        for obs in self._kuzatuv.values():
            if len(obs) < 2:
                continue
            ys = self._smooth([o[0] for o in obs])
            hs = self._smooth([o[1] for o in obs])
            v = [h / (y - y0) for y, h in zip(ys, hs)
                 if (y - y0) > 1e-6 and h > 0.0]
            if v:
                a_lar.append(median(v))
        if len(a_lar) < MIN_HORIZON_TRACKS:
            return None
        a = median(a_lar)
        # Bolalarni chiqarib tashlab masshtabni qayta olish: ular a_t ni
        # pastga tortadi. Ufqqa tegmaymiz — u bo'yga bog'liq emas.
        for _ in range(2):
            qolgan = [x for x in a_lar
                      if self.child_ratio < x / a <= TALL_RATIO]
            if len(qolgan) < max(MIN_HORIZON_TRACKS, len(a_lar) // 2):
                break
            a2 = median(qolgan)
            if abs(a2 - a) < 1e-9:
                break
            a = a2
        if a <= 1e-9:
            return None
        return a, -a * y0

    def fit(self) -> bool:
        """Chiziqni moslaydi. Yetarli ma'lumot bo'lmasa False qaytaradi."""
        pts = self._points()
        self.n_tracks = len(pts)
        self.a = self.b = None
        self.fit_quality = float('nan')
        if len(pts) < self.min_tracks:
            return False

        # Usul B birinchi (aniqroq), chiqmasa usul A ga qaytamiz.
        #
        # DIQQAT: MIN_Y_SPAN sharti faqat usul A ga tegishli. Usul A hamma
        # trekdan bittadan nuqta olib chiziq o'tkazadi, shuning uchun nuqtalar
        # kadr bo'yi tarqalishi SHART. Usul B esa qiyalikni har bir odamning
        # O'Z ichidan oladi — hamma piyoda bir xil o'rtacha masofada bo'lsa
        # ham ishlaydi, faqat ularning har biri yaqinlashib-uzoqlashsa bas.
        ichki = self._fit_within()
        if ichki is not None and not any(
                ichki[0] * x + ichki[1] <= 1e-6 for x, _ in pts):
            a, b = ichki
            self.fit_method = 'trek-ichi'
        else:
            ys = [p[0] for p in pts]
            if (max(ys) - min(ys)) < MIN_Y_SPAN:
                return False
            a, b = self._siegel(pts)
            self.fit_method = 'siegel'
            if any(a * x + b <= 1e-6 for x, _ in pts):
                return False

        # ── Takroriy tozalash ──────────────────────────────────────────
        # Birinchi moslashda BOLALAR ham qatnashadi va chiziqni pastga
        # tortadi. Natijada hamma nisbat yuqori chiqib, chegaradagi bolalar
        # qo'ldan boy beriladi (o'lchangan: chiziq 6% past, 1.45 m bola
        # 0.853 o'rniga 0.873 chiqdi va topilmadi).
        # Shuning uchun: moslash -> bolalarni chiqarib tashlash -> qayta
        # moslash. Bu kattalarning o'z chizig'iga yaqinlashtiradi.
        kattalar = pts
        for _ in range(3 if self.fit_method == 'siegel' else 0):
            qolgan = [(x, h) for x, h in kattalar
                      if self.child_ratio < h / (a * x + b) <= TALL_RATIO]
            # Qayta moslash uchun min_tracks shart emas — chiziq uchun 6 ta
            # nuqta yetadi. Lekin yarmidan ko'pi tushib qolsa to'xtaymiz.
            if len(qolgan) < max(REFIT_MIN, len(pts) // 2):
                break
            if len(qolgan) == len(kattalar):
                break
            a2, b2 = self._siegel(qolgan)
            if any(a2 * x + b2 <= 1e-6 for x, _ in pts):
                break
            a, b, kattalar = a2, b2, qolgan
        res = [abs(h - (a * x + b)) / (a * x + b) for x, h in pts]
        self.a, self.b = a, b
        self.fit_quality = median(res)

        # ── Kalibrlash ishonchliligi ──────────────────────────────────
        # Usul "ko'pchilik kattalar" degan taxminga tayanadi. Agar bu buzilsa,
        # chiziq noto'g'ri populyatsiyaga moslanadi. Buni IKKI tomonlama
        # tekshiramiz:
        #   past ulushi katta  -> chiziq kattalardan balandroqqa moslangan
        #   baland ulushi katta -> chiziq BOLALARGA moslangan (kattalar ko'p
        #                          bo'lmagan olomon), ya'ni "normal" deb
        #                          bolalar olingan. Birinchi qo'riqchi buni
        #                          ko'rmaydi — shuning uchun ikkinchisi kerak.
        nisbatlar = [h / (a * x + b) for x, h in pts]
        self.child_share = sum(1 for r in nisbatlar if r <= self.child_ratio) / len(pts)
        self.tall_share = sum(1 for r in nisbatlar if r > TALL_RATIO) / len(pts)
        if self.child_share > MAX_CHILD_SHARE:
            self.suspect, self.suspect_reason = True, (
                f'kuzatilganlarning {self.child_share:.0%} i chegaradan past')
        elif self.tall_share > MAX_TALL_SHARE:
            self.suspect, self.suspect_reason = True, (
                f'kuzatilganlarning {self.tall_share:.0%} i haddan baland — '
                'chiziq bolalarga moslangan bo‘lishi mumkin')
        else:
            self.suspect, self.suspect_reason = False, ''
        return self.fit_quality <= MAX_RESIDUAL and not self.suspect

    @property
    def ready(self) -> bool:
        return (self.a is not None and self.b is not None
                and self.fit_quality == self.fit_quality
                and self.fit_quality <= MAX_RESIDUAL
                and not self.suspect)

    def expected(self, y_foot: float) -> Optional[float]:
        if self.a is None or self.b is None:
            return None
        v = self.a * y_foot + self.b
        return v if v > 1e-6 else None

    # ───────────────────────── baho ─────────────────────────
    def verdict(self, y_foot: float, pix_h: float) -> StatureVerdict:
        if not self.ready:
            sabab = (self.suspect_reason if self.suspect else
                     f'chiziq moslanmadi (treklar={self.n_tracks})')
            return StatureVerdict(float('nan'), None, False, sabab)
        exp = self.expected(y_foot)
        if exp is None:
            return StatureVerdict(float('nan'), None, False, 'kutilgan balandlik musbat emas')
        r = pix_h / exp
        if r > TALL_RATIO:
            return StatureVerdict(r, None, False, 'juda baland — ramka xato bo‘lsa kerak')
        if r <= self.child_ratio:
            return StatureVerdict(r, 'bola', True, '')
        return StatureVerdict(r, 'kattalar', True, '')

    # Trek bo'yicha: barcha kuzatuvlarining medianini ishlatadi (barqarorroq)
    def verdict_for(self, track_id: int) -> StatureVerdict:
        obs = self._kuzatuv.get(track_id)
        if not obs:
            return StatureVerdict(float('nan'), None, False, 'kuzatuv yo‘q')
        return self.verdict(median([o[0] for o in obs]),
                            median([o[1] for o in obs]))
