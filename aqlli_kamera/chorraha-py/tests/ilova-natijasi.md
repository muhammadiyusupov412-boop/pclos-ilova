# Android ilovasining haqiqiy natijasi

Bu — «Chorraha Ko'zi» v0.3.1 APK si Android emulyatorida (API 34, arm64
tarjimasi bilan) `chorraha-test2.mp4` videosini tahlil qilganda chiqargan natija.
Python oynasi shu raqamlarni qaytarishi kerak.

Sozlamalar: kadr tezligi 10/s, ishonch chegarasi 0.35, rejim "piyoda va
transport", standart chiziqlar, tiling yo'q.

## hodisalar.csv

```
vaqt,trek_id,obyekt,toifa,jins,ishonch,chiziq,yonalish
1904-01-01 04:37:14,1,piyoda,kattalar,erkak,0.98,1-chiziq (piyoda),B->A
1904-01-01 04:37:17,3,piyoda,kattalar,noaniq,0.97,1-chiziq (piyoda),B->A
```

## xulosa.csv (asosiy qatorlar)

```
piyoda_jami,2
piyoda_bola,0
piyoda_kattalar,2
piyoda_keksa,0
piyoda_noaniq,0
jins_erkak,1
jins_ayol,0
jins_noaniq,1
kattalar_erkak,1
kattalar_ayol,0
transport_jami,0
```

## Ekrandagi sanagich

```
Piyoda: 2  (bola 0, kattalar 2, keksa 0, ? 0)
  erkak 1, ayol 0
Transport: 0
```

## Ma'lum farqlar

| Nima | Ilova | Python | Sabab |
|---|---|---|---|
| Vaqt belgilari | 04:37:14, :17 | 04:37:03, :07 | Ilova video vaqtini boshqacha xaritalaydi (`tugadi` 9 s lik videoda 04:37:24 deydi). Sanoqqa ta'siri yo'q. |
| `ishonch` (2-trek) | 0.97 | 0.94 | Video dekodlashdagi kichik farq -> boshqa piksellar -> biroz boshqa yosh ehtimoli |

Sanoqlar va yosh/jins taqsimoti **aynan bir xil**.
