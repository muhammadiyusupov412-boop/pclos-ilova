"""SiteSetup.kt oynasi — chorraha geometriyasi va sanash chiziqlari.

Kotlin: class SiteSetup { fun countLines(): List<CountLine>; fun study(cfg): StudySetup? }

Chiziqlar NORMALLASHGAN koordinatada (0..1) saqlanadi, shuning uchun kadr
o'lchamiga bog'liq emas — ilovada ham shunday.
"""
from dataclasses import dataclass, field
from typing import List, Optional

from .core.box import Pt
from .core.line_counter import CountLine, MODE_BOTH, MODE_PED, MODE_VEH


@dataclass
class StudySetup:
    """StudySetup.kt — tezlik va konflikt tahlili uchun kerakli o'lchamlar."""
    crosswalk_len_m: Optional[float] = None
    speed_dist_m: Optional[float] = None
    ped_line: Optional[str] = None
    veh_line: Optional[str] = None


@dataclass
class SiteSetup:
    lines: List[CountLine] = field(default_factory=list)
    control_type: str = 'svetoforli'
    lanes: int = 4
    weather: str = 'quyoshli'
    lighting: str = 'kunduzi'
    note: str = ''

    @staticmethod
    def default() -> 'SiteSetup':
        """Ilovaning standart chiziqlari (emulyatorda tasdiqlangan):
           1-chiziq (piyoda)   : 0.10,0.60 -> 0.90,0.60   gorizontal
           2-chiziq (transport): 0.45,0.10 -> 0.45,0.90   vertikal
        """
        return SiteSetup(lines=[
            CountLine('1-chiziq (piyoda)', Pt(0.10, 0.60), Pt(0.90, 0.60), MODE_PED),
            CountLine('2-chiziq (transport)', Pt(0.45, 0.10), Pt(0.45, 0.90), MODE_VEH),
        ])

    # Kotlin: fun countLines(): List<CountLine>
    def count_lines(self) -> List[CountLine]:
        return list(self.lines)

    # Kotlin: fun study(cfg: RunConfig): StudySetup?
    def study(self, cfg) -> Optional[StudySetup]:
        if cfg.crosswalk_len_m is None and cfg.speed_dist_m is None:
            return None
        ped = next((l.name for l in self.lines if l.mode == MODE_PED), None)
        veh = next((l.name for l in self.lines if l.mode == MODE_VEH), None)
        return StudySetup(cfg.crosswalk_len_m, cfg.speed_dist_m, ped, veh)
