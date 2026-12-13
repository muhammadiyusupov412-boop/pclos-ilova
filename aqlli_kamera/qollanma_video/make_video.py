# -*- coding: utf-8 -*-
"""Chorraha Ko'zi video qo'llanmasi: ssenariy.json -> ovoz (edge-tts) + slaydlar -> qollanma.mp4.
GitHub Actions'da ishlaydi (.github/workflows/qollanma-video.yml). Mahalliy: pip install edge-tts pillow; ffmpeg kerak."""
import asyncio, json, os, re, subprocess, sys, textwrap
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build"))
VOICE = os.environ.get("OVOZ", "uz-UZ-MadinaNeural")
RATE = os.environ.get("TEZLIK", "-5%")
W, H = 1280, 720
F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"; FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def font(s, b=False): return ImageFont.truetype(FB if b else F, s)
BG, ACC = (16, 32, 39), (255, 202, 40)

def sentences(t):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", t) if s.strip()]

def fit(img, bw, bh):
    r = min(bw / img.width, bh / img.height)
    return img.resize((max(1, int(img.width * r)), max(1, int(img.height * r))), Image.LANCZOS)

def wrap(d, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= width: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def slide(sc, caption, img_path, idx, total):
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    title_only = sc["id"] in ("s01", "s15")
    if title_only:
        if img_path and os.path.exists(img_path):
            ic = fit(Image.open(img_path).convert("RGBA"), 220, 220); im.paste(ic, ((W - ic.width) // 2, 90), ic)
        f1 = font(64, True); tw = d.textlength(sc["title"], font=f1); d.text(((W - tw) / 2, 330), sc["title"], font=f1, fill="white")
        sub = sc.get("sub", "")
        if sub: f2 = font(32); tw = d.textlength(sub, font=f2); d.text(((W - tw) / 2, 420), sub, font=f2, fill=ACC)
    else:
        d.rectangle([0, 0, W, 78], fill=(25, 50, 61)); d.rectangle([0, 76, W, 80], fill=ACC)
        d.text((36, 16), sc["title"], font=font(38, True), fill="white")
        top, bottom = 100, H - 150
        bullets = sc.get("bullets", [])
        img = Image.open(img_path).convert("RGB") if img_path and os.path.exists(img_path) else None
        if img is not None and sc.get("crop") and img.height > img.width:
            y0, y1 = sc["crop"]; img = img.crop((0, int(img.height * y0), img.width, int(img.height * y1)))
        if img is not None:
            area_w = 700 if bullets else W - 80
            p = fit(img, area_w, bottom - top)
            x = 40 if bullets else (W - p.width) // 2
            d.rectangle([x - 4, top - 4, x + p.width + 4, top + p.height + 4], fill=(60, 80, 90)); im.paste(p, (x, top))
            bx = x + p.width + 40
        else:
            bx = 80
        if bullets:
            fb = font(30 if img is not None else 38); y = top + 10; maxw = W - bx - 40
            for b in bullets:
                ls = wrap(d, b, fb, maxw - 34)
                d.ellipse([bx, y + 12, bx + 14, y + 26], fill=ACC)
                for l in ls: d.text((bx + 30, y), l, font=fb, fill="white"); y += fb.size + 10
                y += 14
    # subtitr
    fc = font(28); ls = wrap(d, caption, fc, W - 120)[:3]
    ch = len(ls) * 38 + 24
    ov = Image.new("RGBA", (W, ch), (0, 0, 0, 185)); im.paste(ov, (0, H - ch), ov)
    for i, l in enumerate(ls):
        tw = d.textlength(l, font=fc); d.text(((W - tw) / 2, H - ch + 12 + i * 38), l, font=fc, fill="white")
    d.rectangle([0, H - 4, int(W * idx / total), H], fill=ACC)
    return im

async def tts(text, path):
    import edge_tts
    for k in range(5):
        try:
            await edge_tts.Communicate(text, VOICE, rate=RATE).save(path); return
        except Exception as e:
            print("tts qayta:", e); await asyncio.sleep(3)
    raise SystemExit("ovoz yaratilmadi")

def dur(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]).decode().strip())

def main():
    os.makedirs(OUT, exist_ok=True)
    sc = json.load(open(os.path.join(ROOT, "ssenariy.json"), encoding="utf-8"))
    segs, srt, t = [], [], 0.0
    total = len(sc)
    for si, s in enumerate(sc):
        ss = sentences(s["text"])
        for k, sent in enumerate(ss):
            base = os.path.join(OUT, f"{s['id']}_{k:02d}")
            asyncio.run(tts(sent, base + ".mp3"))
            dd = dur(base + ".mp3") + 0.45
            img = s.get("img2") if (s.get("img2") and k >= (len(ss) + 1) // 2) else s.get("img")
            p = os.path.join(ROOT, img) if img else None
            slide(s, sent, p, si + 1, total).save(base + ".png")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", base + ".png", "-i", base + ".mp3",
                            "-af", "apad", "-t", f"{dd:.2f}", "-r", "25", "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "1", base + ".mp4"], check=True)
            segs.append(base + ".mp4")
            def ts(x): return "%02d:%02d:%02d,%03d" % (x // 3600, x % 3600 // 60, x % 60, (x - int(x)) * 1000)
            srt.append(f"{len(srt) + 1}\n{ts(t)} --> {ts(t + dd - 0.3)}\n{sent}\n"); t += dd
        print(s["id"], "tayyor", round(t, 1), "s")
    with open(os.path.join(OUT, "list.txt"), "w") as f:
        for p in segs: f.write(f"file '{p}'\n")
    final = os.path.join(OUT, "Chorraha_Kozi_qollanma.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(OUT, "list.txt"),
                    "-c:v", "libx264", "-crf", "23", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                    "-movflags", "+faststart", final], check=True)
    open(os.path.join(OUT, "Chorraha_Kozi_qollanma.srt"), "w", encoding="utf-8").write("\n".join(srt))
    print("TAYYOR:", final, round(t, 1), "s")

if __name__ == "__main__":
    main()
