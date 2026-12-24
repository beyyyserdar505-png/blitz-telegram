"""Arxiv darslari: vertikal 4K (2160x3840) video, Instagram Reels uslubida. Ovoz — «Koda» (Gemini TTS).

    python tools/video4k.py AUDIO_PAPKA CHIQISH_PAPKA [raqamlar] [--kadr]     (--kadr: faqat namuna rasmlar)

Kerak: ffmpeg; pip install cairocffi cairosvg opencv-python-headless numpy librosa edge-tts; SGrotesk500/600/700 shrifti.
AUDIO_PAPKA/koda_NN.wav — tayyor ovoz. Gemini ba'zan darsdan oldin ko'rsatmani ham o'qib yuboradi (~29 soniya):
yozuv etalon o'qish (edge-tts) bilan solishtiriladi va ortiqcha bosh qismi avtomatik kesiladi.
"""
import asyncio, json, math, os, re, ssl, subprocess, sys, tempfile
import cairocffi as cairo, cairosvg, cv2, librosa, numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
S, DW, DH, FPS = 2, 1080, 1920, 30
W, H = DW * S, DH * S
MINT, GREEN, INDIGO, INK, WHITE = (.56, 1, .82), (.18, .82, .50), (.36, .31, .91), (.04, .05, .14), (1, 1, 1)
ACC = [(.42, .36, 1), (.42, .36, 1), (.20, .52, 1), (.10, .72, .78), (.18, .82, .50), (.18, .82, .50)]
# har dars: bosh sahna (phone/chat/crm/cal) va 3 qadam belgisi
LOOK = """phone hand circle-help users-round|cal clock signal users|cal calendar-search users notebook-pen|chat id-card message-square-text smile
crm funnel arrow-right-left circle-check-big|crm file-text quote footprints|cal handshake calendar-clock notebook-pen|chat calendar-check message-square-text phone-call
phone phone-call user-cog calendar-check|phone id-card message-square-text thumbs-up|phone gauge heart users|phone circle-help search circle-check-big
phone ear thumbs-up quote|phone repeat search lightbulb|phone id-card target clock|phone handshake heart door-open
cal calendar-days users calendar-check|phone circle-help heart-handshake users|cal users clock circle-check-big|phone repeat footprints hand
crm list-checks timer clipboard-check|crm hourglass star archive|cal calendar-search star handshake|phone party-popper circle-help life-buoy
chat search send notebook-pen|cal hourglass clock calendar-clock|phone heart-handshake wallet calendar-clock|phone circle-help target users
crm file-text signal users|phone handshake circle-help hand"""
LOOK = [x.split() for x in LOOK.replace("\n", "|").split("|")]


# ---------- ovoz ----------
SR, HOP = 16000, 320


def _feat(y):
    m = librosa.feature.mfcc(y=y, sr=SR, n_mfcc=20, hop_length=HOP, n_fft=640)[1:]
    m = (m - m.mean(1, keepdims=True)) / (m.std(1, keepdims=True) + 1e-6)
    r = librosa.feature.rms(y=y, frame_length=640, hop_length=HOP)[0][:m.shape[1]]
    ix = np.flatnonzero(r > max(np.percentile(r, 90) * .08, 1e-4))
    return m[:, ix], ix, r


def _gaps(r, least):
    q, g, j = r < max(np.percentile(r, 90) * .05, 1e-4), [], 0
    while j < len(q):
        if q[j]:
            k = j
            while k < len(q) and q[k]: k += 1
            if (k - j) * HOP / SR > least: g.append((j * HOP / SR, k * HOP / SR))
            j = k
        else: j += 1
    return g


def reference(text, path):
    import edge_tts, edge_tts.communicate as c
    ca = os.environ.get("TTS_CA") or os.environ.get("SSL_CERT_FILE")
    if ca: c._SSL_CTX = c.SSL_CTX = ssl.create_default_context(cafile=ca)
    marks = []
    async def go():
        with open(path, "wb") as f:
            async for ch in edge_tts.Communicate(text, "uz-UZ-SardorNeural", boundary="SentenceBoundary").stream():
                if ch["type"] == "audio": f.write(ch["data"])
                elif ch["type"] == "SentenceBoundary": marks.append((ch["offset"] / 1e7, ch["text"]))
    asyncio.run(go())
    return marks


def align(wav, text, tmp):
    """(dars boshlanadigan soniya, [(gap boshlanishi, gap)]) — vaqtlar kesilgan yozuv bo'yicha."""
    ref = f"{tmp}/ref.mp3"; marks = reference(text, ref)
    a, _ = librosa.load(ref, sr=SR); b, _ = librosa.load(wav, sr=SR)
    A, _, _ = _feat(a); B, ib, r = _feat(b)
    _, wp = librosa.sequence.dtw(A, B, subseq=True, metric="cosine")
    st = ib[wp[-1][1]] * HOP / SR; cut = 0.0
    if st > 8:                                              # dars o'rtadan boshlangan — eng yaqin pauza oxiridan kesiladi
        # har dars «Salom, jamoa!» bilan boshlanadi: pauza, ~0.6 soniyalik gap, yana pauza — shu yerdan kesiladi
        g = _gaps(r, .3); hi = [x[1] for x, y in zip(g, g[1:]) if .4 < y[0] - x[1] < .9 and st - 5 < x[1] < st + .4]
        cut = (hi[-1] if hi else st) - .08
        b = b[int(cut * SR):]
    A, ia, _ = _feat(a); B, ib, r = _feat(b)
    _, wp = librosa.sequence.dtw(A, B, metric="cosine")
    mp = {}
    for x, y in wp[::-1]: mp.setdefault(int(ia[x]), int(ib[y]))
    ks = np.array(sorted(mp)); gaps = _gaps(r, .15); out = []
    for t, s in marks:
        q = mp[int(ks[min(np.searchsorted(ks, t * SR / HOP), len(ks) - 1)])] * HOP / SR
        near = [g[1] for g in gaps if abs(g[1] - q) < .7]
        out.append((min(near, key=lambda g: abs(g - q)) if near and t > .5 else q, s))
    return cut, out


def cues(marks, total):
    f = lambda w: next((t for t, s in marks if s.lstrip().startswith(w)), None)
    a, b, c = f("Birinchi"), f("Ikkinchi"), f("Uchinchi")
    if None in (a, b, c): a, b, c = (x or total * k for x, k in zip((a, b, c), (.28, .45, .62)))
    end = f("Ketdik") or total - 1.5
    late = [(t, s) for t, s in marks if c + 2 < t < end - 1]
    x = next((t for t, s in late if s.lstrip().startswith(("Oxirida", "Xulosa", "Demak"))), None)
    if x is None: x = late[min(1, len(late) - 1)][0] if late else (c + end) / 2
    return [0, a, b, c, x, end]


def soundtrack(wav, cut, cs, tail, out, tmp):
    v = f"{tmp}/v.wav"
    subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-ss", f"{cut:.3f}", "-i", wav, "-af",
        "highpass=f=70,acompressor=threshold=-20dB:ratio=2:attack=15:release=180,loudnorm=I=-16:TP=-2:LRA=9,"
        f"adelay=250,apad=pad_dur={tail}", "-ar", "48000", "-ac", "1", v])
    import wave
    w = wave.open(v); x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768; n = len(x); sr = 48000
    rng = np.random.default_rng(7); fx = np.zeros(n, np.float32)
    def put(t, s):
        i = max(0, int(t * sr)); s = s[:max(0, n - i)]; fx[i:i + len(s)] += s
    for t in cs[1:]:                                        # sahna almashishi: yengil «vush»
        m = int(.5 * sr); q = np.linspace(0, 1, m); z = rng.standard_normal(m).astype(np.float32)
        lo = np.convolve(z, np.ones(24) / 24, "same"); put(t - .28, .10 * lo * np.sin(math.pi * q) ** 2 * 3)
        m = int(.16 * sr); q = np.arange(m) / sr; put(t + .05, .07 * np.sin(2 * math.pi * (620 + 900 * q) * q) * np.exp(-q * 32))
    t = np.arange(n) / sr; pad = np.zeros(n, np.float32)    # juda past fon ohangi
    for k, ch in enumerate([(130.8, 196, 261.6, 329.6), (110, 164.8, 220, 261.6), (87.3, 174.6, 220, 261.6), (98, 146.8, 196, 246.9)] * 8):
        e = np.clip(1 - np.abs(t - (k * 6 + 3)) / 4, 0, 1)
        if e.any(): pad += e * sum(np.sin(2 * math.pi * f * t) + .5 * np.sin(2 * math.pi * f * 1.003 * t) for f in ch)
    pad *= .0042 * np.clip(t / 1.5, 0, 1) * np.clip((n / sr - t) / 1.5, 0, 1)
    y = np.clip(x + fx + pad, -.98, .98); L = (y * 32767).astype(np.int16)
    o = wave.open(out, "wb"); o.setparams((1, 2, sr, 0, "NONE", "")); o.writeframes(L.tobytes()); o.close()
    st = sr // FPS; m = n // st; r = np.sqrt((x[:m * st].reshape(m, st) ** 2).mean(1)); r = np.clip(r / (np.percentile(r, 95) + 1e-6), 0, 1)
    return n / sr, np.convolve(r, [.25, .5, .25], "same")


# ---------- chizish ----------
def disp(s):
    return re.sub(r"([OoGg])['ʻ’]", "\\1‘", s).replace("'", "’")


def nice(s):
    s = s.replace("QACHON? DEB", "«QACHON?» DEB").lower()
    s = re.sub(r"\bamocrm\b", "AmoCRM", re.sub(r"\bcrm\b", "CRM", s)); s = re.sub(r"\btelegram\b", "Telegram", s)
    i = next((k for k, ch in enumerate(s) if ch.isalnum()), 0)
    return disp(s[:i] + s[i].upper() + s[i + 1:])


class Spr:
    """Oldindan ko'paytirilgan (premultiplied) BGRA bo'lak."""
    def __init__(s, w, h, draw):
        sf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(w * S), int(h * S)); c = cairo.Context(sf); c.scale(S, S); draw(c); sf.flush()
        s.set(np.frombuffer(sf.get_data(), np.uint8).reshape(sf.get_height(), sf.get_stride() // 4, 4)[:, :int(w * S)].copy())
    def set(s, a): s.rgb, s.inv = a[:, :, :3].copy(), cv2.merge([255 - a[:, :, 3]] * 3); s.h, s.w = a.shape[:2]


def blit(F, s, cx, cy, sc=1.0, al=1.0):
    if al <= .004 or sc <= .02: return
    rgb, inv = s.rgb, s.inv
    if abs(sc - 1) > .002:
        d = (max(1, round(s.w * sc)), max(1, round(s.h * sc))); q = cv2.INTER_AREA if sc < .7 else cv2.INTER_LINEAR
        rgb, inv = cv2.resize(rgb, d, interpolation=q), cv2.resize(inv, d, interpolation=q)
    if al < .996:
        rgb = cv2.convertScaleAbs(rgb, alpha=al); inv = cv2.convertScaleAbs(inv, alpha=al, beta=255 * (1 - al))
    h, w = rgb.shape[:2]; x, y = round(cx * S - w / 2), round(cy * S - h / 2)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x0 >= x1 or y0 >= y1: return
    r = F[y0:y1, x0:x1]; k = (slice(y0 - y, y1 - y), slice(x0 - x, x1 - x))
    cv2.add(cv2.multiply(r, inv[k], scale=1 / 255), rgb[k], dst=r)


def rr(c, x, y, w, h, r):
    c.new_sub_path(); p = math.pi
    c.arc(x + w - r, y + r, r, -p / 2, 0); c.arc(x + w - r, y + h - r, r, 0, p / 2); c.arc(x + r, y + h - r, r, p / 2, p); c.arc(x + r, y + r, r, p, 1.5 * p); c.close_path()


def font(c, w, z): c.select_font_face(f"SGrotesk{w}"); c.set_font_size(z)


def text(c, s, x, y, col=WHITE, a=1, al="c"):
    e = c.text_extents(s); c.set_source_rgba(*col, a); c.move_to(x - (e[4] / 2 if al == "c" else e[4] if al == "r" else 0), y); c.show_text(s); c.new_path()


_ic = {}
def icon(c, name, cx, cy, z, col=WHITE, sw=2):
    k = (name, z, col, sw)
    if k not in _ic:
        svg = open(f"{HERE}/icons/{name}.svg").read().replace("currentColor", "#%02x%02x%02x" % tuple(round(v * 255) for v in col)).replace('stroke-width="2"', f'stroke-width="{sw}"')
        f = tempfile.NamedTemporaryFile(suffix=".png"); cairosvg.svg2png(svg.encode(), write_to=f.name, output_width=int(z * S), output_height=int(z * S)); _ic[k] = cairo.ImageSurface.create_from_png(f.name)
    c.save(); c.translate(cx - z / 2, cy - z / 2); c.scale(1 / S, 1 / S); c.set_source_surface(_ic[k], 0, 0); c.paint(); c.restore()


_m = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 8, 8))
def fit(s, width, size, least, lines=3, w=700):
    while True:
        font(_m, w, size); out, cur = [], ""
        for q in s.split():
            t = f"{cur} {q}".strip()
            if _m.text_extents(t)[4] > width and cur: out.append(cur); cur = q
            else: cur = t
        out.append(cur)
        if (len(out) <= lines and max(_m.text_extents(l)[4] for l in out) <= width) or size <= least: return out, size
        size -= 4


def line(s, size, col=WHITE, w=700, a=1):
    font(_m, w, size); n = _m.text_extents(s)[4]
    def d(c): font(c, w, size); text(c, s, (n + 40) / 2, size * 1.02, col, a)
    return Spr(n + 40, size * 1.4, d)


def pill(s, size, bg=GREEN, col=INK):
    font(_m, 700, size); n = _m.text_extents(s)[4]; w, h = n + size * .62, size * 1.34
    def d(c):
        for i in range(12, 0, -1): c.set_source_rgba(*bg, .018); rr(c, 40 - i * 3, 40 - i * 3, w + i * 6, h + i * 6, size * .26 + i * 3); c.fill()
        c.set_source_rgb(*bg); rr(c, 40, 40, w, h, size * .26); c.fill(); font(c, 700, size); text(c, s, 40 + w / 2, 40 + size * 1.0, col)
    return Spr(w + 80, h + 80, d)


def glass(c, x, y, w, h, r, a=.09, edge=.16):
    c.set_source_rgba(1, 1, 1, a); rr(c, x, y, w, h, r); c.fill()
    g = cairo.LinearGradient(x, y, x, y + h); g.add_color_stop_rgba(0, 1, 1, 1, edge); g.add_color_stop_rgba(1, 1, 1, 1, edge * .25)
    c.set_source(g); c.set_line_width(2); rr(c, x + 1, y + 1, w - 2, h - 2, r); c.stroke()


def backdrop(acc, cy):
    q = 4; h, w = H // q, W // q; y, x = np.mgrid[0:h, 0:w].astype(np.float32); y *= q / S; x *= q / S
    t = (y / DH)[..., None]; a, b, c = (np.array(v, np.float32) for v in ((11, 11, 33), (9, 9, 32), (24, 16, 78)))
    im = np.where(t < .5, a + (b - a) * t * 2, b + (c - b) * (t - .5) * 2)
    for px, py, r, col, k in ((150, 420, 620, (88, 74, 220), .50), (980, 1480, 560, (20, 120, 112), .42), (820, 160, 420, (60, 66, 130), .30), (540, cy, 560, tuple(v * 255 for v in acc), .34)):
        g = np.exp(-((x - px) ** 2 + (y - py) ** 2) / (2 * (r * .45) ** 2))[..., None] * k; im = im * (1 - g) + np.array(col, np.float32) * g
    im = cv2.resize(im[..., ::-1].astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
    for i in range(0, W, 90 * S): im[:, i:i + 2] += 3.2                       # juda xira to'r
    for i in range(0, H, 90 * S): im[i:i + 2] += 3.2
    n = np.random.default_rng(3).random((H, W, 1), np.float32)                # tekis o'tish uchun (chiziqlanmasin)
    return np.clip(im + n, 0, 255).astype(np.uint8)


ease = lambda p: 1 - (1 - min(1, max(0, p))) ** 3
def spring(p):
    p = min(1, max(0, p)); return 1 + 2.4 * (p - 1) ** 3 + 1.4 * (p - 1) ** 2


# ---------- bosh sahnalar ----------
def hero(kind):
    if kind == "phone":
        def body(c):
            c.set_source_rgba(0, 0, 0, .35); rr(c, 26, 40, 448, 788, 74); c.fill(); c.set_source_rgb(.13, .13, .24); rr(c, 30, 24, 440, 780, 70); c.fill()
            g = cairo.LinearGradient(0, 40, 0, 790); g.add_color_stop_rgb(0, .22, .18, .58); g.add_color_stop_rgb(1, .05, .06, .19); c.set_source(g); rr(c, 44, 38, 412, 752, 58); c.fill()
            c.set_source_rgb(.03, .03, .08); rr(c, 185, 56, 130, 34, 17); c.fill(); font(c, 700, 44); text(c, "Arxiv talaba", 250, 450)
            c.set_source_rgb(.9, .22, .25); c.arc(150, 690, 54, 0, 7); c.fill(); c.save(); c.translate(150, 690); c.rotate(2.36); icon(c, "phone", 0, 0, 50); c.restore()
        av = Spr(200, 200, lambda c: (c.set_source_rgb(*INDIGO), c.arc(100, 100, 88, 0, 7), c.fill(), icon(c, "users-round", 100, 98, 88)))
        ok = Spr(140, 140, lambda c: (c.set_source_rgb(*GREEN), c.arc(70, 70, 54, 0, 7), c.fill(), icon(c, "phone", 70, 70, 50)))
        ph, wait = Spr(500, 850, body), line(disp("Qo'ng'iroq qilinmoqda…"), 30, (.8, .82, .95), 500); sec = [line(f"00:{i:02d}", 34, MINT, 600) for i in range(60)]
        def draw(F, t, x, y, al, T):
            on = min(6, T * .45); shake = 5 * math.sin(t * 46) * (t % 2 < .7) if .8 < t < on else 0; x += shake; y += 7 * math.sin(t * 1.4)
            blit(F, ph, x, y, 1, al)
            if t < on: rings(F, x, y - 180, 96, t, (.55, .5, 1), al * .9, 90)
            blit(F, av, x, y - 180, 1 + .03 * math.sin(t * 6), al); blit(F, ok, x + 100, y + 266, 1 + (.09 * abs(math.sin(t * 5)) if t < on else 0), al)
            blit(F, wait if t < on else sec[min(59, int(t - on) + 1)], x, y + 88, 1, al)
        return draw
    if kind == "chat":
        def bub(s, me, w):
            def d(c):
                c.set_source_rgba(*(INDIGO if me else (.16, .18, .36)), 1); rr(c, 4, 4, w, 118, 40); c.fill(); font(c, 600, 40); text(c, s, 4 + w / 2, 77)
            return Spr(w + 8, 126, d)
        L = [(bub("Assalomu alaykum!", 1, 440), 200, -250), (bub(disp("Blitz markazidanman"), 1, 480), 180, -110), (bub("Qachon gaplashsak qulay?", 1, 590), 125, 30), (bub("Kechqurun 6 da", 0, 380), -230, 190), (bub(disp("Zo'r, yozib qo'ydim!"), 1, 470), 185, 330)]
        dots = Spr(170, 100, lambda c: (c.set_source_rgb(.16, .18, .36), rr(c, 4, 4, 160, 90, 40), c.fill()))
        def draw(F, t, x, y, al, T):
            g = min(1.6, T / 6.5)
            for i, (s, dx, dy) in enumerate(L):
                p = (t - .9 - i * g) / .4
                if p > 0: blit(F, s, x + dx, y + dy + 40 * (1 - ease(p)), .7 + .3 * spring(p), al * ease(p))
            if .9 + 2.4 * g < t < .9 + 3 * g:
                blit(F, dots, x - 330, y + 190, 1, al)
                for k in range(3): cv2.circle(F, (int((x - 366 + k * 36) * S), int((y + 188 - 9 * max(0, math.sin(t * 9 - k))) * S)), 9 * S, (235, 225, 215), -1, cv2.LINE_AA)
        return draw
    if kind == "crm":
        cols = [("Yangi", (.42, .36, 1)), ("Aloqada", (.20, .52, 1)), ("Uspeshniy", GREEN)]
        def board(c):
            glass(c, 10, 10, 920, 700, 48, .06)
            for i, (n, col) in enumerate(cols):
                x = 40 + i * 294; c.set_source_rgba(1, 1, 1, .05); rr(c, x, 40, 274, 640, 30); c.fill(); c.set_source_rgb(*col); rr(c, x + 24, 66, 226, 10, 5); c.fill(); font(c, 700, 34); text(c, n, x + 137, 126)
                for j in range(3 - i):
                    if i == 0 and j == 0: continue
                    c.set_source_rgba(1, 1, 1, .10); rr(c, x + 20, 156 + j * 160, 234, 140, 22); c.fill(); c.set_source_rgba(1, 1, 1, .28); rr(c, x + 42, 184 + j * 160, 150, 16, 8); c.fill(); c.set_source_rgba(1, 1, 1, .14); rr(c, x + 42, 216 + j * 160, 180, 12, 6); c.fill(); rr(c, x + 42, 240 + j * 160, 110, 12, 6); c.fill()
        def card(col, ok):
            def d(c):
                c.set_source_rgba(0, 0, 0, .3); rr(c, 14, 20, 234, 140, 22); c.fill(); c.set_source_rgb(1, 1, 1); rr(c, 10, 10, 234, 140, 22); c.fill(); c.set_source_rgb(*col); c.arc(56, 56, 26, 0, 7); c.fill(); icon(c, "check" if ok else "users-round", 56, 56, 30, sw=2.6); font(c, 700, 30); text(c, "Talaba", 96, 66, INK, al="l")
                c.set_source_rgba(*INK, .2); rr(c, 32, 100, 180, 12, 6); c.fill(); rr(c, 32, 122, 120, 12, 6); c.fill()
            return Spr(262, 174, d)
        B, C = Spr(940, 720, board), [card(q[1], i == 2) for i, q in enumerate(cols)]
        def draw(F, t, x, y, al, T):
            y += 6 * math.sin(t * 1.3); blit(F, B, x, y, 1, al); a, b = 1.6 + T * .12, 1.6 + T * .42
            p, q = ease((t - a) / .7), ease((t - b) / .7); u = p + q; k = int(round(u)); lift = 26 * (math.sin(math.pi * (u % 1)) if u % 1 else 0)
            blit(F, C[k], x - 293 + 294 * u, y - 133 + (160 * p if u < 1 else 160) * (1 - q) + (320 * 0) - lift, 1 + lift / 500, al)
            if q >= 1: rings(F, x + 295, y - 133, 90, t - b, GREEN, al * .8, 70)
        return draw
    def grid(c):                                            # cal
        glass(c, 10, 10, 780, 720, 48, .07); c.set_source_rgb(*INDIGO); rr(c, 10, 10, 780, 120, 48); c.fill(); c.rectangle(10, 70, 780, 60); c.fill(); font(c, 700, 50); text(c, "Yanvar", 400, 88)
        font(c, 600, 38)
        for d in range(1, 32):
            k = d + 3; text(c, str(d), 82 + (k % 7) * 106, 212 + (k // 7) * 106, WHITE, .82)
    G = Spr(800, 740, grid); hop = Spr(120, 120, lambda c: (c.set_source_rgba(1, 1, 1, .20), rr(c, 12, 12, 96, 96, 28), c.fill()))
    P = lambda d: (82 + ((d + 3) % 7) * 106 - 400, 198 + ((d + 3) // 7) * 106 - 370)
    good = Spr(150, 150, lambda c: ([(c.set_source_rgba(*GREEN, .03), rr(c, 24 - i * 2, 24 - i * 2, 102 + i * 4, 102 + i * 4, 30 + i * 2), c.fill()) for i in range(10)], c.set_source_rgb(*GREEN), rr(c, 24, 24, 102, 102, 30), c.fill(), icon(c, "check", 75, 75, 62, INK, 3)))
    def draw(F, t, x, y, al, T):
        y += 6 * math.sin(t * 1.3); blit(F, G, x, y, 1, al); seq = [4, 9, 16, 11, 22, 15]; g = max(.5, T * .5 / len(seq)); i = int((t - 1.2) / g)
        if t < 1.2: return
        if i < len(seq) - 1:
            a, b, p = P(seq[i]), P(seq[i + 1]), ease(((t - 1.2) / g - i) * 1.8); blit(F, hop, x + a[0] + (b[0] - a[0]) * p, y + a[1] + (b[1] - a[1]) * p, 1, al)
        else:
            u = t - 1.2 - g * (len(seq) - 1); a = P(seq[-1]); rings(F, x + a[0], y + a[1], 60, u, GREEN, al * .8, 70); blit(F, good, x + a[0], y + a[1], .4 + .6 * spring(u / .5), al)
    return draw


def rings(F, cx, cy, r0, t, col, al, spread=170, n=3, per=2.4):
    R = int((r0 + spread + 8) * S); x, y = int(cx * S), int(cy * S); x0, y0, x1, y1 = max(0, x - R), max(0, y - R), min(W, x + R), min(H, y + R)
    if x0 >= x1 or y0 >= y1 or al <= .01: return
    Z = np.zeros((y1 - y0, x1 - x0, 3), np.uint8)
    for k in range(n):
        p = (t / per + k / n) % 1; a = al * (1 - p) ** 1.5 * min(1, p * 8) * .55
        cv2.circle(Z, (x - x0, y - y0), int((r0 + spread * p) * S), tuple(int(v * 255 * a) for v in col[::-1]), 3 * S, cv2.LINE_AA)
    q = F[y0:y1, x0:x1]; cv2.add(q, Z, dst=q)


# ---------- dars ----------
def build(i, it, audio, out, stills=False):
    tmp = tempfile.mkdtemp(); wav = f"{audio}/koda_{i:02d}.wav"
    if not os.path.exists(wav): return print(i, "ovoz hali yo'q", flush=True)
    cut, marks = align(wav, it["voice"], tmp); D = librosa.get_duration(path=wav) - cut
    cs = [0] + [t + .25 for t in cues(marks, D)[1:]]
    T, lv = soundtrack(wav, cut, cs, 1.4, f"{tmp}/a.wav", tmp); N = int(T * FPS)
    print(i, f"kesildi {cut:.1f}s, davomiyligi {T:.1f}s, sahnalar", [round(x, 1) for x in cs], flush=True)
    kind, *ics = LOOK[i]; steps = [nice(b) for _, b in it["slides"][1:]]
    BG = [backdrop(ACC[k], c) for k, c in enumerate((1240, 720, 720, 720, 640, 800))]
    logo = Spr(520, 110, lambda c: (c.set_source_rgb(*INDIGO), rr(c, 10, 14, 82, 82, 24), c.fill(), icon(c, "zap", 51, 55, 46), font(c, 700, 32), text(c, "BLITZ AUDIT", 114, 50, al="l"), font(c, 500, 26), text(c, f"Arxiv darsi · {i + 1}", 114, 86, (.72, .74, .9), al="l")))
    tl, tz = fit(disp(it["topic"]), 900, 116, 68, 4); hl = [pill(s, tz) if k == len(tl) - 1 else line(s, tz) for k, s in enumerate(tl)]
    HERO = hero(kind); ty = 340 + max(0, 3 - len(tl)) * 45; gap = lambda j: j * tz * 1.26 + (tz * .16 if j and j == len(tl) - 1 else 0); hy = ty + gap(len(tl) - 1) + tz
    def disc(name, col, z=190, r=168):
        def d(c):
            for k in range(16, 0, -1): c.set_source_rgba(*col, .016); c.arc(230, 230, r + k * 3.6, 0, 7); c.fill()
            g = cairo.LinearGradient(60, 60, 400, 400); g.add_color_stop_rgb(0, *[min(1, v * 1.15 + .08) for v in col]); g.add_color_stop_rgb(1, *[v * .62 for v in col]); c.set_source(g); c.arc(230, 230, r, 0, 7); c.fill()
            c.set_source_rgba(1, 1, 1, .28); c.set_line_width(3); c.arc(230, 230, r - 2, 0, 7); c.stroke(); icon(c, name, 230, 230, z, sw=1.8)
        return Spr(460, 460, d)
    DI = [disc(ics[k], ACC[k + 1]) for k in range(3)] + [disc("check", GREEN, 200), disc("rocket", INDIGO, 190)]
    lab = [line(f"{k + 1}-QADAM", 40, MINT) for k in range(3)] + [line("XULOSA", 40, MINT)]
    big = [Spr(760, 900, lambda c, k=k: (font(c, 700, 980), text(c, str(k + 1), 380, 800, WHITE, .045))) for k in range(3)]
    ti = []
    for k in range(4):
        ls, z = fit(steps[k], 940 if k < 3 else 840, 112, 72, 3); ti.append(([pill(s, z) if k == 3 else line(s, z) for s in ls], z))
    def row(s):
        def d(c):
            glass(c, 6, 6, 868, 112, 32); c.set_source_rgb(*GREEN); c.arc(70, 62, 30, 0, 7); c.fill(); icon(c, "check", 70, 62, 36, INK, 3.2)
            z = 44; font(c, 600, z)
            while c.text_extents(s)[4] > 730: z -= 2; font(c, 600, z)
            text(c, s, 122, 62 + z * .34, al="l")
        return Spr(880, 124, d)
    RW = [row(s) for s in steps[:3]]; go = line("Ketdik!", 210); gs = line("BLITZ AUDIT", 44, MINT)
    seg0 = Spr(270, 16, lambda c: (c.set_source_rgba(1, 1, 1, .16), rr(c, 3, 3, 264, 10, 5), c.fill()))
    F = np.empty((H, W, 3), np.uint8)
    gx = np.linspace(0, 1, W)[:, None]; bar = np.tile((np.array([255, 120, 125]) * (1 - gx) + np.array([210, 255, 143]) * gx).astype(np.uint8)[None], (6 * S, 1, 1))

    def frame(f):
        t = f / FPS; k = max(j for j in range(6) if t >= cs[j]); u = t - cs[k]
        if k and u < .45: cv2.addWeighted(BG[k - 1], 1 - u / .45, BG[k], u / .45, 0, dst=F)
        else: np.copyto(F, BG[k])
        F[:6 * S] = cv2.convertScaleAbs(F[:6 * S], alpha=1, beta=26); m = int(W * min(1, t / (T - .3))); F[:6 * S, :m] = bar[:, :m]
        nxt = cs[k + 1] if k < 5 else T + 9; o = 1 - ease((t - nxt + .22) / .22)          # sahna oxirida chapga chiqib ketadi
        sx = -90 * (1 - o)
        blit(F, logo, 320, 120, 1, ease(t / .5) if k < 5 else 1 - ease(u / .3))
        if k == 0:
            for j, s in enumerate(hl):
                p = (t - .12 - j * .13) / .55; blit(F, s, 540 + sx, ty + gap(j) + 60 * (1 - ease(p)), 1 if j < len(hl) - 1 else .6 + .4 * spring(p), ease(p) * o)
            p = ease((t - .5) / .7); y = max(1250, hy + 450); HERO(F, t, 540 + sx, y + 140 * (1 - p), p * o, cs[1])
        elif k < 4:
            j = k - 1
            for q in range(3):
                x = 540 + (q - 1) * 290; blit(F, seg0, x, 240, 1, .9)
                v = 1 if q < j else min(1, u / (nxt - cs[k])) if q == j else 0
                if v > .03: cv2.line(F, (int((x - 127) * S), 240 * S), (int((x - 127 + 254 * v) * S), 240 * S), (210, 255, 143), 10 * S, cv2.LINE_AA)
            blit(F, big[j], 800 + sx * .4, 700 - 30 * ease(u / 6), 1, ease(u / .6) * o); y = 660 + 8 * math.sin(u * 1.7)
            rings(F, 540 + sx, y, 172, u, ACC[k], ease(u / .6) * o); blit(F, DI[j], 540 + sx, y, .25 + .75 * spring(u / .6), ease(u / .25) * o)
            blit(F, lab[j], 540 + sx, 950 + 30 * (1 - ease((u - .12) / .4)), 1, ease((u - .12) / .4) * o); ls, z = ti[j]
            for q, s in enumerate(ls):
                p = (u - .2 - q * .11) / .5; blit(F, s, 540 + sx + 220 * (1 - ease(p)), 1065 + q * z * 1.16, 1, ease(p) * o)
            for q in range(j):
                p = 1 if q < j - 1 else (u - .45) / .5; blit(F, RW[q], 540 - 500 * (1 - ease(p)), 1480 + q * 138, 1, ease(p))
        elif k == 4:
            y = 560 + 8 * math.sin(u * 1.7); rings(F, 540, y, 172, u, GREEN, ease(u / .6) * o); blit(F, DI[3], 540 + sx, y, .25 + .75 * spring(u / .6), ease(u / .25) * o)
            blit(F, lab[3], 540 + sx, 850, 1, ease((u - .12) / .4) * o); ls, z = ti[3]
            for q, s in enumerate(ls):
                p = (u - .25 - q * .14) / .5; blit(F, s, 540 + sx, 975 + q * z * 1.42, .55 + .45 * spring(p), ease(p) * o)
            for q in range(3):
                p = 1 if q < 2 else (u - .45) / .5; pop = .035 * math.exp(-((u - 1.2 - q * .28) / .12) ** 2)
                blit(F, RW[q], 540 - 500 * (1 - ease(p)) + sx, 1342 + q * 138 + (138 * (1 - ease(u / .5)) if q < 2 else 0), 1 + pop, ease(p) * o)
        else:
            y = 760 - 60 * ease(u / 1.2) + 10 * math.sin(u * 5); rings(F, 540, y, 172, u + 1, (.5, .45, 1), 1, 260, 4, 1.5)
            blit(F, DI[4], 540, y + 420 * (1 - ease(u / .5)), .4 + .6 * spring(u / .55), ease(u / .2)); blit(F, go, 540, 1090, .4 + .6 * spring((u - .08) / .5), ease((u - .08) / .25)); blit(F, gs, 540, 1240, 1, ease((u - .4) / .4))
        a = lv[min(f, len(lv) - 1)]
        for j in range(33):                                 # ovoz to'lqini
            z = a * (.35 + .65 * abs(math.sin(t * 8 + j * 1.7))) * math.cos((j - 16) / 17 * 1.45); hh = 4 + 40 * max(0, z); x = 540 + (j - 16) * 17; w = j / 32
            cv2.line(F, (int(x * S), int((1850 - hh / 2) * S)), (int(x * S), int((1850 + hh / 2) * S)), (int(255 - 45 * w), int(120 + 135 * w), int(125 + 18 * w)), 7 * S, cv2.LINE_AA)
        return F

    if stills:
        for n, t in enumerate([.45, min(3.2, cs[1] - 1), cs[1] - 1.2, cs[1] + .28, cs[2] - 1, cs[3] - 1, cs[4] - 1, cs[4] + .4, cs[5] - .6, T - .8]):
            cv2.imwrite(f"{out}/k{i:02d}_{n}.jpg", cv2.resize(frame(int(t * FPS)), None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA), [1, 92])
        cv2.imwrite(f"{out}/k{i:02d}_full.png", frame(int((cs[2] - 1) * FPS))); return
    fin, part = f"{out}/v{i:02d}.mp4", f"{out}/_v{i:02d}.mp4"
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", f"{tmp}/a.wav",
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-maxrate", "8M", "-bufsize", "16M", "-g", "60",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", part], stdin=subprocess.PIPE)
    for f in range(N): ff.stdin.write(frame(f).data)
    ff.stdin.close()
    if ff.wait(): raise SystemExit(f"ffmpeg xatosi: {i}")
    os.replace(part, fin)
    cv2.imwrite(f"{out}/v{i:02d}.jpg", cv2.resize(frame(int(min(3.2, cs[1] - 1) * FPS)), (180, 320), interpolation=cv2.INTER_AREA), [1, 88])
    print(i, "tayyor", os.path.getsize(fin) // 1024, "KB", N, "kadr", flush=True)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]; items = json.load(open(f"{ROOT}/bank/videos.json", encoding="utf-8")); os.makedirs(a[1], exist_ok=True)
    for i in ([int(x) for x in a[2:]] or range(len(items))): build(i, items[i], a[0], a[1], "--kadr" in sys.argv)
