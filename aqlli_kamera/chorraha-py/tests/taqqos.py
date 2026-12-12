"""Python oynasini Android ilovasining haqiqiy natijasi bilan solishtiradi.

    python3 tests/scene_app.py      # videoni tiklaydi
    python3 tests/taqqos.py         # tahlil qilib solishtiradi

IKKI REJIM tekshiriladi:
  1. `--ilova-rejimi` — APK dagi aynan o'sha mantiq (port sodiqligi)
  2. kuchaytirilgan rejim — ataylab boshqacha

MA'LUM FARQ (xato emas, hujjatlashtirilgan):
  3-trekning xom `ayol` ehtimoli Pythonda 0.424, ilovada esa u 0.45–0.55
  "o'lik tasmasi" ichiga tushgan. Ya'ni bir xil mantiq, lekin kirish
  raqami chegaraning ikki tomonida. Sabab — video dekodlashdagi kichik
  farq (ishonch ham 0.94 vs 0.97). Shuning uchun jins bo'yicha 1 ta
  piyodada farq bor; sanoq va yosh bo'yicha farq yo'q.
"""
import csv
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))

# Ilovaning haqiqiy chiqishi (tests/ilova-natijasi.md ga qarang)
APP = {
    'piyoda_jami': '2', 'piyoda_bola': '0', 'piyoda_kattalar': '2',
    'piyoda_keksa': '0', 'piyoda_noaniq': '0',
    'jins_erkak': '1', 'jins_ayol': '0', 'jins_noaniq': '1',
    'kattalar_erkak': '1', 'kattalar_ayol': '0', 'transport_jami': '0',
}

VIDEO = os.path.join(HERE, 'sahna-ilova', 'chorraha-test2.mp4')
OUT = os.path.join(HERE, '.natija', 'ilova-taqqos')


def yurgiz(out, qoshimcha):
    subprocess.run([sys.executable, '-m', 'kamera.cli', VIDEO, '--out', out,
                    '--site', 'Amir_Temur-Navoiy', '--fps', '10', '--tile', '1',
                    '--start', '1904-01-01 04:37:00'] + qoshimcha,
                   cwd=os.path.join(HERE, '..'), check=True,
                   stdout=subprocess.DEVNULL)
    got = {}
    with open(os.path.join(out, 'xulosa.csv'), encoding='utf-8-sig') as f:
        for row in csv.reader(f):
            if len(row) >= 2:
                got[row[0]] = row[1]
    return got


def main():
    if not os.path.exists(VIDEO):
        print(f"XATO: {VIDEO} yo'q. Avval: python3 tests/scene_app.py")
        return 2

    sodiq = yurgiz(OUT, ['--ilova-rejimi'])
    kuch = yurgiz(OUT + '-kuch', ['--tracker', 'plus'])

    # Sanoq va yosh — bu yerda farq BO'LMASLIGI kerak
    SANOQ = ['piyoda_jami', 'piyoda_bola', 'piyoda_kattalar', 'piyoda_keksa',
             'piyoda_noaniq', 'transport_jami']
    JINS = [k for k in APP if k not in SANOQ]

    print(f"{'parametr':<22} {'ILOVA':>7} {'SODIQ':>7} {'':3} {'KUCHLI':>7}")
    print('-' * 50)
    ok_s = ok_j = 0
    for k in SANOQ + JINS:
        v, p = APP[k], sodiq.get(k, '—')
        same = (str(p) == str(v))
        if k in SANOQ:
            ok_s += same
        else:
            ok_j += same
        print(f"{k:<22} {v:>7} {p:>7} {'✅' if same else '❌':<3} "
              f"{kuch.get(k, '—'):>7}")

    print(f"\nSANOQ va YOSH: {ok_s}/{len(SANOQ)}", end='')
    print('  — port sodiq' if ok_s == len(SANOQ) else '  — MUAMMO')
    print(f"JINS:          {ok_j}/{len(JINS)}")
    if ok_j < len(JINS):
        print("  Ma'lum farq: 3-trekning xom ehtimoli 0.424 (Python) —")
        print("  ilovada u 0.45–0.55 o'lik tasmasiga tushgan. Bir xil mantiq,")
        print("  chegara ustidagi raqam boshqa (video dekodlash farqi).")
        print("  Bu 1 ta piyoda, lekin 3 ta katakka ta'sir qiladi.")
    print("\nKUCHLI rejim ataylab boshqacha — o'lchovlar README da.")
    return 0 if ok_s == len(SANOQ) else 1


if __name__ == '__main__':
    raise SystemExit(main())
