"""Box.kt oynasi.

Kotlin: data class Box(val x1: Float, val y1: Float, val x2: Float, val y2: Float)
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Box:
    x1: float
    y1: float
    x2: float
    y2: float

    # Kotlin: val w get() = x2 - x1
    @property
    def w(self) -> float:
        return self.x2 - self.x1

    @property
    def h(self) -> float:
        return self.y2 - self.y1

    @property
    def cx(self) -> float:
        return (self.x1 + self.x2) / 2.0

    @property
    def cy(self) -> float:
        return (self.y1 + self.y2) / 2.0

    @property
    def area(self) -> float:
        return self.w * self.h

    # Kotlin: fun contains(px: Float, py: Float): Boolean
    def contains(self, px: float, py: float) -> bool:
        return self.x1 <= px <= self.x2 and self.y1 <= py <= self.y2

    # Kotlin: fun expand(k: Float): Box
    def expand(self, k: float) -> 'Box':
        return Box(self.x1 - self.w * k, self.y1 - self.h * k,
                   self.x2 + self.w * k, self.y2 + self.h * k)

    # Kotlin: fun shift(dx: Float, dy: Float): Box
    def shift(self, dx: float, dy: float) -> 'Box':
        return Box(self.x1 + dx, self.y1 + dy, self.x2 + dx, self.y2 + dy)

    # Kotlin: fun iou(o: Box): Float
    def iou(self, o: 'Box') -> float:
        ix = max(0.0, min(self.x2, o.x2) - max(self.x1, o.x1))
        iy = max(0.0, min(self.y2, o.y2) - max(self.y1, o.y1))
        inter = ix * iy
        u = self.area + o.area - inter
        return inter / u if u > 0 else 0.0


@dataclass(frozen=True)
class Pt:
    """Pt.kt oynasi."""
    x: float
    y: float
