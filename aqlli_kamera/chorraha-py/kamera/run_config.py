"""RunConfig.kt oynasi.

Kotlin: data class RunConfig(site, intervalMin, fps, conf, mode, recordVideo,
                             crosswalkLenM, speedDistM, meta)

`tile_grid` — yangi maydon (APK da yo'q). Qarang: PATCHLAR.md 1-bo'lim.
"""
from dataclasses import dataclass, field
from typing import Dict, Optional

MODE_BOTH = 0
MODE_PED = 1
MODE_VEH = 2

MODE_NAMES = {MODE_BOTH: 'piyoda va transport',
              MODE_PED: 'faqat piyoda',
              MODE_VEH: 'faqat transport'}


@dataclass
class RunConfig:
    site: str = ''
    interval_min: int = 15
    fps: int = 10                       # tahlil kadr tezligi
    conf: float = 0.35
    mode: int = MODE_BOTH
    record_video: bool = False
    crosswalk_len_m: Optional[float] = None    # piyoda tezligi uchun
    speed_dist_m: Optional[float] = None       # transport tezligi uchun (chiziqlar orasi)
    meta: Dict[str, str] = field(default_factory=dict)
    # ── kuchaytirish ──
    tile_grid: int = 1                  # 1 = o'chiq, 2 = 2x2 (tavsiya)

    @property
    def mode_name(self) -> str:
        return MODE_NAMES.get(self.mode, '?')
