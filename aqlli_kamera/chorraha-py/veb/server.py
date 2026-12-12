"""Mahalliy veb interfeys — tahlilni brauzerda ko'rish uchun.

    .venv/bin/python -m veb.server            # http://127.0.0.1:8787
    .venv/bin/python -m veb.server --port 9000

Tashqi kutubxona kerak emas: faqat stdlib http.server + Pillow.

DIQQAT: bu APK da YO'Q — faqat ishlab chiqish vositasi. Kotlin'ga
ko'chirilmaydi (telefonda OverlayView o'sha ishni qiladi).
"""
import argparse
import io
import json
import mimetypes
import os
import queue
import socketserver
import threading
import time
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

from PIL import Image, ImageDraw, ImageFont

from kamera.analyzer import Analyzer
from kamera.attr_classifier import AttrClassifier
from kamera.cli import frames as iter_frames, probe
from kamera.detector import Detector
from kamera.run_config import RunConfig, MODE_BOTH, MODE_PED, MODE_VEH
from kamera.site_setup import SiteSetup

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MODELS = os.path.join(ROOT, 'modellar')

# Ko'rsatish uchun kadr o'lchami (tahlil to'liq o'lchamda bo'ladi)
VIEW_W = 720
JPEG_Q = 72

# `fps` — videoning o'z kadr tezligi. Boshqa qiymat berilsa kadrlar tashlab
# yuboriladi va natija tests/bench.py bilan mos kelmaydi.
VIDEOS = [
    dict(id='ilova', nom='Ilova sinagan video (4 piyoda)',
         yol='tests/sahna-ilova/chorraha-test2.mp4', fps=10,
         izoh='Emulyatordagi ilova aynan shuni tahlil qilgan — natija 11/11 mos'),
    dict(id='sahna', nom='Ground-truth sahna (6 piyoda kesadi)',
         yol='tests/sahna/sahna.mp4', fps=24,
         izoh='Balandliklari 511, 316, 285, 261, 146, 60 px — aniqlikni o‘lchash uchun'),
    dict(id='olomon', nom='Olomon sahnasi (10 piyoda)',
         yol='tests/sahna-olomon/olomon.mp4', fps=20,
         izoh='Trek bo‘linishini ko‘rish uchun — ORIG 24 trek, Re-ID 14 trek'),
    dict(id='boy', nom='Bo‘y sahnasi (3 bola, perspektiva to‘g‘ri)',
         yol='tests/sahna-boy/boy.mp4', fps=12,
         izoh='Bolalar 1.20 / 1.30 / 1.45 m — geometriya ularni topadimi?'),
    dict(id='tezlik', nom='Tezlik sahnasi (16 piyoda, m/s ma‘lum)',
         yol='tests/sahna-tezlik/tezlik.mp4', fps=12,
         izoh='Haqiqiy teshikli kamera: bo‘y metrda va tezlik m/s da '
              'tekshiriladi. 2 ta sekin yuruvchi (0.80 va 0.85 m/s)'),
]

# ───────────────────────── ranglar ─────────────────────────
C_PED = (46, 204, 113)       # tasdiqlangan piyoda
C_PED_NEW = (120, 140, 130)  # hali tasdiqlanmagan
C_RIDER = (243, 156, 18)     # haydovchi (sanalmaydi)
C_VEH = (52, 152, 219)       # transport
C_LINE_PED = (231, 76, 60)
C_LINE_VEH = (155, 89, 182)

def _font(size):
    for p in ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
              '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()

FONT = _font(11)
FONT_SM = _font(11)


class Ish:
    """Bitta tahlil yurishi."""

    def __init__(self, params):
        self.params = params
        self.lock = threading.Lock()
        self.holat = 'kutilmoqda'      # kutilmoqda | ishlayapti | tayyor | xato
        self.xato = ''
        self.kadr = 0
        self.jami_kadr = 0
        self.kadrlar = []              # JPEG baytlari
        self.belgi = []                # har kadr uchun ustma-ust ma'lumot
        self.hodisalar = []
        self.xulosa = {}
        self.fayllar = {}
        self.kadr_s = 0.0
        self.boy = None
        self.yer = None
        self.natija_video = ''
        self.video_w = 0
        self.video_h = 0

    def snapshot(self):
        with self.lock:
            return dict(params=dict(self.params),
                        holat=self.holat, xato=self.xato, kadr=self.kadr,
                        jami_kadr=self.jami_kadr, kadr_s=round(self.kadr_s, 1),
                        hodisalar=list(self.hodisalar), xulosa=dict(self.xulosa),
                        boy=self.boy, yer=self.yer,
                        natija_video=self.natija_video,
                        fayllar=dict(self.fayllar),
                        w=self.video_w, h=self.video_h,
                        belgi=list(self.belgi))


ISH = {'joriy': None}


def _draw(img, an, frame_no, scale):
    """Kadrni ustma-ust belgilar bilan chizadi va JPEG qaytaradi."""
    small = img.resize((int(img.width * scale), int(img.height * scale)),
                       Image.BILINEAR)
    d = ImageDraw.Draw(small)
    W, H = small.size

    # sanash chiziqlari
    for ln in an.setup.count_lines():
        col = C_LINE_PED if ln.mode == 1 else (C_LINE_VEH if ln.mode == 2 else (200, 200, 200))
        d.line([(ln.a.x * W, ln.a.y * H), (ln.b.x * W, ln.b.y * H)], fill=col, width=3)
        lx, ly = ln.a.x * W + 4, max(2.0, ln.a.y * H - 18)
        tb = d.textbbox((lx, ly), ln.name, font=FONT_SM)
        d.rectangle([tb[0] - 4, tb[1] - 3, tb[2] + 4, tb[3] + 3], fill=(0, 0, 0))
        d.text((lx, ly), ln.name, fill=col, font=FONT_SM)

    qutilar = []
    tr = an.engine.tracker
    for t in tr.tracks:
        if t.last_frame != frame_no:
            continue
        conf = tr.confirmed(t)
        if not t.is_person:
            col, nom = C_VEH, 'transport'
        elif t.is_rider:
            col, nom = C_RIDER, 'haydovchi'
        elif conf:
            col, nom = C_PED, 'piyoda'
        else:
            col, nom = C_PED_NEW, 'yangi'
        b = t.box
        x1, y1, x2, y2 = b.x1 * scale, b.y1 * scale, b.x2 * scale, b.y2 * scale
        d.rectangle([x1, y1, x2, y2], outline=col, width=3 if conf else 1)

        # yosh/jins — namuna yetarli bo'lsa
        yj = ''
        n = len(an.engine.attrs.get(t.id, []))
        if n:
            v = an.engine.attr_result(t.id)
            if v:
                yj = f' {v[0]}/{v[1]}'
        # Yorliq: ramka tepasiga, joy bo'lmasa ichiga. Kadrdan chiqmasligi kerak.
        # Oddiy piyoda uchun «piyoda» so'zi yozilmaydi — rang shusiz ham ko'rsatadi.
        yoz = f'#{t.id}{yj}' if (nom == 'piyoda' and yj) else f'#{t.id} {nom}{yj}'
        tb = d.textbbox((0, 0), yoz, font=FONT)
        lw = min(W - 2.0, tb[2] - tb[0] + 10)
        lh = (tb[3] - tb[1]) + 7
        ly = y1 - lh if y1 - lh >= 0 else min(y1, H - lh)
        ly = max(0.0, min(ly, H - lh))
        lx = max(0.0, min(x1, W - lw))
        d.rectangle([lx, ly, lx + lw, ly + lh], fill=col)
        d.text((lx + 5, ly + 3), yoz, fill=(255, 255, 255), font=FONT)
        eng = max((x.crop_height_px for x in an.engine.attrs.get(t.id, [])),
                  default=0.0)
        qutilar.append(dict(id=t.id, tur=nom, h=round(b.h), tasdiq=conf,
                            namuna=n, eng_katta=round(eng), yj=yj.strip()))

    buf = io.BytesIO()
    small.convert('RGB').save(buf, 'JPEG', quality=JPEG_Q)
    return buf.getvalue(), qutilar


def yurgiz(ish: Ish):
    p = ish.params
    try:
        vid = next(v for v in VIDEOS if v['id'] == p['video'])
        yol = os.path.join(ROOT, vid['yol'])
        info = probe(yol)
        fps = int(p['fps'])

        detector = Detector(os.path.join(MODELS, 'yolo11n_416.onnx'),
                            conf_threshold=float(p['conf']))
        attr = AttrClassifier.create_or_none(os.path.join(MODELS, 'pa100k_attr.onnx'))

        setup = SiteSetup.default()
        cfg = RunConfig(site=p.get('site') or 'Amir Temur – Navoiy',
                        interval_min=15, fps=fps, conf=float(p['conf']),
                        mode={'ikkala': MODE_BOTH, 'piyoda': MODE_PED,
                              'transport': MODE_VEH}[p['mode']],
                        crosswalk_len_m=float(p['crosswalk_m']) or None,
                        speed_dist_m=float(p['speed_dist_m']) or None,
                        tile_grid=int(p['tile']))

        out_dir = os.path.join(ROOT, 'tests', '.natija', 'veb')
        an = Analyzer(detector, attr, cfg, setup, out_dir,
                      source=f"video fayl: {os.path.basename(yol)}",
                      process_fps=fps, tracker_mode=p['tracker'])

        t0 = datetime.strptime('2026-12-03 09:00:00', '%Y-%m-%d %H:%M:%S').timestamp()
        scale = VIEW_W / float(info['width'])

        with ish.lock:
            ish.holat = 'ishlayapti'
            ish.jami_kadr = max(1, int(info['duration'] * fps))
            ish.video_w, ish.video_h = int(info['width'] * scale), int(info['height'] * scale)

        # Natijali video (talab: "videosini yuklab olsa bo'lishi kerak")
        import subprocess
        from kamera.overlay import draw_frame, hisob_matni, font as _of
        vw = max(2, int(info['width'] * scale) // 2 * 2)
        vh = max(2, int(info['height'] * scale) // 2 * 2)
        nat_yol = os.path.join(out_dir, 'belgilangan.mp4')
        enc = subprocess.Popen(
            ['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
             '-s', f'{vw}x{vh}', '-framerate', str(fps), '-i', '-',
             '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '23',
             '-movflags', '+faststart', nat_yol], stdin=subprocess.PIPE)
        vft, vft_sm = _of(max(11, vh // 45)), _of(max(10, vh // 55))

        wall = time.time()
        n = 0
        oldin = 0
        for img in iter_frames(yol, info['width'], info['height'], fps):
            an.process(img, t0 + n / float(fps))
            n += 1
            jpg, qutilar = _draw(img, an, an.frame, scale)
            try:
                fr = draw_frame(img, an, an.frame, scale=scale,
                                ft=vft, ft_sm=vft_sm, sarlavha=hisob_matni(an))
                if fr.size != (vw, vh):
                    fr = fr.resize((vw, vh), Image.BILINEAR)
                enc.stdin.write(fr.convert('RGB').tobytes())
            except (BrokenPipeError, ValueError):
                pass

            yangi = []
            for e in an.log.events[oldin:]:
                yangi.append(f"#{e.track_id} {e.obj} {e.category}/{e.gender}")
            oldin = len(an.log.events)

            with ish.lock:
                ish.kadrlar.append(jpg)
                ish.belgi.append(dict(kadr=n, qutilar=qutilar, yangi=yangi,
                                      sanoq=len(an.log.events)))
                ish.kadr = n
                ish.kadr_s = n / max(1e-6, time.time() - wall)

        try:
            enc.stdin.close()
            enc.wait(timeout=120)
        except Exception:
            pass

        fayllar = an.finish()
        if os.path.exists(nat_yol):
            fayllar['belgilangan.mp4'] = nat_yol
        hod = []
        for e in sorted(an.log.events, key=lambda x: x.ts):
            fp = '' if e.female_prob != e.female_prob else f'{e.female_prob:.3f}'
            sr = ('' if e.stature_ratio != e.stature_ratio
                  else f'{e.stature_ratio:.3f}')
            hod.append(dict(vaqt=datetime.fromtimestamp(e.ts).strftime('%H:%M:%S'),
                            trek=e.track_id, obyekt=e.obj, toifa=e.category,
                            jins=e.gender, ishonch=f'{e.confidence:.2f}',
                            jins_ehtimol=fp, boy_nisbat=sr,
                            boy_m=('' if e.height_m != e.height_m
                                   else f'{e.height_m:.2f}'),
                            tezlik=('' if e.speed_ms != e.speed_ms
                                    else f'{e.speed_ms:.2f}'),
                            yosh_manba=e.age_source,
                            chiziq=e.line, yonalish=e.direction))

        xulosa = {}
        xpath = os.path.join(out_dir, 'xulosa.csv')
        if os.path.exists(xpath):
            import csv
            with open(xpath, encoding='utf-8-sig') as f:
                for row in csv.reader(f):
                    if len(row) == 2 and row[0] != 'parametr':
                        xulosa[row[0]] = row[1]

        sp = an.engine.stature
        boy = None
        if sp is not None:
            boy = dict(ready=sp.ready, treklar=sp.n_tracks,
                       sifat=None if sp.fit_quality != sp.fit_quality
                             else round(sp.fit_quality, 3),
                       shubhali=sp.suspect,
                       sabab=sp.suspect_reason or (
                           '' if sp.ready else sp.verdict(0.5, 0.1).reason),
                       topildi=sum(1 for e in an.log.events
                                   if e.age_source == 'geometriya'))

        m = an.engine.metrics
        yer = None
        if m is not None and m.use_ground:
            g = m.ground
            fs = sorted(c.free_speed_ms for c in m.crossings if c.free_speed_ms)
            hs = [c.height_m for c in m.crossings if c.height_m]
            yer = dict(
                izoh=m.ground_note,
                tayyor=g is not None,
                kamera_m=None if g is None else round(g.cam_height_m, 1),
                fov=None if g is None else round(g.fov_h_deg, 1),
                manba='' if g is None else g.f_source,
                tezlik_ort=round(sum(fs) / len(fs), 2) if fs else None,
                tezlik_15=round(m.percentile(fs, 0.15), 2) if fs else None,
                sekin=sum(1 for x in fs if x < 1.0),
                n_tezlik=len(fs),
                boy_min=round(min(hs), 2) if hs else None,
                boy_maks=round(max(hs), 2) if hs else None,
                chuqurlik=round(sum(c.depth_share for c in m.crossings
                                    if c.depth_share is not None)
                                / max(1, sum(1 for c in m.crossings
                                             if c.depth_share is not None)), 2)
                if any(c.depth_share is not None for c in m.crossings) else None)

        with ish.lock:
            ish.boy = boy
            ish.yer = yer
            ish.hodisalar = hod
            ish.xulosa = xulosa
            ish.fayllar = {k: os.path.relpath(v, ROOT) for k, v in fayllar.items()}
            ish.natija_video = ('belgilangan.mp4'
                                if 'belgilangan.mp4' in fayllar else '')
            ish.holat = 'tayyor'
    except Exception as e:
        with ish.lock:
            ish.holat = 'xato'
            ish.xato = f'{type(e).__name__}: {e}'
        traceback.print_exc()


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path in ('/', '/index.html'):
                with open(os.path.join(HERE, 'index.html'), 'rb') as f:
                    return self._send(200, f.read(), 'text/html; charset=utf-8')

            if u.path == '/api/videolar':
                return self._send(200, json.dumps(
                    [{k: v for k, v in d.items() if k != 'yol'} for d in VIDEOS]))

            if u.path == '/api/holat':
                ish = ISH['joriy']
                if ish is None:
                    return self._send(200, json.dumps(dict(holat='yoq')))
                s = ish.snapshot()
                # belgi ro'yxati katta — faqat so'ralgan oynani yuboramiz
                frm = int(q.get('belgidan', ['0'])[0])
                s['belgi'] = s['belgi'][frm:]
                s['belgidan'] = frm
                return self._send(200, json.dumps(s))

            if u.path == '/api/kadr':
                ish = ISH['joriy']
                i = int(q.get('n', ['0'])[0])
                if ish is None:
                    return self._send(404, b'yoq', 'text/plain')
                with ish.lock:
                    if i < 0 or i >= len(ish.kadrlar):
                        return self._send(404, b'yoq', 'text/plain')
                    jpg = ish.kadrlar[i]
                self.send_response(200)
                self.send_header('Content-Type', 'image/jpeg')
                self.send_header('Content-Length', str(len(jpg)))
                self.send_header('Cache-Control', 'public, max-age=3600')
                self.end_headers()
                return self.wfile.write(jpg)

            if u.path == '/api/fayl':
                # Natija fayllarini yuklab olish (CSV va belgilangan video).
                # Faqat JORIY yurish chiqargan fayllar beriladi — boshqa
                # hech qanday yo'l ochilmaydi.
                ish = ISH['joriy']
                nom = q.get('nom', [''])[0]
                if ish is None:
                    return self._send(404, b'yoq', 'text/plain')
                with ish.lock:
                    nisbiy = dict(ish.fayllar).get(nom)
                if not nisbiy:
                    return self._send(404, b'yoq', 'text/plain')
                yo_l = os.path.join(ROOT, nisbiy)
                if not os.path.exists(yo_l):
                    return self._send(404, b'yoq', 'text/plain')
                ctype = (mimetypes.guess_type(yo_l)[0]
                         or 'application/octet-stream')
                with open(yo_l, 'rb') as f:
                    data = f.read()
                self.send_response(200)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Content-Disposition',
                                 f'attachment; filename="{os.path.basename(nom)}"')
                self.end_headers()
                return self.wfile.write(data)

            return self._send(404, json.dumps(dict(xato='yo‘q')))
        except BrokenPipeError:
            pass
        except Exception as e:
            traceback.print_exc()
            self._send(500, json.dumps(dict(xato=str(e))))

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != '/api/tahlil':
            return self._send(404, json.dumps(dict(xato='yo‘q')))
        ln = int(self.headers.get('Content-Length') or 0)
        p = json.loads(self.rfile.read(ln) or b'{}')
        oldingi = ISH['joriy']
        if oldingi is not None and oldingi.snapshot()['holat'] == 'ishlayapti':
            return self._send(409, json.dumps(dict(xato='tahlil hali tugamadi')))
        ish = Ish(p)
        ISH['joriy'] = ish
        threading.Thread(target=yurgiz, args=(ish,), daemon=True).start()
        return self._send(200, json.dumps(dict(ok=True)))


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8787)
    ap.add_argument('--host', default='127.0.0.1')
    a = ap.parse_args(argv)
    for v in VIDEOS:
        p = os.path.join(ROOT, v['yol'])
        print(('  ✅ ' if os.path.exists(p) else '  ❌ ') + v['yol'])
    srv = Server((a.host, a.port), H)
    print(f"\n  Chorraha Ko'zi — http://{a.host}:{a.port}\n")
    srv.serve_forever()


if __name__ == '__main__':
    main()
