"""Summary.kt oynasi — xulosa.csv va malumot.txt.

Kalitlar va ularning TARTIBI emulyatorda ishga tushirilgan haqiqiy ilovaning
chiqishidan aynan ko'chirildi.
"""
import csv
import os
from datetime import datetime
from typing import Dict, List, Optional

from .count_event import CountEvent
from .session_log import SessionLog
from . import coco

_TS = '%Y-%m-%d %H:%M:%S'
_AGES = ['bola', 'kattalar', 'keksa']
_VEH_KEYS = [('yengil', 2), ('avtobus', 5), ('yuk', 7),
             ('mototsikl', 3), ('velosiped', 1)]

MODEL_ATTR = 'PaddleClas PULC person_attribute (PA-100K)'
MODEL_DET = 'YOLO11n (COCO), 416 px'


def _pcu_total(events: List[CountEvent]) -> float:
    inv = {name: cls for name, cls in _VEH_KEYS}
    return round(sum(coco.pcu(inv.get(e.category, 2))
                     for e in events if e.obj == 'transport'), 2)


def build(meta: Dict[str, str], log: SessionLog,
          metrics=None, duration_min: float = 0.0) -> List[tuple]:
    """Kotlin: fun build(meta, log, metrics, durationMin): List<Pair<String,String>>"""
    ev = log.events
    ped = [e for e in ev if e.obj == 'piyoda']
    veh = [e for e in ev if e.obj == 'transport']

    rows: List[tuple] = list(meta.items())
    rows.append(('davomiylik_daqiqa', round(duration_min, 1)))

    rows.append(('piyoda_jami', len(ped)))
    for a in _AGES:
        rows.append((f'piyoda_{a}', sum(1 for e in ped if e.category == a)))
    rows.append(('piyoda_noaniq', sum(1 for e in ped if e.category not in _AGES)))
    rows.append(('jins_erkak', sum(1 for e in ped if e.gender == 'erkak')))
    rows.append(('jins_ayol', sum(1 for e in ped if e.gender == 'ayol')))
    rows.append(('jins_noaniq', sum(1 for e in ped if e.gender not in ('erkak', 'ayol'))))
    for a in _AGES:
        for g in ('erkak', 'ayol'):
            rows.append((f'{a}_{g}',
                         sum(1 for e in ped if e.category == a and e.gender == g)))

    hours = duration_min / 60.0 if duration_min else 0
    rows.append(('piyoda_soatlik_oqim', round(len(ped) / hours) if hours else ''))
    rows.append(('piyoda_eng_yuqori_15daq (HCM n15)', log.peak_ped_15()))

    rows.append(('transport_jami', len(veh)))
    for name, _cls in _VEH_KEYS:
        rows.append((f'transport_{name}', sum(1 for e in veh if e.category == name)))
    pcu = _pcu_total(veh)
    rows.append(('keltirilgan_birlik_jami', pcu))
    rows.append(('transport_soatlik_jadallik_avt_soat',
                 round(len(veh) / hours) if hours else ''))
    rows.append(('transport_soatlik_jadallik_kb_soat (HCM oqim)',
                 round(pcu / hours) if hours else ''))
    rows.append(('transport_eng_yuqori_15daq', log.peak_veh_15()))

    if metrics is not None:
        for k, v in metrics.summary_fields().items():
            rows.append((k, v))
    else:
        for k in ['kuzatilgan_otishlar_soni', 'kutish_ortacha_s', 'kutish_85%_s',
                  'kutish_maks_s', 'otish_vaqti_ortacha_s',
                  'piyoda_tezligi_ortacha_m_s',
                  'piyoda_tezligi_15%_m_s (HCM loyiha tezligi)',
                  'transport_tezligi_ortacha_km_soat',
                  'transport_tezligi_85%_km_soat (v85)',
                  'konfliktlar_PET<3s', 'konfliktlar_PET<2s',
                  'konfliktlar_PET<1s (yuqori xavf)']:
            rows.append((k, 0 if k.startswith(('kuzatilgan', 'konflikt')) else ''))
    return rows


def write(out_dir: str, rows: List[tuple]) -> str:
    """Kotlin: fun write(dir: File, rows)"""
    path = os.path.join(out_dir, 'xulosa.csv')
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['parametr', 'qiymat'])
        for k, v in rows:
            w.writerow([k, v])
    return path


def write_info(out_dir: str, meta: Dict[str, str], lines) -> str:
    """Kotlin: Analyzer.writeInfo() -> malumot.txt"""
    path = os.path.join(out_dir, 'malumot.txt')
    with open(path, 'w', encoding='utf-8') as f:
        for k, v in meta.items():
            f.write(f'{k}={v}\n')
        for l in lines:
            f.write(f'chiziq={l.name};{l.a.x:.3f},{l.a.y:.3f};{l.b.x:.3f},{l.b.y:.3f}\n')
    return path
