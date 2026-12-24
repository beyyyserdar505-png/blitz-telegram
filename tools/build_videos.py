"""bank/videos/vNN.mp4 — dumaloq video darslar (bank/videos.json asosida).

pip install edge-tts cairocffi opencv-python-headless numpy ; ffmpeg kerak
TTS_CA=<ca.pem> python tools/build_videos.py [raqamlar]      (VOICE=uz-UZ-SardorNeural — erkak ovozi)
OUT=<papka> — boshqa joyga yozish (namuna uchun).
AUDIO=<papka> — tayyor ovozlar (koda_00.wav …): Gemini TTS «Koda» bilan yozilgan, Apps Script → ovozTayyorla. Kanalga faqat shular chiqadi.

Ovoz tabiiy tezlik va balandlikda olinadi: avvalgi «+8% tezlik, +6 Hz» uni sun'iy qilib qo'ygan edi.
Slaydlar gapga mos almashadi: «Birinchi…», «Ikkinchi…», «Uchinchi…» aytilgan soniyada.
"""
import asyncio, json, math, os, re, ssl, subprocess, sys, tempfile
import cairocffi as cairo
import cv2
import numpy as np

AUDIO = os.environ.get("AUDIO", "")
if not AUDIO:
    import edge_tts, edge_tts.communicate as c
if not AUDIO and os.environ.get("TTS_CA"):
    c._SSL_CTX = c.SSL_CTX = ssl.create_default_context(cafile=os.environ["TTS_CA"])
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICE = os.environ.get("VOICE", "uz-UZ-MadinaNeural")
OUT = os.environ.get("OUT", f"{ROOT}/bank/videos")
W, FPS, C = 640, 30, 320
GOLD, WHITE, FONT = (1, .77, .07), (1, 1, 1), "Montserrat"


async def speak(text, path):
    """Ovozni yozadi, har gap boshlanish vaqtini qaytaradi: [(soniya, matn)]."""
    marks = []
    with open(path, "wb") as f:
        async for ch in edge_tts.Communicate(text, VOICE, boundary="SentenceBoundary").stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "SentenceBoundary":
                marks.append((ch["offset"] / 1e7, ch["text"]))
    return marks


def pauses(path, text):
    """Tayyor ovozda gap boshlanishlarini topadi: matn uzunligiga qarab taxmin → eng yaqin haqiqiy pauza."""
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"])
    a = np.frombuffer(raw, np.int16).astype(np.float32); n = len(a) // 80
    e = np.sqrt((a[:n * 80].reshape(n, 80) ** 2).mean(1)); quiet = e < max(np.percentile(e, 90) * .06, 30)
    on = np.flatnonzero(~quiet); first, last = on[0] / 100, on[-1] / 100
    gaps, i = [], 0                                     # (pauza oxiri, uzunligi), 0.18 soniyadan uzunlari
    while i < n:
        if quiet[i]:
            j = i
            while j < n and quiet[j]: j += 1
            if j - i >= 18 and i / 100 > first and j < n: gaps.append((j / 100, (j - i) / 100))
            i = j
        else: i += 1
    ss = [x for x in re.split(r"(?<=[.!?…])\s+", text) if x.strip()]
    w = np.cumsum([0] + [len(x) + 6 for x in ss]); out = []
    for x, k in zip(ss, w[:-1]):
        t = first + (last - first) * k / w[-1]
        near = [g for g in gaps if abs(g[0] - t) < 3 and (not out or g[0] > out[-1][0] + .5)]
        out.append((min(near, key=lambda g: abs(g[0] - t) - 1.5 * min(g[1], 1))[0] if near and k else t, x))
    return out


def cues(marks, total):
    """5 slayd boshlanadigan soniyalar."""
    t = [0.0]
    for w in ("Birinchi", "Ikkinchi", "Uchinchi"):
        hit = [m[0] for m in marks if m[1].lstrip().startswith(w)]
        t.append(max(0, hit[0] - .15) if hit else None)
    last = [m[0] for m in marks if m[1].lstrip().startswith(("Oxirida", "Xulosa", "Demak"))]
    third = t[3] or 0
    after = [m[0] for m in marks if m[0] > third + .3]
    t.append(last[-1] - .15 if last and last[-1] > third else (after[min(1, len(after) - 1)] - .15 if after else None))
    even = [i * total / 5 for i in range(5)]
    for i in range(5):                                  # topilmasa yoki tartib buzilsa — teng bo'linadi
        if t[i] is None or (i and t[i] <= t[i - 1] + 1.5):
            t[i] = max(even[i], (t[i - 1] + 2) if i else 0)
    return t


def surf():
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, W)
    return s, cairo.Context(s)


def background():
    s, x = surf()
    g = cairo.RadialGradient(C, 230, 20, C, C, 430)
    g.add_color_stop_rgb(0, .17, .29, .62); g.add_color_stop_rgb(.55, .08, .15, .38); g.add_color_stop_rgb(1, .03, .06, .18)
    x.set_source(g); x.paint()
    x.set_line_width(10); x.set_source_rgba(1, 1, 1, .10); x.arc(C, C, 300, 0, 2 * math.pi); x.stroke()
    return s


def wrap(x, text, width):
    out, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if x.text_extents(t)[2] > width and cur:
            out.append(cur); cur = w
        else:
            cur = t
    return out + [cur]


def center(x, text, y, color, spacing=0):
    if spacing:
        ws = [x.text_extents(ch)[4] + spacing for ch in text]
        px = C - (sum(ws) - spacing) / 2
        for ch, w in zip(text, ws):
            x.move_to(px, y); x.set_source_rgb(*color); x.show_text(ch); px += w
    else:
        e = x.text_extents(text)
        x.move_to(C - e[2] / 2 - e[0], y); x.set_source_rgb(*color); x.show_text(text)


def slide(k, head, body):
    s, x = surf()
    x.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    if 1 <= k <= 3:                                     # katta qadam raqami
        x.set_source_rgb(*GOLD); x.arc(C, 168, 46, 0, 2 * math.pi); x.fill()
        x.set_font_size(54); center(x, str(k), 187, (.05, .10, .28))
    else:
        x.set_font_size(27); center(x, "ARXIV DARSI" if k == 0 else "XULOSA", 178, GOLD, 4)
    size = 50
    while True:                                         # sig'adigan eng katta harf
        x.set_font_size(size); ls = wrap(x, body, 470)
        if (len(ls) <= 3 and max(x.text_extents(l)[2] for l in ls) <= 480) or size <= 30:
            break
        size -= 2
    lh = size * 1.22; y = 330 - (len(ls) - 1) * lh / 2 + size * .35
    for i, l in enumerate(ls):
        center(x, l, y + i * lh, WHITE)
    for i in range(5):                                  # qaysi slaydda turganimiz
        x.set_source_rgba(*(GOLD if i == k else WHITE), 1 if i == k else .30)
        x.arc(C + (i - 2) * 24, 508, 6 if i == k else 4.5, 0, 2 * math.pi); x.fill()
    return s


def levels(wav, n):
    """Har kadr uchun ovoz balandligi 0..1 (to'lqin chiziqlari uchun)."""
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", wav, "-ac", "1", "-ar", "12000", "-f", "s16le", "-"])
    a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    step = 12000 // FPS
    r = np.array([np.sqrt((a[i * step:(i + 1) * step] ** 2).mean()) if a[i * step:(i + 1) * step].size else 0 for i in range(n)])
    r = np.clip(r / (np.percentile(r, 95) + 1e-6), 0, 1)
    return np.convolve(r, [.25, .5, .25], "same")


def build(i, it):
    d = tempfile.mkdtemp(); mp3, wav, out = f"{d}/a.mp3", f"{d}/a.wav", f"{OUT}/v{i:02d}.mp4"
    ready = f"{AUDIO}/koda_{i:02d}.wav" if AUDIO else ""
    if ready and not os.path.exists(ready):
        return print(i, "ovoz hali tayyor emas — o'tkazib yuborildi", flush=True)
    if ready: mp3 = ready
    marks = pauses(ready, it["voice"]) if ready else asyncio.run(speak(it["voice"], mp3))
    # past shovqin kesiladi, balandlik tekislanadi; tezlik va ohangga tegilmaydi
    subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-i", mp3, "-af",
        "highpass=f=70,acompressor=threshold=-20dB:ratio=2:attack=15:release=180,loudnorm=I=-16:TP=-1.5:LRA=9,"
        "adelay=200,apad=pad_dur=0.5", "-ar", "48000", "-ac", "1", wav])
    total = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav]))
    cs = [0] + [t + .2 for t in cues(marks, total)[1:]]
    n = int(total * FPS); lv = levels(wav, n)
    bg, sl = background(), [slide(k, *s) for k, s in enumerate(it["slides"])]
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{W}", "-r", str(FPS), "-i", "-",
        "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "25", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k",
        "-movflags", "+faststart", "-shortest", out], stdin=subprocess.PIPE)
    s, x = surf()
    x.set_line_cap(cairo.LINE_CAP_ROUND)
    for f in range(n):
        t = f / FPS; k = max(j for j in range(5) if t >= cs[j]); p = min(1, (t - cs[k]) / .45); e = 1 - (1 - p) ** 3
        x.set_source_surface(bg, 0, 0); x.paint()
        if k and p < 1:                                 # eskisi chapga, yangisi o'ngdan
            x.set_source_surface(sl[k - 1], -70 * e, 0); x.paint_with_alpha(max(0, 1 - p * 2))
        x.set_source_surface(sl[k], 70 * (1 - e) if k else 0, 0); x.paint_with_alpha(e if (k or t < .45) else 1)
        x.set_line_width(10); x.set_source_rgb(*GOLD)   # chetdagi aylana — qancha qolgani
        x.arc(C, C, 300, -math.pi / 2, -math.pi / 2 + 2 * math.pi * min(1, t / total)); x.stroke()
        x.set_line_width(6)
        for j in range(9):                              # ovoz to'lqini
            a = lv[f] * (.45 + .55 * abs(math.sin(t * 7 + j * 1.3))) * (1 - abs(j - 4) / 7)
            h = 4 + 26 * a; px = C + (j - 4) * 14
            x.set_source_rgba(1, 1, 1, .85); x.move_to(px, 455 - h / 2); x.line_to(px, 455 + h / 2); x.stroke()
        s.flush()
        ff.stdin.write(cv2.cvtColor(np.frombuffer(s.get_data(), np.uint8).reshape(W, W, 4), cv2.COLOR_BGRA2RGB).tobytes())
    ff.stdin.close()
    if ff.wait():
        raise SystemExit(f"ffmpeg xatosi: {i}")
    it["duration"] = math.ceil(total)
    it.pop("ovoz", None)
    if ready: it["ovoz"] = "koda"                       # blitz-post.py faqat shu belgili videoni yuboradi
    print(i, f"{total:.1f}s", os.path.getsize(out) // 1024, "KB", [round(q, 1) for q in cs], it["topic"], flush=True)


if __name__ == "__main__":
    path = f"{ROOT}/bank/videos.json"
    items = json.load(open(path, encoding="utf-8"))
    only = {int(a) for a in sys.argv[1:]}
    os.makedirs(OUT, exist_ok=True)
    for i, it in enumerate(items):
        if not only or i in only:
            build(i, it)
    if OUT == f"{ROOT}/bank/videos":
        json.dump(items, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
