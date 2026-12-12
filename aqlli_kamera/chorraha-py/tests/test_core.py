"""kamera.core uchun birlik testlari — tashqi kutubxona kerak emas.

    python3 tests/test_core.py

Bu testlar Kotlin tomoniga ko'chirilganda ham o'sha natijani berishi kerak.
Har bir kutilgan qiymat APK dan dekompilyatsiya qilingan mantiqdan olingan.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from kamera.core.box import Box, Pt
from kamera.core.detection import Detection
from kamera.core.track import Track
from kamera.core.tracker import Tracker
from kamera.core.line_counter import (CountLine, LineCounter, MODE_PED, MODE_VEH,
                                      MODE_BOTH, segments_intersect)
from kamera.core.attr import Attr, AttrSample, AttrDecide, UNKNOWN
from kamera.core import coco
from kamera.core.stature import StaturePrior, CHILD_RATIO
from kamera.core.ground import (GroundPlane, ADULT_M,
                                focal_from_known_distance,
                                focal_from_tracks)

_passed = 0
_failed = []


def check(name, cond, detail=''):
    global _passed
    if cond:
        _passed += 1
        print(f'  ✅ {name}')
    else:
        _failed.append(name)
        print(f'  ❌ {name}   {detail}')


def near(a, b, eps=1e-4):
    return abs(a - b) < eps


# ───────────────────────────── Box ─────────────────────────────
def test_box():
    print('\nBox')
    b = Box(10, 20, 50, 120)
    check('w / h', near(b.w, 40) and near(b.h, 100))
    check('cx / cy', near(b.cx, 30) and near(b.cy, 70))
    check('area', near(b.area, 4000))
    check('contains ichkarida', b.contains(30, 70))
    check('contains tashqarida', not b.contains(5, 70))

    e = b.expand(0.1)
    check('expand(0.1)', near(e.x1, 6) and near(e.y1, 10) and near(e.x2, 54) and near(e.y2, 130),
          f'{e}')
    s = b.shift(5, -5)
    check('shift', near(s.x1, 15) and near(s.y1, 15))

    check('iou(o‘zi) == 1', near(b.iou(b), 1.0))
    check('iou(kesishmaydi) == 0', near(b.iou(Box(200, 200, 210, 210)), 0.0))
    # yarmi ustma-ust: 20x100 kesishma, birlashma 40*100*2 - 2000 = 6000
    half = Box(30, 20, 70, 120)
    check('iou(yarmi)', near(b.iou(half), 2000 / 6000), f'{b.iou(half)}')


# ───────────────────────────── Track ─────────────────────────────
def test_track():
    print('\nTrack')
    t = Track(1, Box(0, 0, 40, 100), 0, 0)
    check('boshlang‘ich hits = 1', t.hits == 1)
    check('isPerson (cls 0)', t.is_person)
    check('isRider boshida False', not t.is_rider)
    check('foot = (cx, y2)', near(t.foot.x, 20) and near(t.foot.y, 100))

    t.observe(Box(5, 10, 45, 110), 0, 1)
    # vx = 0*0.6 + (25-20)/1*0.4 = 2.0 ; vy = 0*0.6 + (110-100)/1*0.4 = 4.0
    check('vx = vx*0.6 + dx*0.4', near(t.vx, 2.0), f'{t.vx}')
    check('vy oyoq (y2) bo‘yicha', near(t.vy, 4.0), f'{t.vy}')
    check('hits oshdi', t.hits == 2)

    p = t.predicted(2)
    check('predicted = box.shift(vx, vy)', near(p.x1, 7.0) and near(p.y1, 14.0), f'{p}')

    # sinf ovozi — ko'pchilik aniq bo'lishi uchun 3 ta ovoz
    for f in (2, 3, 4):
        t.observe(Box(5, 10, 45, 110), 2, f)
    check('classVotes ko‘pchilik', t.cls == 2, f'cls={t.cls} votes={t.class_votes}')

    # tenglikda: eng kichik sinf raqami yutadi (aniq va takrorlanuvchi)
    tie = Track(9, Box(0, 0, 10, 10), 2, 0)
    tie.observe(Box(0, 0, 10, 10), 0, 1)
    check('tenglikda eng kichik sinf', tie.cls == 0, f'votes={tie.class_votes}')

    # rider
    r = Track(2, Box(0, 0, 40, 100), 0, 0)
    r.person_votes, r.rider_votes = 10, 6
    check('isRider: riderVotes*2 > personVotes', r.is_rider)
    r.rider_votes = 4
    check('isRider emas: 4*2 < 10', not r.is_rider)


# ───────────────────────────── LineCounter ─────────────────────────────
def test_line_counter():
    print('\nLineCounter')
    line = CountLine('L', Pt(0.1, 0.6), Pt(0.9, 0.6), MODE_PED)
    lc = LineCounter(line)

    check('birinchi nuqta — sanoq yo‘q', lc.update(1, Pt(0.5, 0.4)) is None)
    c = lc.update(1, Pt(0.5, 0.7))
    check('kesib o‘tdi', c is not None and c.direction == 'B->A', f'{c}')
    check('ikkinchi marta sanalmaydi', lc.update(1, Pt(0.5, 0.3)) is None)

    # kesma chegarasidan tashqarida — sanalmasligi kerak
    lc2 = LineCounter(line)
    lc2.update(2, Pt(0.95, 0.4))
    check('kesma tashqarisida kesishmaydi', lc2.update(2, Pt(0.95, 0.7)) is None)

    # yo'nalish
    lc3 = LineCounter(line)
    lc3.update(3, Pt(0.5, 0.7))
    c3 = lc3.update(3, Pt(0.5, 0.4))
    check('teskari yo‘nalish A->B', c3 is not None and c3.direction == 'A->B', f'{c3}')

    check('accepts: piyoda chizig‘i transportni rad etadi', not line.accepts(False))
    check('accepts: piyodani qabul qiladi', line.accepts(True))
    check('MODE_BOTH ikkalasini qabul qiladi',
          CountLine('X', Pt(0, 0), Pt(1, 1), MODE_BOTH).accepts(True) and
          CountLine('X', Pt(0, 0), Pt(1, 1), MODE_BOTH).accepts(False))

    check('segmentsIntersect to‘g‘ri',
          segments_intersect(Pt(0, 0), Pt(2, 2), Pt(0, 2), Pt(2, 0)))
    check('segmentsIntersect noto‘g‘ri',
          not segments_intersect(Pt(0, 0), Pt(1, 1), Pt(5, 5), Pt(6, 6)))


# ───────────────────────────── Tracker ─────────────────────────────
def test_tracker():
    print('\nTracker')
    tr = Tracker(min_hits=3, max_age_frames=5)
    d = lambda x, cls=0: Detection(Box(x, 0, x + 40, 100), cls, 0.9)

    tr.update([d(0)], 0)
    check('yangi trek yaratildi', len(tr.tracks) == 1 and tr.tracks[0].id == 1)
    check('hali tasdiqlanmagan', not tr.confirmed(tr.tracks[0]))
    tr.update([d(4)], 1)
    tr.update([d(8)], 2)
    check('3 ta kuzatuvdan keyin tasdiqlandi', tr.confirmed(tr.tracks[0]))
    check('ID o‘zgarmadi', tr.tracks[0].id == 1)

    # odam va transport aralashmasligi kerak
    tr2 = Tracker()
    tr2.update([d(0, cls=0)], 0)
    tr2.update([d(0, cls=2)], 1)
    check('odam va transport bir trekka qo‘shilmaydi', len(tr2.tracks) == 2,
          f'{tr2.tracks}')

    # eskirgan trek o'chadi
    tr3 = Tracker(max_age_frames=3)
    tr3.update([d(0)], 0)
    removed = tr3.update([], 10)
    check('eskirgan trek o‘chirildi', len(removed) == 1 and not tr3.tracks)


# ───────────────────────────── AttrDecide ─────────────────────────────
def test_attr():
    print('\nAttrDecide')
    # Standart qiymatlarni aniq qo'yamiz (boshqa test o'zgartirgan bo'lishi mumkin)
    AttrDecide.gender_low = AttrDecide.gender_high = 0.50
    AttrDecide.gender_top_k = 2
    AttrDecide.min_trust_height_px = 60.0
    AttrDecide.min_samples_for_gender = 1

    def mk(f, h=300.0, age=(0.01, 0.97, 0.01)):
        return AttrSample(Attr(age[0], age[1], age[2], f), h)

    v = AttrDecide.decide([])
    check('bo‘sh ro‘yxat -> noaniq', v.age == UNKNOWN and v.gender == UNKNOWN)

    v = AttrDecide.decide([mk(0.20), mk(0.24), mk(0.22)])
    check('past -> erkak', v.gender == 'erkak', f'{v}')
    check('yosh = kattalar', v.age == 'kattalar')

    v = AttrDecide.decide([mk(0.80), mk(0.84), mk(0.82)])
    check('yuqori -> ayol', v.gender == 'ayol', f'{v}')

    # ── Qaror ENG KATTA kroplardan olinadi ──
    # Kichik kroplar modelni 0.5 ga tortadi (o'lchangan: 55 px da 63% aniqlik),
    # shuning uchun ular o'rtachaga qo'shilmaydi.
    v = AttrDecide.decide([mk(0.95, 400), mk(0.90, 350),
                           mk(0.30, 70), mk(0.25, 65), mk(0.20, 62)])
    check('kichik kroplar qarorga ta‘sir qilmaydi', v.gender == 'ayol', f'{v}')
    check('female_prob eng katta 2 dan', near(v.female_prob, 0.925), f'{v.female_prob}')

    v = AttrDecide.decide([mk(0.10, 400), mk(0.15, 350),
                           mk(0.80, 70), mk(0.85, 65)])
    check('teskarisi ham: erkak', v.gender == 'erkak', f'{v}')

    # ── Juda uzoqdagi odam: model taxmin qiladi -> noaniq ──
    v = AttrDecide.decide([mk(0.95, 55), mk(0.90, 50), mk(0.88, 45)])
    check('eng katta krop 60 px dan kichik -> noaniq', v.gender == UNKNOWN, f'{v}')
    check('ishonchsiz deb belgilanadi', not v.stable)
    v = AttrDecide.decide([mk(0.95, 61), mk(0.90, 50)])
    check('61 px -> javob beriladi', v.gender == 'ayol', f'{v}')

    # ── Tarqoqlik endi RAD ETMAYDI, faqat yoziladi ──
    # Sabab: tarqoqlikning manbai odam emas, krop o'lchami edi. Trekni
    # butunlay rad etish o'rniga katta kroplarni olish to'g'riroq.
    noisy = [mk(x, h) for x, h in ((0.457, 300), (0.441, 280), (0.412, 120),
                                   (0.187, 90), (0.626, 70))]
    v = AttrDecide.decide(noisy)
    check('tarqoqlik hisoblanadi', near(v.female_spread, 0.439, 1e-3), f'{v.female_spread}')
    check('tarqoqlik javobni to‘smaydi', v.gender != UNKNOWN, f'{v}')
    check('javob katta kroplardan', near(v.female_prob, 0.449), f'{v.female_prob}')

    # ── O'lik tasma yo'q: 0.5 chegarasi ──
    check('0.51 -> ayol', AttrDecide.decide([mk(0.51)]).gender == 'ayol')
    check('0.49 -> erkak', AttrDecide.decide([mk(0.49)]).gender == 'erkak')

    # ── Bitta namuna ham yetadi, agar krop katta bo‘lsa ──
    v = AttrDecide.decide([mk(0.94, 300)])
    check('bitta katta namuna -> javob', v.gender == 'ayol', f'{v}')

    # yosh (model bu yerda ishlamaydi, lekin mantiq to‘g‘ri bo‘lsin)
    v = AttrDecide.decide([mk(0.2, age=(0.90, 0.05, 0.01)),
                           mk(0.2, age=(0.88, 0.07, 0.01))])
    check('bola aniqlandi', v.age == 'bola', f'{v}')
    v = AttrDecide.decide([mk(0.2, age=(0.01, 0.05, 0.90)),
                           mk(0.2, age=(0.02, 0.06, 0.88))])
    check('keksa aniqlandi', v.age == 'keksa', f'{v}')


# ───────────────────────────── Coco ─────────────────────────────
def test_coco():
    print('\nCoco')
    check('TRACKED = {0,1,2,3,5,7}', sorted(coco.TRACKED) == [0, 1, 2, 3, 5, 7])
    check('odam transport emas', coco.PERSON not in coco.VEHICLES)
    check('vehicleName(5) = avtobus', coco.vehicle_name(5) == 'avtobus')
    check('pcu(avtobus) > pcu(yengil)', coco.pcu(5) > coco.pcu(2))


# ───────────────────────── StaturePrior ─────────────────────────
def test_stature():
    print('\nStaturePrior')
    A, B = 0.42, 0.06          # kutilgan kattalar chizig'i

    def sahna(bolalar=(), n_katta=16, shovqin=0.0):
        """bolalar: (boy_m, ...) ro'yxati. Kattalar 1.70 m."""
        sp = StaturePrior()
        haqiqat = {}
        tid = 0
        for k in range(n_katta):
            tid += 1
            y = 0.25 + 0.7 * k / max(1, n_katta - 1)
            h = (A * y + B) * (1.0 + shovqin * ((k % 3) - 1))
            for _ in range(3):
                sp.observe(tid, y, h)
            haqiqat[tid] = 'kattalar'
        for j, boy in enumerate(bolalar):
            tid += 1
            y = 0.30 + 0.5 * j / max(1, len(bolalar))
            for _ in range(3):
                sp.observe(tid, y, (A * y + B) * (boy / 1.70))
            haqiqat[tid] = 'bola'
        return sp, haqiqat

    # Chiziqni toza ma'lumotdan topadi
    sp, _ = sahna()
    check('toza ma\'lumotda moslashadi', sp.fit())
    check('qiyalik to\'g\'ri', near(sp.a, A, 0.02), f'a={sp.a}')
    check('kesma to\'g\'ri', near(sp.b, B, 0.02), f'b={sp.b}')
    check('kutilgan balandlik', near(sp.expected(0.5), A * 0.5 + B, 1e-3))

    # Kattalarda soxta "bola" bo'lmasligi kerak
    sp, hq = sahna(shovqin=0.04)
    sp.fit()
    soxta = sum(1 for t, k in hq.items()
                if k == 'kattalar' and sp.verdict_for(t).age == 'bola')
    check('kattalarda soxta bola yo\'q', soxta == 0, f'{soxta} ta')

    # Kichik bolani topadi
    sp, hq = sahna(bolalar=(1.20, 1.25))
    sp.fit()
    topildi = [t for t, k in hq.items() if k == 'bola'
               and sp.verdict_for(t).age == 'bola']
    check('kichik bolalarni topadi', len(topildi) == 2, f'{len(topildi)}/2')
    v = sp.verdict_for(max(hq))
    check('nisbat ≈ boy/1.70', near(v.ratio, 1.25 / 1.70, 0.03), f'{v.ratio}')

    # O'smir topilmaydi — bu kutilgan cheklov, xato emas
    sp, hq = sahna(bolalar=(1.62,))
    sp.fit()
    check('o\'smir (1.62 m) bola deb belgilanmaydi',
          sp.verdict_for(max(hq)).age != 'bola')

    # Yetarli trek bo'lmasa — baho yo'q
    sp, hq = sahna(n_katta=5)
    check('5 ta trek — moslashmaydi', not sp.fit())
    check('baho berilmaydi', sp.verdict_for(1).age is None)
    check('sabab aytiladi', 'moslanmadi' in sp.verdict_for(1).reason)

    # Bolalar ko'p bo'lsa — kalibrlashga ishonmaydi
    sp, hq = sahna(bolalar=tuple([1.25] * 14), n_katta=8)
    sp.fit()
    check('bolalar ko\'p — shubhali deb belgilanadi', sp.suspect, f'{sp.child_share:.0%}')
    check('shubhali bo\'lsa baho berilmaydi', sp.verdict_for(max(hq)).age is None)

    # Kadr chetiga tegib turgan ramka hisobga olinmaydi
    sp = StaturePrior()
    sp.observe(1, 0.5, 0.2, clipped=True)
    check('kesilgan ramka qabul qilinmaydi', not sp._kuzatuv)

    # Juda baland — ramka xato
    sp, hq = sahna()
    sp.fit()
    v = sp.verdict(0.5, sp.expected(0.5) * 1.5)
    check('juda baland -> ishonchsiz', not v.reliable and v.age is None, f'{v}')

    check('standart chegara 0.86', near(CHILD_RATIO, 0.86))


def test_ground():
    """ground.py — yer tekisligi. Hamma kutilgan qiymat teshikli kamera
    formulasidan ANALITIK chiqarilgan, taxmin yo'q."""
    print('\nGroundPlane')
    W, H = 1280, 960
    h_kam, f_px, v0 = 7.0, 1800.0, -420.0
    a = ADULT_M / h_kam
    b = -ADULT_M * v0 / (h_kam * H)
    gp = GroundPlane.from_line(a, b, W, H, f_px=f_px)

    check('kamera balandligi', near(gp.cam_height_m, h_kam, 1e-9),
          f'{gp.cam_height_m}')
    check('ufq qatori', near(gp.horizon_y, v0 / H, 1e-9), f'{gp.horizon_y}')
    check('fov', near(gp.fov_h_deg, 39.146, 1e-2), f'{gp.fov_h_deg}')

    # 1.70 m odam R=20 m da: piksel balandlik = f·H/R
    R = 20.0
    v = v0 + f_px * h_kam / R
    kutilgan = f_px * ADULT_M / R
    check('kutilgan piksel balandlik', near(gp.expected_px(v / H), kutilgan, 1e-6),
          f'{gp.expected_px(v / H)} vs {kutilgan}')

    # bo'y metrda: 1.20 m bolaning ramkasi -> 1.20 chiqsin
    bola_px = f_px * 1.20 / R
    check('bo‘y metrda (bola)', near(gp.height_m(v / H, bola_px), 1.20, 1e-6),
          f'{gp.height_m(v / H, bola_px)}')
    check('bo‘y metrda (kattalar)', near(gp.height_m(v / H, kutilgan), ADULT_M, 1e-6))

    # yer koordinatasi
    X = 3.0
    u = W / 2 + X * f_px / R
    gx = gp.ground_xy(u, v)
    check('yer X', near(gx[0], X, 1e-6), f'{gx[0]}')
    check('yer R', near(gx[1], R, 1e-6), f'{gx[1]}')

    # masofa: sof YON siljish — f ga bog'liq EMAS
    u2 = W / 2 + 6.0 * f_px / R
    d, ul = gp.distance_m(u, v, u2, v)
    check('yon masofa', near(d, 3.0, 1e-6), f'{d}')
    check('yon -> chuqurlik ulushi 0', near(ul, 0.0, 1e-9), f'{ul}')
    gp_xato = GroundPlane.from_line(a, b, W, H, f_px=f_px * 3)
    d2, _ = gp_xato.distance_m(u, v, u2, v)
    check('yon masofa f ga bog‘liq emas', near(d2, 3.0, 1e-6), f'{d2}')

    # sof CHUQURLIK siljishi — f ga to'g'ri proporsional
    R2 = 14.0
    v2 = v0 + f_px * h_kam / R2
    u_c = W / 2.0
    d3, ul3 = gp.distance_m(u_c, v, u_c, v2)
    check('chuqurlik masofasi', near(d3, R - R2, 1e-6), f'{d3}')
    check('chuqurlik ulushi 1', near(ul3, 1.0, 1e-9), f'{ul3}')
    d4, _ = GroundPlane.from_line(a, b, W, H, f_px=f_px * 2).distance_m(
        u_c, v, u_c, v2)
    check('f ikki barobar -> chuqurlik ikki barobar', near(d4, 2 * d3, 1e-6),
          f'{d4} vs {d3}')

    # ufqdan yuqori -> baho yo'q
    check('ufq ustida baho yo‘q', gp.ground_xy(u_c, v0 - 10) is None)

    # ma'lum masofadan fokus
    f2 = focal_from_known_distance(a, b, W, H, u_c, v, u_c, v2, R - R2)
    check('ma‘lum masofadan f', near(f2, f_px, 1e-3), f'{f2}')
    f3 = focal_from_known_distance(a, b, W, H, u, v, u2, v, 3.0)
    check('bir xil chuqurlik -> f yechilmaydi', f3 is None, f'{f3}')

    # populyatsiyadan fokus: har xil yo'nalishdagi piyodalar, bir xil tezlik
    import random
    rnd = random.Random(7)
    treklar = []
    for _ in range(60):
        R0, R1 = rnd.uniform(11, 24), rnd.uniform(11, 24)
        X0 = rnd.uniform(-0.28 * R0, 0.28 * R0)
        X1 = rnd.uniform(-0.28 * R1, 0.28 * R1)
        tez = 1.35
        yol = ((X1 - X0) ** 2 + (R1 - R0) ** 2) ** 0.5
        n = int(yol / tez * 12)
        if n < 14:
            continue
        pts = []
        for k in range(n + 1):
            t = k / n
            XX, RR = X0 + (X1 - X0) * t, R0 + (R1 - R0) * t
            pts.append((k / 12.0, W / 2 + XX * f_px / RR,
                        v0 + f_px * h_kam / RR))
        treklar.append(pts)
    r = focal_from_tracks(a, b, W, H, treklar)
    check('populyatsiyadan f yechildi', r is not None)
    if r:
        check('populyatsiyadan f aniq (±8%)', abs(r[0] - f_px) / f_px < 0.08,
              f'{r[0]:.0f} vs {f_px}')

    # hammasi bir yo'nalishda -> yechilmasligi KERAK
    bir = [[(k / 12.0, W / 2.0, v0 + f_px * h_kam / (20 - k * 0.1))
            for k in range(60)] for _ in range(20)]
    check('bir yo‘nalish -> f yechilmaydi', focal_from_tracks(a, b, W, H, bir) is None)

    # yotiq chiziq -> geometriya yo'q
    check('a<=0 -> tekislik yo‘q', GroundPlane.from_line(0.0, 0.1, W, H) is None)


def test_stature_within():
    """Usul B: ufq trek ICHIDAN — odamlarning bo'yi har xil bo'lsa ham."""
    print('\nStaturePrior — trek ichidan ufq')
    H = 960
    h_kam, f_px, v0 = 7.0, 1800.0, -420.0
    a_true = ADULT_M / h_kam
    b_true = -ADULT_M * v0 / (h_kam * H)

    import random
    rnd = random.Random(3)
    sp = StaturePrior()
    boylar = []
    for i in range(20):
        boy = rnd.gauss(1.70, 0.07)       # HAQIQIY tarqoqlik
        boylar.append(boy)
        R0, R1 = rnd.uniform(18, 24), rnd.uniform(10, 14)
        for k in range(25):
            R = R0 + (R1 - R0) * k / 24.0
            v = v0 + f_px * h_kam / R
            h = f_px * boy / R
            sp.observe(i, v / H, h / H)
    ok = sp.fit()
    check('moslashdi', ok and sp.a is not None)
    check('usul B ishlatildi', sp.fit_method == 'trek-ichi', sp.fit_method)
    check('qiyalik ≈ 1.70/h_kam (±2%)',
          abs(sp.a - a_true) / a_true < 0.02, f'{sp.a:.4f} vs {a_true:.4f}')
    check('ufq (±0.01)', abs(-sp.b / sp.a - v0 / H) < 0.01,
          f'{-sp.b/sp.a:.4f} vs {v0/H:.4f}')
    check('kesma ≈ haqiqiy (±3%)', abs(sp.b - b_true) / abs(b_true) < 0.03,
          f'{sp.b:.4f} vs {b_true:.4f}')

    # Faqat YON yurgan odamlar: balandlik o'zgarmaydi -> usul B ishlamaydi,
    # usul A ga qaytishi kerak.
    sp2 = StaturePrior()
    for i in range(20):
        R = 12.0 + i * 0.5
        v = v0 + f_px * h_kam / R
        h = f_px * 1.70 / R
        for k in range(10):
            sp2.observe(i, v / H, h / H)
    sp2.fit()
    check('yon yurish -> usul A ga qaytadi', sp2.fit_method == 'siegel',
          sp2.fit_method)


if __name__ == '__main__':
    for fn in (test_box, test_track, test_line_counter, test_tracker, test_attr,
               test_coco, test_stature, test_stature_within, test_ground):
        fn()
    print(f"\n{'=' * 50}")
    if _failed:
        print(f"❌ {len(_failed)} ta test yiqildi: {', '.join(_failed)}")
        sys.exit(1)
    print(f"✅ {_passed} ta test o'tdi")
