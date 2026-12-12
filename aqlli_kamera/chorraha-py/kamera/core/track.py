"""Track.kt oynasi.

Kotlin: class Track(val id: Int, var box: Box, cls: Int, var lastFrame: Int)

Hamma mantiq APK dan dekompilyatsiya qilingan koddan aynan ko'chirildi.
"""
from typing import Dict, Optional
from .box import Box, Pt


class Track:
    def __init__(self, tid: int, box: Box, cls: int, frame: int):
        self.id = tid
        self.box = box
        self.vx = 0.0
        self.vy = 0.0
        self.hits = 1
        self.last_frame = frame
        self.person_votes = 0
        self.rider_votes = 0
        self.class_votes: Dict[int, int] = {cls: 1}
        # Kotlin'da YO'Q — faqat kuchaytirilgan trackerda ishlatiladi (Matcher.kt)
        self.appearance: Optional[object] = None

    # Kotlin: val cls: Int get() = classVotes.maxBy { it.value }.key
    #
    # DIQQAT: ovozlar TENG bo'lsa, Kotlin HashMap va Python dict har xil
    # javob berishi mumkin (iteratsiya tartibi har xil). Shuning uchun bu
    # yerda tenglik ataylab hal qilinadi: eng kichik sinf raqami yutadi.
    # Kotlin tomonida ham shunday qiling:
    #     classVotes.entries.sortedWith(compareByDescending<Map.Entry<Int,Int>>
    #         { it.value }.thenBy { it.key }).first().key
    @property
    def cls(self) -> int:
        return min(self.class_votes.items(), key=lambda kv: (-kv[1], kv[0]))[0]

    # Kotlin: val isPerson: Boolean get() = cls == 0
    @property
    def is_person(self) -> bool:
        return self.cls == 0

    # Kotlin: val isRider get() = isPerson && personVotes > 0 && riderVotes * 2 > personVotes
    @property
    def is_rider(self) -> bool:
        if not self.is_person:
            return False
        return self.person_votes > 0 and self.rider_votes * 2 > self.person_votes

    # Kotlin: fun getFoot(): Pt = Pt(box.cx, box.y2)
    @property
    def foot(self) -> Pt:
        return Pt(self.box.cx, self.box.y2)

    # Kotlin: fun predicted(frame: Int): Box = box.shift(vx * dt, vy * dt)
    def predicted(self, frame: int) -> Box:
        dt = float(frame - self.last_frame)
        return self.box.shift(self.vx * dt, self.vy * dt)

    # Kotlin: Tracker.update() ichidagi yangilash bloki
    def observe(self, box: Box, cls: int, frame: int) -> None:
        dt = float(max(1, frame - self.last_frame))
        # vx = vx*0.6 + dx*0.4   (APK: 1058642330 = 0.6f, 1053609165 = 0.4f)
        self.vx = self.vx * 0.6 + ((box.cx - self.box.cx) / dt) * 0.4
        # DIQQAT: vy oyoq nuqtasi (y2) bo'yicha hisoblanadi, markaz emas
        self.vy = self.vy * 0.6 + ((box.y2 - self.box.y2) / dt) * 0.4
        self.box = box
        self.last_frame = frame
        self.hits += 1
        self.class_votes[cls] = self.class_votes.get(cls, 0) + 1

    def __repr__(self) -> str:
        return (f"Track(#{self.id} cls={self.cls} hits={self.hits} "
                f"h={self.box.h:.0f} frame={self.last_frame})")
