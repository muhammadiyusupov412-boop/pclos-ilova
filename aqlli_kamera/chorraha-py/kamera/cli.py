"""Video faylni tahlil qilib, ilovaning CSV formatida natija yozadi.

    python3 -m kamera.cli video.mp4 --site "Amir Temur – Navoiy" --out natija/

ffmpeg orqali kadrlarni o'qiydi (opencv kerak emas).
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime

import numpy as np
from PIL import Image

from .analyzer import Analyzer
from .attr_classifier import AttrClassifier
from .detector import Detector
from .run_config import RunConfig, MODE_BOTH, MODE_PED, MODE_VEH
from .site_setup import SiteSetup
from .core.box import Pt
from .core.line_counter import CountLine, MODE_PED as LMODE_PED, MODE_VEH as LMODE_VEH


def probe(path: str) -> dict:
    out = subprocess.run(
        ['ffprobe', '-v', 'error', '-select_streams', 'v:0',
         '-show_entries', 'stream=width,height,r_frame_rate,nb_frames',
         '-show_entries', 'format=duration',
         '-of', 'json', path],
        capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    s = j['streams'][0]
    num, den = (s.get('r_frame_rate') or '0/1').split('/')
    return dict(width=int(s['width']), height=int(s['height']),
                fps=(float(num) / float(den)) if float(den) else 0.0,
                duration=float(j.get('format', {}).get('duration') or 0.0))


def frames(path: str, width: int, height: int, fps: int):
    """ffmpeg dan xom RGB kadrlarni oqim bilan o'qiydi."""
    cmd = ['ffmpeg', '-v', 'error', '-i', path, '-vf', f'fps={fps}',
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=10 ** 8)
    size = width * height * 3
    try:
        while True:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            yield Image.fromarray(
                np.frombuffer(buf, np.uint8).reshape((height, width, 3)))
    finally:
        p.stdout.close()
        p.wait()


def parse_line(spec: str) -> CountLine:
    """Format: nom;x1,y1;x2,y2;rejim   (rejim: piyoda|transport|ikkala)"""
    parts = spec.split(';')
    if len(parts) < 3:
        raise argparse.ArgumentTypeError(f"chiziq formati xato: {spec}")
    name = parts[0]
    ax, ay = (float(v) for v in parts[1].split(','))
    bx, by = (float(v) for v in parts[2].split(','))
    m = parts[3] if len(parts) > 3 else 'ikkala'
    mode = {'piyoda': LMODE_PED, 'transport': LMODE_VEH}.get(m, 0)
    return CountLine(name, Pt(ax, ay), Pt(bx, by), mode)


def parse_masofa(spec: str, width: int, height: int):
    """"x1,y1,x2,y2,metr" -> (x1, y1, x2, y2, m) piksel koordinatada.

    Koordinatalar 0..1 oralig'ida bo'lsa normallashgan deb olinadi.
    """
    v = [float(x) for x in spec.split(',')]
    if len(v) != 5:
        raise argparse.ArgumentTypeError(
            '--masofa formati: "x1,y1,x2,y2,metr"')
    x1, y1, x2, y2, m = v
    if max(abs(x1), abs(x2)) <= 1.0 and max(abs(y1), abs(y2)) <= 1.0:
        x1, x2 = x1 * width, x2 * width
        y1, y2 = y1 * height, y2 * height
    if m <= 0:
        raise argparse.ArgumentTypeError('--masofa: metr musbat bo‘lsin')
    return x1, y1, x2, y2, m


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Chorraha Ko'zi — video tahlili")
    ap.add_argument('video_fayl', metavar='video')
    ap.add_argument('--out', default='natija', help='natija papkasi')
    ap.add_argument('--models', default=None, help='ONNX modellar papkasi')
    ap.add_argument('--site', default='', help='chorraha nomi')
    ap.add_argument('--fps', type=int, default=10, help='tahlil kadr tezligi')
    ap.add_argument('--conf', type=float, default=0.35)
    ap.add_argument('--interval', type=int, default=15, help='jamlash oralig‘i, daqiqa')
    ap.add_argument('--mode', choices=['ikkala', 'piyoda', 'transport'], default='ikkala')
    ap.add_argument('--tile', type=int, default=1, help='1 = o‘chiq, 2 = 2x2 tiling')
    ap.add_argument('--tracker', choices=['orig', 'plus'], default='orig')
    ap.add_argument('--ilova-rejimi', action='store_true',
                    help='APK bilan AYNAN bir xil mantiq (kuchaytirishlarsiz)')
    ap.add_argument('--boysiz', action='store_true',
                    help="bo'y orqali yosh aniqlashni o'chiradi (ilovadagidek)")
    ap.add_argument('--bola-nisbat', type=float, default=None,
                    help="bola chegarasi (standart 0.86 ≈ 1.46 m)")
    ap.add_argument('--yersiz', action='store_true',
                    help="yer tekisligini o'chiradi (tezlik/masofa metrda bo'lmaydi)")
    ap.add_argument('--fov', type=float, default=None,
                    help='kameraning gorizontal ko‘rish burchagi, daraja '
                         '(berilmasa piyodalardan yechiladi)')
    ap.add_argument('--fokus', type=float, default=None,
                    help='fokus masofasi, piksel (--fov o‘rniga)')
    ap.add_argument('--masofa', default=None,
                    help='ENG ANIQ yo‘l: yerdagi ikki nuqta va ular orasidagi '
                         'masofa — "x1,y1,x2,y2,metr" (x,y piksel yoki 0..1). '
                         'Nuqtalar har xil chuqurlikda bo‘lsin.')
    ap.add_argument('--line', action='append', default=None,
                    help='nom;x1,y1;x2,y2;rejim  (bir necha marta berish mumkin)')
    ap.add_argument('--crosswalk-m', type=float, default=None, help="o‘tish uzunligi, m")
    ap.add_argument('--speed-dist-m', type=float, default=None, help='chiziqlar orasi, m')
    ap.add_argument('--start', default=None, help='video boshlanish vaqti: "YYYY-MM-DD HH:MM:SS"')
    ap.add_argument('--video', default=None, metavar='FAYL',
                    help='natijali videoni shu faylga yozadi (belgilar bilan). '
                         'Masalan: --video natija/belgilangan.mp4')
    ap.add_argument('--video-kichik', type=float, default=1.0,
                    help='videoni shu koeffitsiyentga kichraytirish (0.5 = yarim)')
    ap.add_argument('--limit', type=int, default=0, help='faqat N kadr (sinov uchun)')
    a = ap.parse_args(argv)

    if a.ilova_rejimi:
        # APK dagi aynan o'sha qaror mantiqi — portning sodiqligini
        # tekshirish uchun. Kuchaytirishlar o'chadi.
        from .core.attr import AttrDecide
        AttrDecide.gender_low, AttrDecide.gender_high = 0.45, 0.55
        AttrDecide.gender_top_k = 10 ** 6       # hamma namuna
        AttrDecide.min_trust_height_px = 0.0
        AttrDecide.min_samples_for_gender = 1
        a.boysiz = True
        a.yersiz = True

    models = a.models or os.path.join(os.path.dirname(__file__), '..', 'modellar')
    models = os.path.abspath(models)
    det_path = os.path.join(models, 'yolo11n_416.onnx')
    att_path = os.path.join(models, 'pa100k_attr.onnx')
    if not os.path.exists(det_path):
        print(f"XATO: model topilmadi: {det_path}", file=sys.stderr)
        return 2

    info = probe(a.video_fayl)
    print(f"Video : {os.path.basename(a.video_fayl)}  {info['width']}x{info['height']}  "
          f"{info['fps']:.1f} kadr/s  {info['duration']:.1f}s")

    detector = Detector(det_path, conf_threshold=a.conf)
    attr = AttrClassifier.create_or_none(att_path)
    if attr is None:
        print(f"OGOHLANTIRISH: yosh/jins moduli yuklanmadi — {AttrClassifier.last_error}")
        print("  Sanoq ishlaydi, lekin yosh va jins yozilmaydi.")

    setup = SiteSetup.default()
    if a.line:
        setup.lines = [parse_line(s) for s in a.line]

    cfg = RunConfig(site=a.site, interval_min=a.interval, fps=a.fps, conf=a.conf,
                    mode={'ikkala': MODE_BOTH, 'piyoda': MODE_PED,
                          'transport': MODE_VEH}[a.mode],
                    crosswalk_len_m=a.crosswalk_m, speed_dist_m=a.speed_dist_m,
                    tile_grid=a.tile)

    t0 = (datetime.strptime(a.start, '%Y-%m-%d %H:%M:%S').timestamp()
          if a.start else time.time())

    an = Analyzer(detector, attr, cfg, setup, a.out,
                  source=f'video fayl: {os.path.basename(a.video_fayl)}',
                  process_fps=a.fps, tracker_mode=a.tracker,
                  use_stature=not a.boysiz,
                  keep_best=not a.ilova_rejimi,
                  use_ground=not a.yersiz,
                  fov_deg=a.fov, focal_px=a.fokus)
    if a.bola_nisbat is not None and an.engine.stature is not None:
        an.engine.stature.child_ratio = a.bola_nisbat

    if a.masofa:
        an.engine.known_distance = parse_masofa(a.masofa, info['width'], info['height'])
        print(f"Ma'lum masofa: {an.engine.known_distance[4]:.2f} m "
              f"({an.engine.known_distance[0]:.0f},{an.engine.known_distance[1]:.0f}) – "
              f"({an.engine.known_distance[2]:.0f},{an.engine.known_distance[3]:.0f}) px")

    print(f"Tahlil: tiling={a.tile}  tracker={a.tracker}  "
          f"chiziqlar={[l.name for l in setup.count_lines()]}")
    vid = None
    if a.video:
        from .overlay import draw_frame, hisob_matni, font
        os.makedirs(os.path.dirname(os.path.abspath(a.video)) or '.', exist_ok=True)
        vw = max(2, int(info['width'] * a.video_kichik) // 2 * 2)
        vh = max(2, int(info['height'] * a.video_kichik) // 2 * 2)
        vid = subprocess.Popen(
            ['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
             '-s', f'{vw}x{vh}', '-framerate', str(a.fps), '-i', '-',
             '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '23', a.video],
            stdin=subprocess.PIPE)
        vft, vft_sm = font(max(11, vh // 45)), font(max(10, vh // 55))

    n = 0
    wall = time.time()
    for img in frames(a.video_fayl, info['width'], info['height'], a.fps):
        an.process(img, t0 + n / float(a.fps))
        if vid is not None:
            fr = draw_frame(img, an, an.frame, scale=a.video_kichik,
                            ft=vft, ft_sm=vft_sm, sarlavha=hisob_matni(an))
            if fr.size != (vw, vh):
                fr = fr.resize((vw, vh), Image.BILINEAR)
            vid.stdin.write(fr.convert('RGB').tobytes())
        n += 1
        if n % 25 == 0:
            el = time.time() - wall
            print(f"\r  {n} kadr  ({n/el:.1f} kadr/s)", end='', flush=True)
        if a.limit and n >= a.limit:
            break
    print()
    if vid is not None:
        vid.stdin.close()
        vid.wait()
        print(f"Video yozildi: {a.video}  ({vw}x{vh}, {a.fps} kadr/s)")

    out = an.finish()
    ped = sum(1 for e in an.log.events if e.obj == 'piyoda')
    veh = sum(1 for e in an.log.events if e.obj == 'transport')
    print(f"\nPiyoda: {ped}   Transport: {veh}   ({n} kadr, {time.time()-wall:.1f}s)")
    sp = an.engine.stature
    if sp is not None:
        if sp.ready:
            nb = sum(1 for e in an.log.events if e.age_source == 'geometriya')
            print(f"Bo'y geometriyasi: {sp.n_tracks} trek, sifat {sp.fit_quality:.3f}"
                  f" -> {nb} ta bola aniqlandi")
        else:
            print(f"Bo'y geometriyasi ishlamadi: "
                  f"{sp.verdict(0.5, 0.1).reason}")
    m = an.engine.metrics
    if m is not None and m.use_ground:
        print(f"Yer tekisligi: {m.ground_note or '—'}")
        if m.ground is not None:
            fs = [c.free_speed_ms for c in m.crossings if c.free_speed_ms]
            hs = [c.height_m for c in m.crossings if c.height_m]
            if fs:
                fs.sort()
                print(f"  yurish tezligi: o'rtacha {sum(fs)/len(fs):.2f} m/s, "
                      f"15% {m.percentile(fs, 0.15):.2f} m/s, "
                      f"sekin (<1 m/s) {sum(1 for x in fs if x < 1.0)}/{len(fs)}")
            if hs:
                print(f"  bo'y: {min(hs):.2f}–{max(hs):.2f} m "
                      f"(o'rtacha {sum(hs)/len(hs):.2f})")
    for k, v in out.items():
        print(f"  {k:<18} {v}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
