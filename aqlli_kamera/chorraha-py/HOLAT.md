# «Chorraha Ko'zi» — ishning holati

**Sana:** 2026-12-03

Bu hujjat talablar bo'yicha nima bajarilgani, nima bajarilmagani va nega
bajarilmaganini bir joyda ko'rsatadi. Har bir raqam o'lchangan — taxmin yo'q,
qaysi asbob bilan o'lchangani qavs ichida ko'rsatilgan.

---

## 1. Talablar bo'yicha holat

Buyurtma:

> «Bu programmaning maqsadi chorrahadan kesib o'tayotgan piyodalarni yosh
> guruhlariga va jinsga ajratib sanashi kerak va ma'lumotini va videosini
> yuklab olsa bo'lishi kerak.»

| # | Talab | Holat | Izoh |
|---|---|---|---|
| 1 | Kesib o'tganlarni sanash | ✅ bajarildi | aniqlik 100%, to'liqlik 67% → **83%** |
| 2 | Jinsga ajratish | ✅ bajarildi | javob qamrovi 78% → **100%** |
| 3 | Yosh guruhlariga ajratish | ⚠ qisman | **bola — ha**, **keksa — yo'q** (sababi 4-bo'limda) |
| 4 | Ma'lumotni yuklab olish | ✅ bajarildi | 7 ta fayl (CSV + TXT) |
| 5 | **Videoni yuklab olish** | ✅ bajarildi | **oldin umuman yo'q edi** |

---

## 2. Ilovada topilgan uchta katta kamchilik

Bular «xato» emas — umuman **yozilmagan** joylar edi. Uchalasi ham tuzatildi.

### 2a. Video chiqarish amalga oshirilmagan edi

Sozlamalarda `record_video` degan maydon bor, lekin uni **hech bir joyda
ishlatilmaydi**. Ya'ni talab #5 butunlay bajarilmagan edi.

Endi: belgilangan video yoziladi — har bir odam ramka bilan, trek raqami,
yosh/jins yorlig'i va kadr yuqorisida jami hisob bilan.

```
--video natija/belgilangan.mp4
```

Brauzerdagi interfeysda esa «⬇ Belgilangan videoni yuklab olish» tugmasi.

### 2b. Tezlik, kutish vaqti va konfliktlar standart holda hech qachon hisoblanmaydi

Ilovada piyoda tezligi `crosswalk_len_m` ga, transport tezligi
`speed_dist_m` ga bog'langan — **ikkalasini ham foydalanuvchi ruletka bilan
o'lchab kiritishi kerak**. Kiritmasa butun `StudyMetrics` moduli ishga
tushmaydi: kutish vaqti ham, tezlik ham, PET konfliktlari ham bo'sh qoladi.

Amalda hech kim o'lchamaydi — demak bu ustunlar doim bo'sh bo'lgan.

Endi: masofa **kameraning o'zidan** chiqariladi, qo'lda o'lchash shart emas
(3-bo'limga qarang).

### 2c. Jins javobini 5 ta namunadan keyin to'xtatish

Ilova har bir odamdan 5 ta namuna olib **to'xtaydi**. Odam kameraga
yaqinlashib kelayotgan bo'lsa, hamma namuna eng **kichik** kropdan olinadi —
aynan model eng yomon ishlaydigan joydan. Natija 0.45–0.55 oralig'iga tushib
«noaniq» bo'lib chiqadi.

> **Eslatma.** «Bir ishlab, bir ishlamay qolyapti» shikoyatining sababi shu
> bo'lishi **mumkin** — lekin buni tasdiqlab aytolmayman. Buning uchun
> ilovaning o'zi yoki u xato bergan video kerak.

Endi: namunalar olinaveradi, lekin model faqat **kattaroq** krop uchraganda
chaqiriladi. Qo'shimcha hisob deyarli yo'q, javob esa yaxshilanadi.

---

## 3. Masofa va tezlikni kalibrlashsiz o'lchash

### Asos

Dastur kuzatilgan piyodalardan quyidagi chiziqni o'rganadi:

```
piksel_balandlik(y) = a·y + b          (1.70 m bo'yli odam uchun)
```

Teshikli kamera geometriyasida bu chiziqning koeffitsiyentlari
to'g'ridan-to'g'ri ma'no beradi:

```
a  = 1.70 / h_kamera      →   h_kamera = 1.70/a   (kamera balandligi, metr)
y₀ = −b/a                 →   ufq qatori
```

Shundan yerdagi har qanday nuqta hisoblanadi:

```
chuqurlik    R = f · h_kam / (v − y₀)
yon siljish  X = (u − markaz) · h_kam / (v − y₀)
```

**Eng muhim nuqta:** `X` formulasida fokus masofasi `f` **qisqaradi**. Ya'ni
kameradan **yon tomonga** bo'lgan masofa fokusni bilmasdan ham aniq chiqadi.
Faqat chuqurlik (kameraga qarab harakat) `f` ni talab qiladi.

### Fokus masofasini qayerdan olish

| Yo'l | Aniqlik | Nima kerak |
|---|---|---|
| `--masofa "x1,y1,x2,y2,metr"` | eng aniq | sahnada **bitta** ruletka o'lchovi |
| piyodalardan yechish | 40 piyodada ~4% | hech narsa |
| `--fov 65` taxmini | **44% xato** | hech narsa |

Piyodalardan yechish g'oyasi: ko'ndalang yurgan odamning tezligi fokusdan
qat'iy nazar to'g'ri chiqadi, kameraga qarab yurganiniki esa fokusga
proporsional xato bo'ladi. Lekin **o'rtacha piyoda tezligi yurish
yo'nalishiga bog'liq emas**. Shuning uchun fokus shunday tanlanadi:
o'lchangan tezlik harakat yo'nalishiga bog'liq bo'lmasin.

Nechta piyoda kerakligi o'lchandi (`tools/fokus-olchov.py`):

| piyoda | fokus xatosi (median) |
|---|---|
| 10 | 8.2% |
| 40 | 3.9% |
| 160 | 2.7% |
| 320 | 2.4% |

### Ishlamagan urinish — buni ham yozib qo'yaman

Avval «piyoda bir tekis yuradi» shartidan fokusni yechmoqchi bo'ldim.
Ishlamadi, va nega ishlamasligi muhim: to'g'ri chiziqda bir tekis yurgan
odamning yo'li chuqurlik o'qi cho'zilganda ham **to'g'ri chiziq va bir tekis
tezlik** bo'lib qoladi. Ya'ni bitta trekdan fokus **printsipial ravishda**
chiqmaydi.

Aniq (shovqinsiz) ma'lumotda usul to'g'ri «yechilmadi» dedi. Shovqinli
ma'lumotda esa tasodifiy javob berardi — 1800 o'rniga 410. Bu «yechilmadi»
dan yomonroq, chunki xato javob ishonchli ko'rinadi. Shuning uchun shart
populyatsiya darajasiga ko'chirildi.

---

## 4. Yosh: nima ishlaydi, nima ishlamaydi

### Modelning yosh boshi ishlamaydi

Ilovadagi PA-100K modelining yosh qismi o'lchab ko'rildi
(`tools/yosh-ajratish.py`):

| o'lchov | natija |
|---|---|
| 155 ta sahna kropi | 155/155 «kattalar» |
| 19 ta haqiqiy bola kropi | 0/19 «bola» |
| 11 ta haqiqiy keksa kropi | 0/11 «keksa» |
| `bola` chiqishining maksimumi (30 krop) | 0.143 |
| ajratish qobiliyati: bola | AUC 0.63 |
| ajratish qobiliyati: keksa | AUC **0.54** |

AUC 0.5 — tanga tashlash. Chegara o'zgartirish bu yerda yordam bermaydi,
chunki chegara siljitish monoton amal va AUC ni o'zgartira olmaydi.

### Bolani geometriya topadi

Bola kattalardan **past** — buni o'lchasa bo'ladi. Dastur sahnaning
geometriyasini o'rganib, har bir odamning bo'yini **metrda** hisoblaydi.

Tekshirish uchun haqiqiy teshikli kamera bilan sahna render qilindi: 16
piyoda, har birining bo'yi va tezligi aniq ma'lum (`tests/scene_tezlik.py`,
`tools/yer-olchov.py`).

| o'lchov | natija |
|---|---|
| kamera balandligi | 7.24 m (haqiqiysi 7.0) — 3.5% |
| **bo'y, metr** | o'rtacha xato **3.7 sm**, maks 4.7 sm |
| tezlik (fokus ma'lum) | median **0.8%** |
| tezlik (65° taxmini) | median 44% |
| sekin yuruvchini topish | 1 to'g'ri, 0 yolg'on, 0 o'tkazib yuborilgan |

Bo'y fokusga **umuman bog'liq emas** — shuning uchun u hech qanday
kalibrlashsiz 4 sm aniqlikda chiqadi.

Chegara: **1.46 m dan past — bola**. Bu raqam o'lchab tanlangan (30 ta
sinov): aniqlik 99%, to'liqlik 76%.

### Keksani aniqlab bo'lmaydi

Keksa odam kattalar bilan **bir xil bo'yda**. Shuning uchun geometriya ham,
model ham uni ajrata olmaydi. Bu fizikaning cheklovi, kodning kamchiligi
emas.

Buning o'rniga **yurish tezligi** o'lchanadi. HCM (Highway Capacity Manual)
svetofor piyoda fazasini aynan 15%-tezlikdan hisoblaydi, ya'ni bu
o'z-o'zidan kerakli ko'rsatkich. Lekin uni **«keksa» deb atash noto'g'ri**
bo'lardi: sekin yurishning sababi yosh ham, yuk ko'tarish ham, bola
yetaklash ham bo'lishi mumkin. Shuning uchun CSV da u `sekin` deb yoziladi.

Shunga o'xshab, **o'smirni ham topib bo'lmaydi** — 1.55 m bo'yli 13 yoshli
bola kattalar bilan bir xil bo'yda.

---

## 5. Jins: model kuchli edi, hisoblash zaif edi

19 ta krop qo'lda yorliqlanib o'lchandi (`tools/jins-olchov.py`):

| | |
|---|---|
| ajratish qobiliyati | AUC **0.989** |
| 0.5 chegarasida | 19 tadan **18 to'g'ri** |

Ya'ni model yaxshi. Muammo undan keyin edi — shovqinning sababi odam emas,
**uzoqlik**:

| krop balandligi | aniqlik |
|---|---|
| 240 px | 88% |
| 90 px | 89% |
| 70 px | 84% |
| 55 px | **63%** |
| 40 px | **63%** |

Yangi qoida:

1. Jins **eng katta 2 kesim** o'rtachasidan olinadi
2. Eng katta kesim **60 px dan kichik bo'lsa → `noaniq`** (u yerda model
   taxmin qiladi, taxmin qilgandan ko'ra «bilmayman» yaxshi)
3. 0.45–0.55 «o'lik tasmasi» olib tashlandi, chegara 0.5

Natija:

| sahna | eski | yangi |
|---|---|---|
| Olomon (10 piyoda) | 2 javob, 7 noaniq | **9 javob, 0 noaniq** |
| Bo'y sahnasi | 78% javob | **100%** |

---

## 6. Chiqadigan fayllar

| fayl | nima |
|---|---|
| `hodisalar.csv` | har bir kesib o'tish: vaqt, trek, yosh, jins, **bo'y (m)**, **tezlik (m/s)** |
| `intervallar.csv` | 15 daqiqalik jamlanmalar, foizlari bilan |
| `xulosa.csv` | butun sessiya xulosasi, HCM ko'rsatkichlari bilan |
| `malumot.txt` | sozlamalar va chiziq koordinatalari |
| `piyoda_otish.csv` | kutish, o'tish vaqti, **bo'y (m)**, **yurish tezligi**, `sekin` |
| `transport_tezlik.csv` | har bir transportning tezligi (km/soat) |
| `konfliktlar.csv` | PET konfliktlari, xavf darajasi, **masofa (m)** |
| `belgilangan.mp4` | **belgilangan video** (`--video` berilsa) |

Qalin yozilganlari — yangi ustunlar.

---

## 7. Qanday ishga tushirish

```bash
# oddiy
python3 -m kamera.cli video.mp4 --out natija/ --site "Amir Temur – Navoiy"

# hamma kuchaytirish bilan + video
python3 -m kamera.cli video.mp4 --out natija/ \
    --tile 2 --tracker plus \
    --video natija/belgilangan.mp4 \
    --masofa "320,700,980,520,12.5"

# brauzerda ko'rish
./veb/ishga-tushir.sh            # http://127.0.0.1:8787
```

`--masofa` — yerdagi ikki nuqtaning piksel koordinatasi va ular orasidagi
haqiqiy masofa (metr). Berilmasa ham ishlaydi, lekin tezlik aniqligi pasayadi.
Nuqtalar **har xil chuqurlikda** bo'lishi kerak (kadrda har xil balandlikda).

---

## 8. Tekshiruv

| | |
|---|---|
| Birlik testlari | **103 ta** — hammasi o'tadi |
| Android ilovasi bilan sanoq va yosh | **6/6 aynan bir xil** |
| Android ilovasi bilan jins | 1 ta piyodada farq (pastda) |

**Jinsdagi farq.** 3-trekning xom `ayol` ehtimoli Pythonda **0.424**,
ilovada esa u 0.45–0.55 «o'lik tasmasi» ichiga tushgan. Mantiq bir xil,
chegara ustidagi raqam boshqa — sababi video dekodlashdagi ~0.03 farq.
Bu 1 ta piyoda, lekin jadvalning 3 ta katagiga ta'sir qiladi.

Ilova bilan **aynan bir xil** natija kerak bo'lsa: `--ilova-rejimi`
bayrog'i hamma kuchaytirishni o'chiradi.

---

## 9. Tavsiya: kamerani qanday qo'yish kerak

Kamerani piyodalar yurish yo'nalishiga **ko'ndalang** qo'ying.

O'lchovda ko'ndalang yurgan aktyorning tezligi **noto'g'ri** fokus bilan ham
atigi −2% xato berdi; kameraga qarab yurgani esa −44%. Ya'ni to'g'ri
joylashtirilgan kamera kalibrlash ehtiyojini deyarli yo'q qiladi.

`piyoda_otish.csv` dagi `chuqurlik_ulushi` ustuni har bir o'lchov uchun shu
bog'liqlikni ko'rsatadi: **0 ga yaqin — ishonsa bo'ladi**, 1 ga yaqin —
natija fokus taxminiga sezgir.

Qolgan tavsiyalar:

* Kamera qo'zg'almas bo'lsin — geometriya shunga tayanadi.
* Kadrda kamida **12 ta** piyoda ko'rinsin, aks holda bo'y chizig'i
  moslanmaydi. 40 tadan ko'p bo'lsa tezlik ham aniq chiqadi.
* Piyodalarning ko'pchiligi kattalar bo'lsin. Olomonning yarmidan ko'pi
  bola bo'lsa, dastur buni o'zi sezadi va «shubhali» deb baho bermaydi.
* Odam kadrda **yaqinlashib yoki uzoqlashib** yursa yaxshi — chiziq qiyaligi
  shundan aniqroq chiqadi.

---

## 10. Hali kerak bo'lgan narsalar

1. **Haqiqiy chorraha videosi.** Hozirgi hamma sahna sun'iy — ular
   matematikani tekshiradi, lekin haqiqiy yorug'lik, soya, olomon va kamera
   titrashini tekshirmaydi.

2. **Android Studio loyihasi (manba kodi).** Hamma yangilik Python'da
   yozilgan va o'lchangan. Kotlin'ga ko'chirish uchun loyihaning o'zi kerak.
   Ko'chirilishi kerak bo'lganlar:
   * `Stature.kt` — bo'y orqali yosh
   * `Ground.kt` — yer tekisligi, metr va m/s
   * `AttrDecide` — yangi jins qarori
   * `CountingEngine` — eng katta namunalarni saqlash
   * `Overlay.kt` — belgilangan video (`Canvas` + `MediaMuxer`)
   * CSV ustunlari
   * (`veb/` ko'chirilmaydi — u faqat kompyuterda ko'rish uchun)

3. **Ilova xato bergan video.** «Bir ishlab, bir ishlamay qolishi» ning
   sababini shundan topamiz. 2c-bo'limdagi taxminim to'g'rimi — shusiz
   bilib bo'lmaydi.

---

## 11. Nimani va'da qilmayman

Halol bo'lish uchun chegaralarni ham yozib qo'yaman:

* **Keksani aniqlash** — ishlamaydi va hozirgi signallar bilan ishlamaydi
  ham. Buning uchun yurish tezligi, hassa/aravacha aniqlash yoki yuqori
  aniqlikdagi yuz tahlili kerak bo'lardi; uchalasi ham tekshirilmagan.
* **O'smirlar** — bo'yi kattalarnikidek, shuning uchun topilmaydi.
* **`StudyMetrics` moduli** APK dan to'liq ochilmadi (u eng katta modul,
  1623 buyruq). Kutish zonasi va konflikt mantiqi CSV sarlavhalariga qarab
  qayta qurilgan. Raqamlarini ilova chiqargani bilan solishtirib tekshirish
  kerak.
* **Hamma sahna sun'iy.** Yuqoridagi raqamlar matematika to'g'ri ishlashini
  ko'rsatadi, haqiqiy chorrahadagi aniqlikni emas.

---

Batafsil o'lchovlar, har bir raqamning qayerdan chiqqani va kodning
tuzilishi — `README.md` da.
