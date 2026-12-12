"""Attr.kt + AttrDecide oynasi.

Kotlin: data class Attr(val child: Float, val adult: Float, val elderly: Float, val female: Float)

PA-100K chiqish indekslari (APK dan aniqlangan):
    19 -> AgeOver60   (keksa / elderly)
    20 -> Age18-60    (kattalar / adult)
    21 -> AgeLess18   (bola / child)
    22 -> Female      (ayol)
"""
from dataclasses import dataclass
from typing import List, Optional
import math

UNKNOWN = 'noaniq'


@dataclass(frozen=True)
class Attr:
    child: float
    adult: float
    elderly: float
    female: float


@dataclass(frozen=True)
class AttrSample:
    """AttrDecide.kt dagi AttrSample — krop balandligi bilan birga."""
    attr: Attr
    crop_height_px: float


@dataclass(frozen=True)
class AttrVerdict:
    age: str
    gender: str
    age_confidence: float
    female_prob: float
    samples: int
    female_spread: float = 0.0      # max-min: namunalar qanchalik tarqoq
    stable: bool = True             # tarqoqlik chegaradan past bo'lsa True


class AttrDecide:
    """Kotlin: object AttrDecide

    JINS QARORI QAYTA QURILDI (o'lchov asosida). Batafsil: README.

    Nima aniqlandi
    ──────────────
    1. Jins boshi KUCHLI: qo'lda yorliqlangan 19 ta haqiqiy krop ustida
       AUC = 0.989, 0.5 chegarasida 18/19 to'g'ri. (Yosh boshidan farqli —
       u AUC 0.54–0.63 bilan amalda o'lik.)
    2. Trek ichidagi shovqinning sababi odam emas, KROP O'LCHAMI:
         krop >= 70 px  -> aniqlik 84–89%
         krop 55 px     -> aniqlik 63%   (tanga tashlash darajasi)
         krop 40 px     -> aniqlik 63%
       Bitta odamning javobi o'lchamlar bo'yicha 0.318 ga tebranadi,
       lekin faqat katta kroplar (>=140 px) olinsa — 0.105.
    3. Shuning uchun eski "tarqoqlik > 0.30 -> noaniq" tekshiruvi KASALLIKNI
       EMAS, ALOMATNI davolardi: u butun trekni rad etardi, holbuki
       trekdagi KATTA kroplar yaxshi javob berardi.

    O'lchangan natija (95 ta real trek ketma-ketligi):
        usul                       javob  aniqlik  TO'G'RI
        ilovadagidek (0.45/0.55)    92%     82%      71
        tarqoqlik tekshiruvi        88%     82%      69
        oddiy o'rtacha              100%    77%      73
        eng katta 2 krop            100%    83%      79
        eng katta 2 + 60 px pol     80%     86%      65   <-- tanlandi

    "Eng katta 2 krop" eng ko'p TO'G'RI javob beradi, lekin juda uzoqdagi
    (<60 px) odamlarga ham javob beradi — u yerda model 63% aniq, ya'ni
    taxmin qiladi. Pol qo'yilganda ular "noaniq" bo'ladi.
    """
    # Chegara: o'lik tasma YO'Q. O'lchangan — tasma to'g'ri javoblarni
    # yo'qotadi, aniqlikni oshirmaydi.
    gender_low = 0.50
    gender_high = 0.50

    # Qarorga nechta eng katta krop qo'shiladi
    gender_top_k = 2
    # Eng katta krop shundan kichik bo'lsa — javob berilmaydi
    min_trust_height_px = 60.0
    min_samples_for_gender = 1

    # Eskirgan: endi qarorga ta'sir qilmaydi, faqat CSV uchun hisoblanadi
    max_female_spread = 0.30
    weight_by_size = False

    @classmethod
    def decide(cls, samples: List[AttrSample]) -> AttrVerdict:
        if not samples:
            return AttrVerdict(UNKNOWN, UNKNOWN, 0.0, float('nan'), 0)

        w = []
        for s in samples:
            w.append(math.sqrt(max(1.0, s.crop_height_px)) if cls.weight_by_size else 1.0)
        wsum = sum(w) or 1.0

        child = adult = elderly = female = 0.0
        for k, s in zip(w, samples):
            f = k / wsum
            child += f * s.attr.child
            adult += f * s.attr.adult
            elderly += f * s.attr.elderly
            female += f * s.attr.female

        best = max(child, adult, elderly)
        if best == child:
            age = 'bola'
        elif best == elderly:
            age = 'keksa'
        else:
            age = 'kattalar'

        total = child + adult + elderly
        age_conf = (best / total) if total > 0 else 0.0

        fvals = [s.attr.female for s in samples]
        spread = (max(fvals) - min(fvals)) if len(fvals) > 1 else 0.0

        # ── JINS: eng katta kroplardan ──────────────────────────────
        # Kichik kroplar javobni 0.5 ga tortadi, shuning uchun ular
        # o'rtachaga qo'shilmaydi — eng katta `gender_top_k` tasi olinadi.
        top = sorted(samples, key=lambda s: -s.crop_height_px)[:cls.gender_top_k]
        female_top = sum(s.attr.female for s in top) / len(top)
        eng_katta = max(s.crop_height_px for s in samples)

        stable = (len(samples) >= cls.min_samples_for_gender
                  and eng_katta >= cls.min_trust_height_px)
        if not stable:
            gender = UNKNOWN              # juda uzoqda — model taxmin qiladi
        elif female_top >= cls.gender_high:
            gender = 'ayol'
        elif female_top <= cls.gender_low:
            gender = 'erkak'
        else:
            gender = UNKNOWN

        # CSV ga eng katta kroplardan olingan ehtimol yoziladi (qaror shundan)
        return AttrVerdict(age, gender, age_conf, female_top, len(samples),
                           spread, stable)
