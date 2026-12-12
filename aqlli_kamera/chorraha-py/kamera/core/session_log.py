"""SessionLog.kt oynasi — hodisalar.csv va intervallar.csv.

CSV sarlavhalari APK dagi satrlardan aynan olingan (`strings classes.dex`),
va emulyatordagi haqiqiy ishga tushirish bilan tasdiqlangan.
"""
import csv
import os
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from .count_event import CountEvent
from . import coco

# APK dagi aniq sarlavha. `jins_ehtimol` — qo'shilgan yangi ustun (PATCHLAR.md 2a).
EVENTS_HEADER = ['vaqt', 'trek_id', 'obyekt', 'toifa', 'jins', 'ishonch',
                 'jins_ehtimol', 'boy_nisbat', 'boy_m', 'tezlik_m_s',
                 'yosh_manba', 'chiziq', 'yonalish']

INTERVALS_HEADER = [
    'interval_boshi', 'interval_oxiri', 'chiziq',
    'piyoda_bola', 'piyoda_kattalar', 'piyoda_keksa', 'piyoda_noaniq', 'piyoda_jami',
    'erkak', 'ayol', 'jinsi_noaniq',
    'bola_erkak', 'bola_ayol', 'kattalar_erkak', 'kattalar_ayol',
    'keksa_erkak', 'keksa_ayol',
    'bola_%', 'kattalar_%', 'keksa_%',
    'yengil', 'avtobus', 'yuk', 'mototsikl', 'velosiped',
    'transport_jami', 'keltirilgan_birlik',
    'soatlik_jadallik_avt', 'soatlik_jadallik_kb',
    'yengil_%', 'avtobus_%', 'yuk_%', 'mototsikl_%', 'velosiped_%',
]

_TS = '%Y-%m-%d %H:%M:%S'
_AGES = ['bola', 'kattalar', 'keksa']
_GENDERS = ['erkak', 'ayol']
_VEH = ['yengil', 'avtobus', 'yuk', 'mototsikl', 'velosiped']
_VEH_CLS = {'yengil': 2, 'avtobus': 5, 'yuk': 7, 'mototsikl': 3, 'velosiped': 1}


def _pct(part: int, total: int) -> float:
    return round(part / total * 100.0, 1) if total else 0.0


class SessionLog:
    """Kotlin: class SessionLog(val dir: File, val intervalMin: Int)"""

    def __init__(self, out_dir: str, interval_min: int = 15):
        self.dir = out_dir
        self.interval_min = interval_min
        self.events: List[CountEvent] = []
        os.makedirs(out_dir, exist_ok=True)

    # Kotlin: fun add(e: CountEvent)
    def add(self, e: CountEvent) -> None:
        self.events.append(e)

    # ─────────────────────── hodisalar.csv ───────────────────────
    def write_events(self) -> str:
        path = os.path.join(self.dir, 'hodisalar.csv')
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f, lineterminator='\n')
            w.writerow(EVENTS_HEADER)
            for e in sorted(self.events, key=lambda x: x.ts):
                fp = '' if e.female_prob != e.female_prob else f'{e.female_prob:.3f}'
                sr = ('' if e.stature_ratio != e.stature_ratio
                      else f'{e.stature_ratio:.3f}')
                bm = '' if e.height_m != e.height_m else f'{e.height_m:.2f}'
                sm = '' if e.speed_ms != e.speed_ms else f'{e.speed_ms:.2f}'
                w.writerow([datetime.fromtimestamp(e.ts).strftime(_TS), e.track_id,
                            e.obj, e.category, e.gender, f'{e.confidence:.2f}',
                            fp, sr, bm, sm, e.age_source, e.line, e.direction])
        return path

    # ─────────────────────── intervallar.csv ───────────────────────
    def write_intervals(self) -> str:
        path = os.path.join(self.dir, 'intervallar.csv')
        rows = self._interval_rows()
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f, lineterminator='\n')
            w.writerow(INTERVALS_HEADER)
            for r in rows:
                w.writerow(r)
        return path

    def _interval_rows(self) -> List[list]:
        if not self.events:
            return []
        step = timedelta(minutes=self.interval_min)
        t0 = datetime.fromtimestamp(min(e.ts for e in self.events))
        t0 = t0.replace(minute=(t0.minute // self.interval_min) * self.interval_min,
                        second=0, microsecond=0)
        t_end = datetime.fromtimestamp(max(e.ts for e in self.events))

        lines = sorted({e.line for e in self.events})
        rows = []
        cur = t0
        while cur <= t_end:
            nxt = cur + step
            for line in lines:
                sel = [e for e in self.events
                       if e.line == line and cur <= datetime.fromtimestamp(e.ts) < nxt]
                if not sel:
                    continue
                rows.append(self._one_row(cur, nxt, line, sel))
            cur = nxt
        return rows

    def _one_row(self, start: datetime, end: datetime, line: str,
                 sel: List[CountEvent]) -> list:
        ped = [e for e in sel if e.obj == 'piyoda']
        veh = [e for e in sel if e.obj != 'piyoda']

        age_n = {a: sum(1 for e in ped if e.category == a) for a in _AGES}
        age_unknown = sum(1 for e in ped if e.category not in _AGES)
        g_n = {g: sum(1 for e in ped if e.gender == g) for g in _GENDERS}
        g_unknown = sum(1 for e in ped if e.gender not in _GENDERS)
        cross = {(a, g): sum(1 for e in ped if e.category == a and e.gender == g)
                 for a in _AGES for g in _GENDERS}

        v_n = {v: sum(1 for e in veh if e.category == v) for v in _VEH}
        v_total = len(veh)
        pcu_total = round(sum(coco.pcu(_VEH_CLS[v]) * n for v, n in v_n.items()), 2)

        hours = self.interval_min / 60.0
        flow_v = round(v_total / hours) if hours else 0
        flow_pcu = round(pcu_total / hours) if hours else 0

        return [
            start.strftime(_TS), end.strftime(_TS), line,
            age_n['bola'], age_n['kattalar'], age_n['keksa'], age_unknown, len(ped),
            g_n['erkak'], g_n['ayol'], g_unknown,
            cross[('bola', 'erkak')], cross[('bola', 'ayol')],
            cross[('kattalar', 'erkak')], cross[('kattalar', 'ayol')],
            cross[('keksa', 'erkak')], cross[('keksa', 'ayol')],
            _pct(age_n['bola'], len(ped)), _pct(age_n['kattalar'], len(ped)),
            _pct(age_n['keksa'], len(ped)),
            v_n['yengil'], v_n['avtobus'], v_n['yuk'], v_n['mototsikl'], v_n['velosiped'],
            v_total, pcu_total, flow_v, flow_pcu,
            _pct(v_n['yengil'], v_total), _pct(v_n['avtobus'], v_total),
            _pct(v_n['yuk'], v_total), _pct(v_n['mototsikl'], v_total),
            _pct(v_n['velosiped'], v_total),
        ]

    # Kotlin: fun peak15(): Int — HCM eng yuqori 15 daqiqalik oqim
    def peak_ped_15(self) -> int:
        return self._peak(15, 'piyoda')

    def peak_veh_15(self) -> int:
        return self._peak(15, 'transport')

    def _peak(self, minutes: int, obj: str) -> int:
        sel = sorted((e.ts for e in self.events if e.obj == obj))
        if not sel:
            return 0
        win = minutes * 60
        best = 0
        for i, t in enumerate(sel):
            n = sum(1 for u in sel[i:] if u < t + win)
            best = max(best, n)
        return best
