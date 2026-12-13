import sys
from PIL import Image, ImageDraw, ImageFont
out = sys.argv[1]
F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"; FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def f(s, b=False): return ImageFont.truetype(FB if b else F, s)

# 1) Telefonni joylashtirish: yon ko'rinish
W, H = 720, 520
im = Image.new("RGB", (W, H), "#eef3f7"); d = ImageDraw.Draw(im)
d.rectangle([0, 420, W, H], fill="#9aa5ad")              # yo'l
for x in range(330, 680, 50): d.rectangle([x, 425, x + 28, 440], fill="white")  # zebra
d.text((420, 450), "zebra (o'tish joyi)", font=f(20), fill="#20303a")
d.rectangle([60, 140, 110, 420], fill="#b9c3cc"); d.text((20, 110), "bino / ustun", font=f(18), fill="#20303a")
# telefon
d.rectangle([100, 128, 150, 158], fill="#202a33"); d.ellipse([140, 136, 150, 150], fill="#4fc3f7")
d.line([110, 420, 110, 160], fill="#e65100", width=3)
d.text((118, 270), "3–6 m", font=f(24, True), fill="#e65100")
# ko'rish konusi
d.polygon([(150, 143), (680, 420), (330, 420)], fill=(79, 195, 247, 60), outline="#0288d1")
d.line([150, 143, 505, 420], fill="#0288d1", width=2)
d.text((300, 200), "30–45° pastga", font=f(24, True), fill="#0277bd")
d.text((330, 470), "10–30 m", font=f(22, True), fill="#20303a"); d.line([150, 500, 600, 500], fill="#20303a", width=2)
d.text((20, 20), "Telefon: yotiq holatda, shtativda, qimirlamaydi", font=f(22, True), fill="#1b5e20")
im.save(f"{out}/joylashtirish.png")

# 2) Chiziqlar va zonalar: kamera ko'rinishi sxemasi
W, H = 760, 520
im = Image.new("RGB", (W, H), "#7d8890"); d = ImageDraw.Draw(im, "RGBA")
d.polygon([(0, 0), (W, 0), (W, 120), (0, 160)], fill="#c9c2b5")       # uzoq trotuar
d.polygon([(0, 420), (W, 380), (W, H), (0, H)], fill="#c9c2b5")       # yaqin trotuar
for i in range(8):                                                   # zebra: yo'lga parallel oq bo'laklar
    t0 = i / 8 + 0.02; t1 = t0 + 0.07
    def y(t): return 140 + t * 260
    def xl(t): return 240 - t * 50
    def xr(t): return 560 + t * 50
    d.polygon([(xl(t0), y(t0)), (xr(t0), y(t0)), (xr(t1), y(t1)), (xl(t1), y(t1))], fill="white")
# zonalar
d.polygon([(240, 138), (560, 132), (610, 402), (190, 408)], outline="#ffd600", width=4, fill=(255, 214, 0, 40))
d.text((440, 300), "O'tish joyi", font=f(22, True), fill="#ffd600", stroke_width=3, stroke_fill="#222")
d.polygon([(230, 70), (560, 64), (560, 128), (240, 134)], outline="#00e676", width=4, fill=(0, 230, 118, 40))
d.text((300, 80), "Kutish joyi 1", font=f(20, True), fill="#004d1a")
d.polygon([(180, 414), (620, 406), (640, 490), (160, 500)], outline="#00e676", width=4, fill=(0, 230, 118, 40))
d.text((320, 445), "Kutish joyi 2", font=f(20, True), fill="#004d1a")
# 1-chiziq (piyoda): zebra o'rtasini ko'ndalang kesadi
d.line([150, 272, 660, 262], fill="#ffeb3b", width=6); d.text((20, 240), "1-chiziq\n(piyoda)", font=f(20, True), fill="#ffeb3b")
# 2-chiziq (transport): yo'lni ko'ndalang
d.line([690, 130, 700, 395], fill="#29b6f6", width=6); d.text((600, 30), "2-chiziq\n(transport)", font=f(20, True), fill="#29b6f6")
im.save(f"{out}/chiziqlar.png")
print("ok")

# 3) Kamera oynasi namunasi (kuzatuv yaxshi ketayotgan holat)
im = Image.open(f"{out}/chiziqlar.png").convert("RGB").resize((960, 656))
d = ImageDraw.Draw(im, "RGBA")
for (x, y, w, h, t) in [(330, 300, 70, 170, "#3 kattalar ayol"), (470, 360, 55, 120, "#4 bola erkak"), (600, 190, 60, 150, "#5 keksa erkak")]:
    d.rectangle([x, y, x + w, y + h], outline="#00e676", width=3); d.text((x, y - 22), t, font=f(18, True), fill="white", stroke_width=2, stroke_fill="black")
d.rectangle([0, 0, 470, 190], fill=(0, 0, 0, 170))
ls = ["● YOZILMOQDA  8.4 kadr/s  batareya 78%  31°C", "Davomiyligi: 00:12:30", "Piyoda: 46 (bola 5, kattalar 36, keksa 5, ? 0)",
      "  erkak 25, ayol 20, jinsi ? 1", "  bo'y chizig'i: tayyor (14 piyoda)", "Transport: 212", "  yengil 188, avtobus 9, yuk 6, moto 5, velo 4"]
for i, l in enumerate(ls): d.text((10, 6 + i * 26), l, font=f(18, i == 0), fill="#ff5252" if i == 0 else "white")
for i, t in enumerate(["SOZLASH ▾", "TO'XTATISH", "EKRANNI XIRALASHTIRISH"]):
    d.rectangle([690, 200 + i * 60, 955, 245 + i * 60], fill=(90, 90, 90, 220)); d.text((700, 211 + i * 60), t, font=f(16, True), fill="white")
d.text((820, 620), "namuna", font=f(20, True), fill="white", stroke_width=2, stroke_fill="black")
im.save(f"{out}/kamera_namuna.png")
print("ok2")
