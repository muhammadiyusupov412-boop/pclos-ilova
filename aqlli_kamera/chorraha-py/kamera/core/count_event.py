"""CountEvent.kt oynasi.

Kotlin: data class CountEvent(
    val ts: Long, val trackId: Int, val obj: String, val category: String,
    val gender: String, val confidence: Float, val line: String, val direction: String)

Yangi maydonlar (APK da YO'Q):
    female_prob    — jinsning xom ehtimoli (PATCHLAR.md 2a)
    stature_ratio  — kuzatilgan bo'y / kutilgan kattalar bo'yi (stature.py)
    age_source     — yosh qayerdan: 'model' | 'geometriya' | ''
    height_m       — bo'y, METR (ground.py) — nisbatdan tushunarliroq
    speed_ms       — yurish tezligi, m/s (ground.py)
"""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class CountEvent:
    ts: float                 # epoch soniya
    track_id: int
    obj: str                  # 'piyoda' | 'transport'
    category: str             # yosh guruhi yoki transport turi
    gender: str
    confidence: float
    line: str
    direction: str            # 'A->B' | 'B->A'
    female_prob: float = float('nan')     # yangi
    stature_ratio: float = float('nan')   # yangi
    age_source: str = ''                  # yangi
    height_m: float = float('nan')        # yangi: bo'y, metr (ground.py)
    speed_ms: float = float('nan')        # yangi: yurish tezligi, m/s

    def with_verdict(self, category: str, gender: str, confidence: float,
                     female_prob: float) -> 'CountEvent':
        """Kotlin: CountEvent.copy(category = ..., gender = ..., confidence = ...)"""
        return replace(self, category=category, gender=gender,
                       confidence=confidence, female_prob=female_prob,
                       age_source='model' if category else '')

    def with_stature(self, category: str, ratio: float) -> 'CountEvent':
        """Geometriya yoshni aniqlaganda — modelnikining ustidan yozadi."""
        return replace(self, category=category, stature_ratio=ratio,
                       age_source='geometriya')
