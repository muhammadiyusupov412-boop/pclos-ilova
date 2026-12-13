"""LineCounter.kt + CountLine oynasi.

Kotlin:
    data class CountLine(val name: String, val a: Pt, val b: Pt, val mode: Int)
    class LineCounter(val line: CountLine)

MUHIM (APK dan): har bir trek ID bir marta sanaladi (`counted` to'plami) va
KESMA kesishuvi tekshiriladi — cheksiz to'g'ri chiziq emas.
"""
from dataclasses import dataclass, field
from typing import Dict, Optional, Set
from .box import Pt

# CountLine.mode — qaysi obyektni sanaydi
MODE_BOTH = 0
MODE_PED = 1
MODE_VEH = 2


def _side(a: Pt, b: Pt, p: Pt) -> float:
    """Kotlin: private fun side(a, b, p) — p nuqtasi ab chizig'ining qaysi tomonida"""
    return (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x)


def segments_intersect(p1: Pt, p2: Pt, q1: Pt, q2: Pt) -> bool:
    """Kotlin: fun segmentsIntersect(p1, p2, q1, q2): Boolean"""
    d1 = _side(q1, q2, p1)
    d2 = _side(q1, q2, p2)
    d3 = _side(p1, p2, q1)
    d4 = _side(p1, p2, q2)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0))


@dataclass(frozen=True)
class CountLine:
    name: str
    a: Pt
    b: Pt
    mode: int = MODE_BOTH

    def accepts(self, is_person: bool) -> bool:
        """Kotlin: fun accepts(isPerson: Boolean): Boolean"""
        if self.mode == MODE_PED:
            return is_person
        if self.mode == MODE_VEH:
            return not is_person
        return True


@dataclass(frozen=True)
class Crossing:
    track_id: int
    line: str
    direction: str


class LineCounter:
    def __init__(self, line: CountLine):
        self.line = line
        self.last: Dict[int, Pt] = {}
        self.counted: Set[int] = set()

    def update(self, track_id: int, p: Pt) -> Optional[Crossing]:
        """Kotlin: fun update(id: Int, p: Pt): Crossing?"""
        prev = self.last.get(track_id)
        self.last[track_id] = p
        if prev is None or track_id in self.counted:
            return None
        if segments_intersect(prev, p, self.line.a, self.line.b):
            self.counted.add(track_id)
            direction = 'B->A' if _side(self.line.a, self.line.b, prev) <= 0 else 'A->B'
            return Crossing(track_id, self.line.name, direction)
        return None

    def forget(self, track_id: int) -> None:
        self.last.pop(track_id, None)

    def reset(self) -> None:
        self.last.clear()
        self.counted.clear()
