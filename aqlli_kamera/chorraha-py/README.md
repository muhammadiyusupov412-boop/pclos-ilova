# chorraha-py

«Chorraha Ko'zi» Android ilovasining **Python oynasi**.

Maqsad: mantiqni Python'da ishlab chiqish va o'lchash, keyin tayyor bo'lgach
Kotlin'ga ko'chirish. Shuning uchun bu kod "pythonchasiga chiroyli" emas —
u ataylab **Kotlin tuzilmasining 1:1 nusxasi**.

---

## Talablar bo'yicha holat

Buyurtma: «chorrahadan kesib o'tayotgan piyodalarni yosh guruhlariga va
jinsga ajratib sanashi kerak, ma'lumotini va videosini yuklab olsa bo'lishi
kerak».

| talab | holat | izoh |
|---|---|---|
| Kesib o'tganlarni sanash | ✅ | chiziq kesish; F1 0.80 → **0.91** (`--tile 2`) |
| Jinsga ajratish | ✅ | model AUC **0.989**; javob qamrovi 78% → **100%** |
| Yosh guruhlariga ajratish | ⚠ **qisman** | `bola` — ✅ geometriyadan (aniqlik 99%); `keksa` — ❌ ishlamaydi |
| Ma'lumotni yuklab olish | ✅ | 7 ta CSV/TXT, brauzerdan ham yuklanadi |
| Videoni yuklab olish | ✅ | `--video` yoki brauzerdagi tugma |

**Keksani aniqlash haqida ochiq gap.** PA-100K modelining yosh boshi amalda
ishlamaydi: 30 ta sinov kropida `bola` chiqishi hech qachon 0.143 dan
oshmadi, `keksa` uchun AUC 0.54 (tanga tashlash bilan bir xil). Bolani
geometriya qutqardi — bola kattalardan **past**, buni o'lchash mumkin. Keksa
esa kattalar bilan bir xil bo'yda, shuning uchun geometriya ham yordam
bermaydi. Buning o'rniga **yurish tezligi** o'lchanadi (HCM ham aynan shuni
so'raydi), lekin sekin yurishni «keksa» deb atash noto'g'ri bo'lardi.

Shu uchta narsa hali qolgan:
1. **Haqiqiy chorraha videosi** — hozirgi hamma sahna sun'iy.
2. **Android Studio loyihasi** — Kotlin'ga ko'chirish uchun.
3. «Bir ishlab, bir ishlamay qolishi» — sababini aniqlash uchun ilovaning
   o'zi yoki u yiqilgan videoning kerak.

---

## Nega shunday

Telefonda parametr sozlab bo'lmaydi. Har bir tajriba uchun qayta kompilyatsiya,
qayta o'rnatish, qayta suratga olish kerak — bir tajriba 15–20 daqiqa.

Python'da o'sha tajriba **20–40 soniya**. Bugungi barcha o'lchovlar (tiling 2×2
va 3×3, to'rtta model, jins chegaralari, tracker variantlari) shu tufayli
chiqdi — telefonda ularning birortasi ham qilinmasdi.

```
TELEFON (Kotlin)              KOMPYUTER (Python)
ma'lumot yig'ish              tahlil va tekshirish
─────────────────             ──────────────────
kamera, real vaqt             soatlab videoni tez qayta ishlash
joyida ko'rish                parametr sozlash
CSV yozish                    qayta hisoblash — qayta suratga olmasdan
        └──── bir xil ikkala ONNX model ────┘
```

---

## Ko'chirish intizomi ⚠

Oxirida Kotlin'ga qaytarish **mexanik tarjima** bo'lishi uchun qoidalar:

1. **Bir xil nom.** `CountingEngine.process()` -> `CountingEngine.process()`.
   Python uslubidagi `snake_case` faqat metod ichida.
2. **Bir xil fayl.** Har bir `.py` bitta `.kt` ga to'g'ri keladi (pastdagi jadval).
3. **Bir xil tartib.** Parametrlar tartibi va standart qiymatlari aynan.
4. **Izohda manba.** Har bir klass ustida `Kotlin: class ...` qatori turadi.
5. **Farqni belgilash.** APK da yo'q narsa izohda `APK da YO'Q` deb yoziladi.

---

## Fayllar xaritasi

| Kotlin (ilova) | Python (bu yerda) | Holati |
|---|---|---|
| `core/Box.kt`, `Pt.kt` | `kamera/core/box.py` | ✅ to'liq |
| `core/Detection.kt` | `kamera/core/detection.py` | ✅ to'liq |
| `core/Coco.kt` | `kamera/core/coco.py` | ✅ to'liq |
| `core/Attr.kt` | `kamera/core/attr.py` | ✅ to'liq + barqarorlik |
| `core/Track.kt` | `kamera/core/track.py` | ✅ to'liq |
| `core/Tracker.kt` | `kamera/core/tracker.py` | ✅ to'liq + Re-ID rejimi |
| `core/LineCounter.kt` | `kamera/core/line_counter.py` | ✅ to'liq |
| `core/CountEvent.kt` | `kamera/core/count_event.py` | ✅ + `female_prob` |
| `core/SessionLog.kt` | `kamera/core/session_log.py` | ✅ to'liq |
| `core/CountingEngine.kt` | `kamera/core/counting_engine.py` | ✅ to'liq |
| `core/Summary.kt` | `kamera/core/summary.py` | ✅ to'liq |
| `core/StudyMetrics.kt` | `kamera/core/study_metrics.py` | ⚠ **qisman** |
| `Detector.kt` + `TiledDetect.kt` | `kamera/detector.py` | ✅ to'liq |
| `AttrClassifier.kt` | `kamera/attr_classifier.py` | ✅ + xato ko'rsatish |
| `Analyzer.kt` | `kamera/analyzer.py` | ✅ to'liq |
| `RunConfig.kt` | `kamera/run_config.py` | ✅ + `tile_grid` |
| `SiteSetup.kt` | `kamera/site_setup.py` | ✅ to'liq |
| — | `kamera/core/matcher.py`, `appearance.py` | yangi (Re-ID) |
| — | `kamera/core/stature.py` | yangi (bo'y orqali yosh) |
| — | `kamera/core/ground.py` | yangi (yer tekisligi: metr va m/s) |
| — | `kamera/overlay.py` | yangi (belgilangan video — talab shunday edi) |
| — | `kamera/cli.py` | yangi (video -> CSV + MP4) |
| — | `veb/` | yangi (brauzer interfeysi, ko'chirilmaydi) |

⚠ `StudyMetrics` (PET, tezlik, kutish) APK dan **to'liq ocholmadi** — u eng
katta modul (1623 buyruq) va kutish zonasi mantiqi dekompilyatsiyadan aniq
o'qilmadi. Hozirgi versiya CSV sarlavhalariga qarab qayta qurilgan. Raqamlarini
ilova chiqargani bilan solishtirib tekshiring — qolgan 19 ta modul kabi
tasdiqlanmagan. Xususan:

* `kutish_s` faqat piyoda to'xtab turgan bo'lsa to'ladi (`WAIT_SPEED_EPS`
  chegarasi taxminiy).
* ~~`tezlik_m_s` = `--crosswalk-m` / o'tish vaqti~~ — **tuzatildi**: endi
  tezlik yer tekisligidan haqiqiy metrda hisoblanadi va qo'lda o'lchash
  shart emas («Tezlik va masofa» bo'limiga qarang). `--crosswalk-m`
  berilsa, eski hisob ham yoziladi.
* PET konflikti transport sanalmagan bo'lsa ham yozilishi mumkin — trek
  kadrda bo'lsa yetarli, sanash chizig'ini kesishi shart emas. Yaqinlik
  endi piksel emas, **metr** bilan o'lchanadi (`masofa_m` ustuni).
* Hodisa hisoblash ketma-ketligi ham o'zgardi: tezlik chiziq kesilgan
  paytda emas, **sessiya oxirida** hisoblanadi — bo'y chizig'i (demak yer
  tekisligi) faqat o'shanda tayyor bo'ladi.

---

## Ishga tushirish

Eng oson yo'l — hammasini bir buyruq tayyorlaydi va sinab ko'radi:

```bash
./boshlash.sh
```

Qo'lda qilmoqchi bo'lsangiz:

```bash
sudo apt install ffmpeg              # video o'qish va yozish uchun
python3 -m venv .venv
.venv/bin/pip install -r talablar.txt

# modellar `modellar/` papkasida bo'lishi kerak (zip ichida bor):
#   yolo11n_416.onnx, pa100k_attr.onnx

# videoni tahlil qilish
.venv/bin/python -m kamera.cli video.mp4 --out natija/ \
    --site "Amir Temur – Navoiy" --fps 10 --tile 2 --tracker plus \
    --crosswalk-m 14 --speed-dist-m 20 --start "2026-05-12 09:00:00"
```

Chiqishi ilovaniki bilan bir xil — 7 ta fayl:

| fayl | nima |
|---|---|
| `hodisalar.csv` | har bir kesib o'tish: vaqt, trek, yosh, jins, ishonch |
| `intervallar.csv` | 15 daqiqalik jamlanmalar, foizlari bilan |
| `xulosa.csv` | butun sessiya xulosasi (HCM ko'rsatkichlari ham) |
| `malumot.txt` | sozlamalar va chiziq koordinatalari |
| `piyoda_otish.csv` | kutish, o'tish vaqti, yurish tezligi |
| `transport_tezlik.csv` | har bir transportning tezligi (km/soat) |
| `konfliktlar.csv` | PET konfliktlari va xavf darajasi |

⚠ Oxirgi uchtasi `StudyMetrics` dan — qisman qayta qurilgan modul (pastga qarang).

`--video` berilsa sakkizinchi fayl — `belgilangan.mp4`. Talab aynan shunday
edi: «ma'lumotini **va videosini** yuklab olsa bo'lishi kerak». `RunConfig`
da `record_video` maydoni bor edi, lekin uni hech kim ishlatmasdi — video
chiqarish umuman amalga oshirilmagan edi (`kamera/overlay.py`).

Asosiy bayroqlar:

| bayroq | nima |
|---|---|
| `--tile 2` | 2×2 tiling — uzoqdagi piyodalar (F1 0.80 → 0.91) |
| `--tracker plus` | Re-ID tracker — trek bo'linishini kamaytiradi |
| `--video FAYL` | **belgilangan videoni yozadi** (ramkalar, ID, yosh/jins, sanoq) |
| `--masofa "x1,y1,x2,y2,m"` | yerdagi ikki nuqta va haqiqiy masofa — tezlik aniqligini keskin oshiradi |
| `--fov 65` | kameraning ko'rish burchagi (`--masofa` bo'lmasa) |
| `--line "nom;x1,y1;x2,y2;piyoda"` | o'z sanash chizig'ingiz (normallashgan 0..1) |
| `--limit N` | faqat N kadr — tez sinash uchun |
| `--ilova-rejimi` | APK bilan aynan bir xil mantiq (hamma kuchaytirish o'chadi) |

---

## Jins: model kuchli, agregatsiya zaif edi

Yoshning aksi. Qo'lda yorliqlangan 19 ta haqiqiy krop ustida (`tests/
jins-yorliq.tsv`, har biri ko'z bilan tekshirilgan — rasm, tarixiy foto va
ko'cha piyodasiga o'xshamaganlari chiqarib tashlangan):

| | |
|---|---|
| Ajratish qobiliyati (AUC) | **0.989** |
| 0.5 chegarasida | 19 tadan **18 tasi to'g'ri** |
| Erkaklar o'rtachasi | 0.177 |
| Ayollar o'rtachasi | 0.906 |
| Flip-TTA | yordam bermadi (AUC 0.977) |

Ya'ni **model erkak/ayolni yaxshi ajratadi.** Muammo undan keyin edi.

### Shovqinning asl sababi: uzoqlik

Bir xil odamni turli o'lchamda modelga berib ko'rdim:

| krop balandligi | aniqlik | ayollar o'rtachasi |
|---|---|---|
| 240 px | 88% | 0.843 |
| 140 px | 84% | 0.792 |
| 90 px | 89% | 0.747 |
| 70 px | 84% | 0.731 |
| **55 px** | **63%** | 0.661 |
| **40 px** | **63%** | 0.560 |

Krop kichraygani sari javob 0.5 ga tortiladi va 60 px dan past tushganda
model amalda **taxmin qila boshlaydi**.

Bitta odamning javobi o'lchamlar bo'yicha **0.318** ga tebranadi — lekin
faqat katta kroplar (≥140 px) olinsa **0.105**. Demak men avval o'lchagan
"0.439 tarqoqlik" odamning noaniqligi emas, **uzoqlikning** natijasi edi.

### Eski tekshiruvim alomatni davolagan

Men qo'shgan "tarqoqlik > 0.30 bo'lsa noaniq" qoidasi **butun trekni rad
etardi** — holbuki o'sha trekdagi katta kroplar to'g'ri javob berardi.

95 ta real trek ketma-ketligida o'lchandi:

| usul | javob berdi | aniqlik | **to'g'ri javob** |
|---|---|---|---|
| ilovadagidek (0.45/0.55) | 92% | 82% | 71 |
| tarqoqlik tekshiruvi (eski) | 88% | 82% | 69 |
| oddiy o'rtacha, 0.5 | 100% | 77% | 73 |
| og'irlik h² | 100% | 81% | 77 |
| eng katta 2 krop | 100% | 83% | **79** |
| **eng katta 2 + 60 px pol** | **80%** | **86%** | 65 |

"Eng katta 2 krop" eng ko'p to'g'ri javob beradi, lekin 60 px dan kichik
odamlarga ham javob beradi — u yerda model 63% aniq. Siz "farqlay olmasa
noaniq bo'lsa ham bo'ladi" deganingiz uchun **pol qo'yildi**: juda uzoqdagi
odam `noaniq` bo'ladi, taxmin qilinmaydi.

### Yangi qoida

1. Jins **eng katta 2 ta kesimning** o'rtachasidan olinadi
2. Eng katta kesim **60 px** dan kichik bo'lsa — `noaniq`
3. O'lik tasma **yo'q**, chegara 0.5 (o'lchangan: tasma to'g'ri javoblarni yo'qotadi)
4. Tarqoqlik endi **rad etmaydi**, faqat CSV ga yoziladi

### Namuna qachon olinadi

APK 5 ta namuna olgach **to'xtaydi**. Odam kameraga yaqinlashayotgan bo'lsa,
hammasi eng kichik kroplardan olinadi — model eng yomon ishlaydigan joydan.

Endi 5 ta to'lgach ham kuzatiladi, lekin model **faqat hozirgi ramka
saqlanganlarning eng kichigidan kattaroq bo'lsa** chaqiriladi — ya'ni
qo'shimcha hisob deyarli yo'q, namunalar esa yaxshilanadi.

O'lchangan (90 kadrlik trek): 60→240 px yo'lda "birinchi 5" 84%,
"eng katta 5" **89%**.

### Natija

| sahna | eski | yangi |
|---|---|---|
| Ground-truth (tiling) | jins aniqlangan **2** | **5** |
| Bo'y sahnasi | javob berildi 78% | **100%** |
| Olomon | javob berildi 100% | 100% |

```bash
.venv/bin/python tools/jins-olchov.py     # AUC, chegara, TTA
.venv/bin/python tools/jins-olcham.py     # krop o'lchami ta'siri
.venv/bin/python tools/jins-trek.py       # agregator variantlari
.venv/bin/python tools/jins-namuna.py     # namunani qachon olish
.venv/bin/python tools/jins-qamrov.py     # sahnalarda qamrov
```

---

## Yosh: model ishlamaydi, geometriya ishlaydi

### O'lchangan muammo

PA-100K ning yosh boshi (19/20/21-indekslar) **amalda doimiy "kattalar"
qaytaradi**:

| sinov | natija |
|---|---|
| Sahnalardan 155 ta krop | 155/155 "kattalar" |
| Haqiqiy **bola** rasmlaridan 19 ta krop | **0 tasi** "bola" (16 kattalar, 3 keksa) |
| Haqiqiy **keksa** rasmlaridan 11 ta krop | **0 tasi** "keksa" |
| `bola` chiqishining eng yuqori qiymati (30 krop) | **0.143** — hech qachon 0.5 dan oshmagan |
| Eng yuqori `keksa` ballari (0.834, 0.834, 0.686) | uchalasi ham **bolalarga** berilgan |

Ajratish qobiliyati (ROC-AUC, bola rasmlari vs keksa rasmlari):

```
child          0.627   zaif
elderly        0.541   yo‘q
child-elderly  0.517   yo‘q
```

AUC ≈ 0.5 bo'lsa **chegarani surish ham, kalibrlash ham yordam bermaydi** —
prior'ga bo'lish monoton amal, u ROC egri chizig'ini o'zgartirmaydi, faqat
unda boshqa nuqtaga ko'chiradi.

Sinov rasmlari Wikimedia Commons dan (erkin litsenziya, `tests/yosh-rasmlar/
MANBA.tsv`). Cheklov: n kichik va guruh yorliqlari shovqinli — «bolalar
o'ynayotgan» rasmda kattalar ham bor. Shuning uchun hal qiluvchi dalil AUC
emas, balki `bola` chiqishi aniq ko'rinib turgan bolalarda ham 0.143 dan
oshmagani.

```bash
.venv/bin/python tools/yosh-olchov.py      # sahnalarda taqsimot
.venv/bin/python tools/yosh-sinov-rasm.py  # sinov rasmlarini yuklaydi
.venv/bin/python tools/yosh-sinov.py       # bola/keksa rasmlarida sinov
.venv/bin/python tools/yosh-ajratish.py    # AUC
```

### Yechim: bo'yni sahna geometriyasidan o'lchash

`kamera/core/stature.py` — yoshni **tasvirdan emas, geometriyadan** oladi.

Kamera qo'zg'almas, odamlar bitta tekislikda yuradi. Shunda bo'yi *H* metr
bo'lgan odamning piksel balandligi oyoq nuqtasining kadr qatoriga chiziqli
bog'liq:

```
piksel_balandlik(y) = (a·y + b) · (H / 1.70)
```

Ko'p piyoda kuzatib `a` va `b` ni moslaymiz — bu o'rtacha **kattalar**
chizig'i. Undan sezilarli past bo'lgan odam bola:

```
nisbat = kuzatilgan_balandlik / kutilgan_kattalar_balandligi(y)
```

**Kalibrlash kerak emas** — chiziq piyodalarning o'zidan moslanadi.

Mustahkamligi:
* **Takroriy-median (Siegel) regressiyasi** — namunalarning 50% i chetdan
  chiqsa ham chiziq buzilmaydi
* **Takroriy tozalash** — bolalar chiqarib tashlanib qayta moslanadi
  (ularsiz chiziq 6% past chiqardi va chegaradagi bolalar qo'ldan ketardi)
* **Kesilgan ramkalar** (kadr chetiga tegib turgan) moslashda ishlatilmaydi
* **Ikki tomonlama qo'riqchi** — 40% dan ko'pi past yoki 25% dan ko'pi
  haddan baland chiqsa, kalibrlash noto'g'ri deb belgilanadi va **baho
  umuman berilmaydi**

### Chegara o'lchab tanlandi

30 ta simulyatsiya, har birida 20 kattalar (bo'y tarqoqligi 4.5%) + 8 bola
(1.10–1.55 m):

| chegara | ≈bo'y | aniqlik | to'liqlik | F1 | <1.3 m to'liqlik |
|---|---|---|---|---|---|
| 0.78 | 1.33 m | 100.0% | 47% | 0.64 | 95% |
| 0.82 | 1.39 m | 100.0% | 60% | 0.75 | 99% |
| **0.86** | **1.46 m** | **98.9%** | **76%** | **0.86** | **99%** |
| 0.90 | 1.53 m | 91.4% | 85% | 0.88 | 99% |
| 0.94 | 1.60 m | 85.0% | 78% | 0.81 | 80% |

**0.86 tanlandi.** 0.90 da F1 bir oz yuqori, lekin aniqlik 91% ga tushadi —
chorraha tadqiqotida kattalarni bola deb ko'rsatish xulosani buzadi.

### Uchidan-uchiga sinov

`tests/sahna-boy` — perspektivasi **to'g'ri** sahna (boshqa sahnalarda odam
yaqinlashganda kattalashmaydi, shuning uchun ular yaramaydi). 16 aktyor,
ulardan 3 tasi bola (1.20 / 1.30 / 1.45 m).

```bash
.venv/bin/python tests/scene_boy.py          # sahnani quradi
.venv/bin/python tools/boy-oxirigacha.py --tile 2
.venv/bin/python tools/boy-sinov.py          # simulyatsiya
```

Natija:

| | |
|---|---|
| Moslangan chiziq sifati | 0.015–0.022 (median nisbiy xato) |
| **Kattalarni bola deb belgilash** | **0 ta — hech bir yurgizishda** |
| 1.20 m bola | topildi (nisbat 0.717) |
| 1.45 m bola | chegarada — ba'zi yurgizishda topildi (0.847), ba'zisida yo'q (0.869) |
| 1.30 m bola | quvur uni **umuman sanamadi** (aniqlash/kuzatish kamchiligi, geometriyaga aloqasi yo'q) |

### Nimani qila olmaydi — ochiq aytilgan

* **O'smir (1.55 m dan yuqori) topilmaydi.** 13 yoshli bola kattalar bilan
  bir xil bo'yda. Bu fizikaning cheklovi, kodning kamchiligi emas.
* **Keksani na model, na geometriya ayta oladi.** Keksaning bo'yi kattalarnikidek.
  Hozircha `keksa` ustuni **har doim 0** — va bu rost javob, soxtasidan yaxshi.
* **Qiya kamera yoki notekis yer** chiziqni buzadi. `fit_quality` buni ko'rsatadi.
* **Olomonning yarmidan ko'pi bola bo'lsa** usul ishlamaydi — qo'riqchi buni
  tutadi va baho bermaydi.

### CSV da

Ikkita yangi ustun: `boy_nisbat` (xom nisbat — o'z chegarangizni qo'llash
uchun) va `yosh_manba` (`model` | `geometriya`). Shu tufayli har bir
qatorning yoshi qayerdan kelgani ko'rinadi.

```bash
--boysiz                # geometriyani o'chirish (ilovadagidek)
--bola-nisbat 0.90      # chegarani o'zgartirish
```

---

## Tezlik va masofa: qo'lda o'lchashdan xalos bo'lish

### Muammo

Ilovada piyoda tezligi `crosswalk_len_m` ga, transport tezligi
`speed_dist_m` ga tayanadi — **ikkalasini ham foydalanuvchi ruletka bilan
o'lchab kiritishi kerak**. Kiritmasa `SiteSetup.study()` `None` qaytaradi va
butun `StudyMetrics` ishga tushmaydi: kutish vaqti ham, tezlik ham, PET
konfliktlari ham umuman hisoblanmaydi. Amalda hech kim o'lchamaydi, demak bu
ustunlar doim bo'sh.

### Yechim: bo'y chizig'ining o'zida kalibrlash yashiringan

`stature.py` allaqachon shu chiziqni o'rganadi:

```
piksel_balandlik(y) = a·y + b        (1.70 m odam uchun)
```

Teshikli kamera uchun bu chiziqning koeffitsiyentlari to'g'ridan-to'g'ri
ma'no beradi:

```
a  = 1.70 / h_kamera     ->   h_kamera = 1.70/a      (kamera balandligi, metr)
y₀ = −b/a                ->   ufq qatori
```

Shundan yer ustidagi har qanday nuqta:

```
chuqurlik   R = f · h_kam / (v − v₀)
yon siljish X = (u − u_markaz) · h_kam / (v − v₀)
```

**Eng muhim nuqta: X da fokus masofasi f QISQARADI.** Ya'ni kameradan yon
tomonga bo'lgan masofa f ni bilmasdan ham aniq chiqadi. Faqat chuqurlik f ni
talab qiladi.

### f ni qayerdan olish

| yo'l | aniqlik | nima kerak |
|---|---|---|
| `--masofa "x1,y1,x2,y2,m"` | eng aniq | sahnada **bitta** ruletka o'lchovi |
| piyodalardan yechish | ~4% (40+ piyoda) | hech narsa |
| `--fov 65` taxmini | o'lchandi: **44% xato** | hech narsa |

Piyodalardan yechish g'oyasi: ko'ndalang yurgan odamning tezligi f dan
qat'iy nazar to'g'ri chiqadi, kameraga qarab yurganiniki esa f ga
proporsional xato bo'ladi. Lekin **o'rtacha piyoda tezligi yurish
yo'nalishiga bog'liq emas**. Shuning uchun f shunday tanlanadi:
o'lchangan tezlik trekning chuqurlik ulushiga bog'liq bo'lmasin.

Nechta piyoda kerak (`tools/fokus-olchov.py`, haqiqiy f = 1800 px):

| piyoda | f xatosi (median) | 90% |
|---|---|---|
| 10 | 8.2% | 26% |
| 40 | 3.9% | 12% |
| 160 | 2.7% | 5.5% |
| 320 | 2.4% | 4.8% |

Ramka titrashi 1 px bo'ladimi, 3 px bo'ladimi — deyarli farq qilmaydi.

**Ishlamagan urinish.** Avval «piyoda bir tekis yuradi» shartidan f ni
yechmoqchi bo'ldim. Ishlamadi, va nega ishlamasligi muhim: to'g'ri chiziqda
bir tekis yurgan odamning yo'li chuqurlik o'qi cho'zilganda ham to'g'ri
chiziq va bir tekis tezlik bo'lib qoladi. Ya'ni **bitta trekdan f
printsipial ravishda chiqmaydi**. Aniq yo'llarda sinaganda usul to'g'ri
«yechilmadi» dedi; shovqinli yo'llarda esa tasodifiy javob berardi
(1800 o'rniga 410) — bu yanada yomon. Shart populyatsiya darajasida bo'lishi
kerak ekan.

### Chiziq qiyaligini aniqlash ham yaxshilandi

Tezlik `h_kamera = 1.70/a` ga to'g'ridan-to'g'ri proporsional — qiyalikdagi
5% xato tezlikda ham 5% xato. Eski usul har trekdan bitta nuqta olib
hammasiga chiziq o'tkazardi, lekin odamlarning bo'yi har xil (σ ≈ 7 sm) va
bu qiyalikni chayqatardi.

Yangi usul: **bitta odamning ichida** qiyalik uning bo'yiga bog'liq emas.
Ikki kuzatuvdan ufqni bo'yni bilmasdan yechib olish mumkin:

```
y₀ = (y₁·h₂ − y₂·h₁) / (h₂ − h₁)
```

Keyin masshtab populyatsiyadan olinadi. O'lchandi
(`tools/boy-chiziq-olchov.py`, h_kamera xatosi):

| piyoda | titrash | eski usul | yangi usul |
|---|---|---|---|
| 25 | 1 px | 3.1% | **0.7%** |
| 25 | 3 px | 2.4% | **0.8%** |
| 100 | 1 px | 2.8% | **0.4%** |
| 100 | 3 px | 2.4% | **0.5%** |

Shart: kuzatuvlar silliqlanishi va trekda balandlik kamida 1.3 marta
o'zgarishi. Faqat ko'ndalang yurgan odamda balandlik o'zgarmaydi — bunday
sahnada eski usulga qaytiladi (`fit_method` buni ko'rsatadi).

### Uchidan-uchiga o'lchov

`tests/scene_tezlik.py` — haqiqiy teshikli kamera bilan render qilingan
sahna: 16 piyoda, har birining bo'yi (m) va tezligi (m/s) aniq ma'lum,
ikkitasi ataylab sekin (0.80 va 0.85 m/s), bittasi bola (1.20 m).
`tools/yer-olchov.py` natijani ground-truth bilan solishtiradi:

| nima | natija |
|---|---|
| kamera balandligi | 7.24 m (haqiqiysi 7.0) — **3.5%** |
| **bo'y, metr** | o'rtacha xato **0.037 m**, maks 0.047 m |
| tezlik (f ma'lum) | median **0.8%**, o'rtacha 2.8% |
| tezlik (65° taxmini) | median 44% |
| sekin yuruvchini topish | 1 to'g'ri, 0 yolg'on, 0 o'tkazib yuborilgan |

**Bo'y f ga umuman bog'liq emas** — shuning uchun u hech qanday kalibrlashsiz
4 sm aniqlikda chiqadi. Tezlik esa f ga bog'liq.

### Amaliy tavsiya

Kamerani piyodalar yurish yo'nalishiga **ko'ndalang** qo'ying. O'lchovda
ko'ndalang yurgan Y5 aktyorining tezligi noto'g'ri f bilan ham **−2%** xato
berdi, chuqurlikda yurgan C1 esa −44%. CSV dagi `chuqurlik_ulushi` ustuni
har bir o'lchov uchun shu bog'liqlikni ko'rsatadi (0 = kalibrlashsiz aniq).

### Nima qo'shildi

`piyoda_otish.csv` ga: `boy_m`, `yurish_tezligi_m_s`, `yol_m`, `sekin`,
`chuqurlik_ulushi`. `konfliktlar.csv` ga: `masofa_m` (piksel yaqinligi
o'rniga haqiqiy metr). `hodisalar.csv` ga: `boy_m`, `tezlik_m_s`.
`xulosa.csv` ga: HCM piyoda fazasi (uzunlik / 15%-tezlik), sekin yuruvchilar
ulushi, kamera balandligi va ko'rish burchagi.

**Sekin yurish ≠ keksa.** HCM svetofor fazasini aynan 15%-tezlikdan
hisoblaydi, shuning uchun «sekin yuruvchilar ulushi» o'z-o'zidan kerakli
ko'rsatkich. Uni «keksa» deb atash mumkin emas — sekin yurishning sababi
yosh ham, yuk ham, bola yetaklash ham bo'lishi mumkin.

---

## Brauzerda ko'rish

```bash
./veb/ishga-tushir.sh          # http://127.0.0.1:8787
```

Har bir kadr ramkalar, trek ID lari va sanash chiziqlari bilan ko'rinadi;
yon tomonda sanoq, kesib o'tganlar ro'yxati va to'liq xulosa chiqadi.
Tiling, tracker, ishonch chegarasi va kadr tezligini o'zgartirib, farqni
darhol ko'rish mumkin.

Uchta video tayyor turadi:

| video | nima ko'rsatadi |
|---|---|
| Ilova sinagan video | emulyatordagi ilova aynan shuni tahlil qilgan |
| Ground-truth sahna | 6 piyoda, balandliklari 511…60 px — aniqlikni o'lchash |
| Bo'y sahnasi | 3 bola (1.20/1.30/1.45 m), perspektivasi to'g'ri |
| Olomon sahnasi | 10 piyoda — trek bo'linishi va Re-ID farqi |

⚠ `KADR/S` ni videoning o'z tezligidan boshqasiga qo'ysangiz kadrlar tashlab
yuboriladi va natija `tests/bench.py` bilan mos kelmaydi. Video tanlanganda
to'g'ri qiymat o'zi qo'yiladi.

⚠ Bu interfeys **APK da yo'q** — faqat ishlab chiqish vositasi, Kotlin'ga
ko'chirilmaydi. Telefonda o'sha ishni `OverlayView` bajaradi.

---

## Tekshiruv

```bash
.venv/bin/python tests/test_core.py       # 103 ta birlik testi
.venv/bin/python tests/scene_app.py       # ilova sinagan videoni tiklaydi
.venv/bin/python tests/taqqos.py          # ilova natijasi bilan solishtiradi
.venv/bin/python tests/scene.py           # ground-truth sahnasi
.venv/bin/python tests/scene_boy.py       # bo'y sahnasi (3 bola)
.venv/bin/python tests/scene_tezlik.py    # tezlik sahnasi (m/s ma'lum)
.venv/bin/python tests/bench.py           # variantlarni o'lchaydi
.venv/bin/python tests/bench.py --crowd   # olomon sahnasi
```

O'lchov asboblari (`tools/`):

```bash
.venv/bin/python tools/yer-olchov.py          # bo'y metrda, tezlik m/s da
.venv/bin/python tools/fokus-olchov.py        # nechta piyoda kerak
.venv/bin/python tools/boy-chiziq-olchov.py   # chiziq qiyaligining ikki usuli
.venv/bin/python tools/jins-olchov.py         # jins boshi: AUC, chegara
.venv/bin/python tools/yosh-ajratish.py       # yosh boshi ishlaydimi
```

### Android ilovasi bilan solishtirish

APK Android emulyatorida ishga tushirilib, bir xil video tahlil qilindi.
Natija `tests/ilova-natijasi.md` da.

```bash
.venv/bin/python tests/taqqos.py
```

| | |
|---|---|
| Sanoq va yosh (6 ta ko'rsatkich) | **6/6 aynan bir xil** |
| Jins | 1 ta piyodada farq — pastga qarang |
| Vaqt belgilari | farq qiladi (ilova video vaqtini boshqacha xaritalaydi) |
| `ishonch` qiymati | ±0.03 (video dekodlashdagi farq) |

**Jinsdagi farq — tuzatish.** Avvalroq bu yerda "11/11 aynan bir xil" deb
yozilgandi. To'g'risi: 3-trekning xom `ayol` ehtimoli Pythonda **0.424**,
ilovada esa u 0.45–0.55 "o'lik tasmasi" ichiga tushgan. Mantiq bir xil,
chegara ustidagi raqam boshqa — video dekodlashdagi ~0.03 farq
(`ishonch` ham 0.94 vs 0.97).

Eski "11/11" men qo'shgan tarqoqlik tekshiruvi tufayli chiqqan edi: u
o'sha trekni `noaniq` qilib, ilovaning javobiga **tasodifan** mos kelgan.
Tarqoqlik tekshiruvi olib tashlangach, farq ko'rindi. `tests/taqqos.py`
endi sanoq/yosh va jinsni alohida hisoblaydi va bu farqni ataylab
ko'rsatadi.

### Ground-truth sahnasida (240 kadr, 6 piyoda)

| variant | TP | FP | FN | F1 | jins | treklar | kadr/s |
|---|---|---|---|---|---|---|---|
| ORIG (ilovadagidek) | 4 | 0 | 2 | 0.80 | 2 | 8 | 23.2 |
| + barqarorlik | 4 | 0 | 2 | 0.80 | 0 | 8 | 23.4 |
| + tiling 2×2 | 5 | 0 | 1 | **0.91** | 2 | 10 | 9.9 |
| + tiling + Re-ID | 5 | 0 | 1 | **0.91** | 2 | **6** | 10.3 |

Olomon sahnasi (10 piyoda): ORIG tracker **24 ta** trek yaratdi, Re-ID **14 ta**.

---

## APK dan farqlar

Hammasi o'lchov asosida qo'shilgan. Tafsilot:
`/home/xolid/chorraha-kuchaytirish/README.md`

| Qo'shildi | Nega |
|---|---|
| **2×2 tiling** (`--tile 2`) | Kadrda ~95 px dan kichik odam umuman aniqlanmaydi |
| **Re-ID tracker** (`--tracker plus`) | Trek bo'linishi 2 barobar kam |
| **Jins: eng katta 2 krop** | 55 px kropda model 63% aniq (taxmin), 140 px da 84–89% |
| **Namuna eng katta kroplardan** | APK 5 ta olib to'xtaydi — odam yaqinlashsa eng yomon kadrlar qoladi |
| **`jins_ehtimol` ustuni** | Xom ehtimol saqlanadi, chegarani tahlilda qo'llash mumkin |
| **Xato ko'rsatish** | APK da model yuklanmasa jimgina `null` qaytarardi |
| **Bo'y orqali yosh** | PA-100K yosh boshi 30 ta sinov kropida hech qachon «bola» demadi (AUC 0.63) |
| **Tenglikni hal qilish** | `classVotes` teng bo'lsa Kotlin HashMap va Python dict har xil javob berardi; endi eng kichik sinf yutadi (ikkala tomonda ham) |

### Eski bo'lim: jins barqarorligi (ENDI ESKIRGAN)

Quyidagi topilma to'g'ri edi, lekin **sababi noto'g'ri tushunilgandi**.
Tarqoqlikning manbai odam emas, krop o'lchami ekan — yuqoridagi
«Jins» bo'limiga qarang. Tarqoqlik tekshiruvi olib tashlandi.

Bitta va o'sha piyodaning 5 ta namunasi:

```
0.457, 0.441, 0.412, 0.187, 0.626      tarqoqlik 0.439
```

Model "aniq erkak" dan "aniq ayol" gacha qiymat berdi. Tarqoqlik butun qaror
oralig'idan (0.45–0.55 = 0.10) **to'rt barobar katta**.

Buni amalda ko'rdik: Android ilovasi `noaniq` dedi, bir xil mantiqli Python
nusxasi `erkak` dedi — **ikkalasi ham to'g'ri ishlagan holda**. O'rtacha
chegaraga shunchalik yaqin ediki, kadr tanlashdagi eng kichik farq javobni
o'zgartirib yubordi.

Shuning uchun: tarqoqlik `max_female_spread` (0.30) dan katta bo'lsa yoki
namuna 2 tadan kam bo'lsa — `noaniq`. Tanga tashlashdan yaxshiroq.
