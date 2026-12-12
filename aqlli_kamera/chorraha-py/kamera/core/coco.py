"""Coco.kt oynasi — kuzatiladigan COCO sinflari.

Kotlin: object Coco { val VEHICLES = setOf(1,2,3,5,7); val TRACKED = VEHICLES + 0 }
APK dan aniqlangan: 0=odam, 1=velosiped, 2=avtomobil, 3=mototsikl, 5=avtobus, 7=yuk mashina
"""

PERSON = 0
VEHICLES = frozenset({1, 2, 3, 5, 7})
TRACKED = frozenset(VEHICLES | {PERSON})

_VEHICLE_NAMES = {
    1: 'velosiped',
    2: 'yengil',
    3: 'mototsikl',
    5: 'avtobus',
    7: 'yuk',
}

# keltirilgan birlik (PCU) koeffitsiyentlari — transport muhandisligi standarti
_PCU = {1: 0.2, 2: 1.0, 3: 0.3, 5: 2.0, 7: 2.0}


def vehicle_name(cls: int) -> str:
    """Kotlin: fun vehicleName(cls: Int): String"""
    return _VEHICLE_NAMES.get(cls, 'boshqa')


def pcu(cls: int) -> float:
    return _PCU.get(cls, 1.0)
