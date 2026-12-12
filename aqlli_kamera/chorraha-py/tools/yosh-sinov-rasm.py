"""Wikimedia Commons dan erkin litsenziyali rasmlar yuklab, yosh boshini sinaydi.

    .venv/bin/python tools/yosh-sinov-rasm.py

Maqsad: model bola va keksani UMUMAN ajrata oladimi?
Hech qanday shaxsiy ma'lumot yuborilmaydi.
"""
import json
import os
import time
import sys
import urllib.parse
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'tests', 'yosh-rasmlar')
UA = 'chorraha-kozi-research/1.0'

SOROVLAR = {
    'bola': ['schoolchildren walking sidewalk 2019',
             'children playing playground park',
             'boy girl walking park summer'],
    'keksa': ['elderly woman walking cane park',
              'old man walking street photograph',
              'senior citizens walking outdoors'],
    'kattalar': ['pedestrians crossing street crosswalk',
                 'people walking city sidewalk daytime'],
    # ── jins sinovi: bitta odam, butun gavda, ko'chada ──
    'erkak': ['man walking street full length photograph',
              'businessman walking sidewalk suit',
              'young man standing street full body',
              'male pedestrian walking city'],
    'ayol': ['woman walking street full length photograph',
             'businesswoman walking sidewalk',
             'young woman standing street full body',
             'female pedestrian walking city'],
}
API = 'https://commons.wikimedia.org/w/api.php'


def _och(url, urinish=4):
    """Commons so'rov chegarasini hurmat qiladi: 429 bo'lsa kutib qayta uriniladi."""
    for k in range(urinish):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            return urllib.request.urlopen(req, timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or k == urinish - 1:
                raise
            time.sleep(5 * (k + 1))
    raise RuntimeError('urinishlar tugadi')


def qidir(sorov, n=6):
    q = urllib.parse.urlencode({
        'action': 'query', 'format': 'json', 'generator': 'search',
        'gsrsearch': f'filetype:bitmap {sorov}', 'gsrnamespace': 6,
        'gsrlimit': n, 'prop': 'imageinfo', 'iiprop': 'url|extmetadata',
        'iiurlwidth': 900})
    d = json.loads(_och(f'{API}?{q}'))
    out = []
    for p in (d.get('query', {}).get('pages') or {}).values():
        ii = (p.get('imageinfo') or [{}])[0]
        u = ii.get('thumburl') or ii.get('url')
        lic = (ii.get('extmetadata', {}).get('LicenseShortName', {})
                 .get('value', '?'))
        # thumburl oxirida ?utm_source=... bo'ladi — kengaytmani undan oldin olamiz
        keng = urllib.parse.urlparse(u or '').path.lower().rsplit('.', 1)[-1]
        if u and keng in ('jpg', 'jpeg', 'png'):
            out.append((p['title'], u, lic))
    return out


def main():
    jami = 0
    manba = []
    for guruh, sorovlar in SOROVLAR.items():
        d = os.path.join(OUT, guruh)
        os.makedirs(d, exist_ok=True)
        i = 0
        for s in sorovlar:
            try:
                natija = qidir(s)
            except Exception as e:
                print(f'  qidiruv xato ({s}): {e}')
                continue
            print(f'  "{s}" -> {len(natija)} ta')
            time.sleep(2.0)
            for title, url, lic in natija:
                i += 1
                yol = os.path.join(d, f'{i:02d}.jpg')
                if os.path.exists(yol):
                    continue
                try:
                    data = _och(url)
                except Exception as e:
                    print(f'  yuklash xato: {e}')
                    continue
                with open(yol, 'wb') as f:
                    f.write(data)
                time.sleep(1.5)                      # so'rov chegarasini hurmat qilamiz
                manba.append(f'{guruh}/{i:02d}.jpg\t{lic}\t{title}')
                jami += 1
        print(f'{guruh}: {i} ta')
    with open(os.path.join(OUT, 'MANBA.tsv'), 'w') as f:
        f.write('fayl\tlitsenziya\tmanba\n')
        f.write('\n'.join(manba) + '\n')
    print(f'\njami {jami} ta rasm -> {os.path.abspath(OUT)}')


if __name__ == '__main__':
    main()
