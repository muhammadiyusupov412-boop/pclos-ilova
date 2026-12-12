"""Detection.kt oynasi.

Kotlin: data class Detection(val box: Box, val cls: Int, val score: Float)
"""
from dataclasses import dataclass
from .box import Box


@dataclass(frozen=True)
class Detection:
    box: Box
    cls: int
    score: float
