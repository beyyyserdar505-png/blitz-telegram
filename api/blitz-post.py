"""Blitz Audit kanaliga kunlik 3 ta post: motivatsiya, dumaloq video dars + izoh, qo'ng'iroq skripti.

Vercel Cron:  GET /api/blitz-post   (Authorization: Bearer $CRON_SECRET)
Qo'lda:       GET /api/blitz-post?date=2026-12-10&only=motiv,video,script  (+ o'sha header)
Terminal/GitHub Actions:  python api/blitz-post.py [YYYY-MM-DD] [--dry]

Muhit o'zgaruvchilari: BLITZ_BOT_TOKEN, BLITZ_CHAT_ID, CRON_SECRET
Faqat standart kutubxona ishlatiladi (urllib) — qo'shimcha paket kerak emas.
"""
import datetime as dt
import json
import os
import sys
import time
import uuid
import urllib.request
import urllib.parse
from http.server import BaseHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANK = os.path.join(ROOT, "bank")
START = dt.date(2026, 12, 10)  # bank shu kundan boshlab aylanadi
TZ = dt.timezone(dt.timedelta(hours=5))  # Asia/Tashkent


def _load(name):
    with open(os.path.join(BANK, name), encoding="utf-8") as f:
        return json.load(f)


def pick(day):
    """Sanaga qarab bankdan postlarni tanlaydi (deterministik)."""
    n = (day - START).days
    mot = _load("motivation.json")
    wd = day.weekday()
    week = n // 7
    if wd == 0:
        m = mot["monday"][week % len(mot["monday"])]
    elif wd == 4:
        m = mot["friday"][week % len(mot["friday"])]
    else:
        m = mot["regular"][(n + 1) % len(mot["regular"])]
    vids = _load("videos.json")
    vi = n % len(vids)
    scripts = _load("scripts.json")
    s = scripts[n % len(scripts)]
    return {"motiv": m, "video": vids[vi], "video_file": os.path.join(BANK, "videos", f"v{vi:02d}.mp4"), "script": s}


def _multipart(fields, files):
    b = uuid.uuid4().hex
    out = []
    for k, v in fields.items():
        out += [f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()]
    for k, (fname, data, ctype) in files.items():
        out += [f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{fname}\"\r\nContent-Type: {ctype}\r\n\r\n".encode(), data, b"\r\n"]
    out.append(f"--{b}--\r\n".encode())
    return b"".join(out), f"multipart/form-data; boundary={b}"


def tg(method, fields, files=None, tries=3):
    token = os.environ["BLITZ_BOT_TOKEN"]
    url = f"https://api.telegram.org/bot{token}/{method}"
    last = None
    for i in range(tries):
        try:
            if files:
                body, ctype = _multipart(fields, files)
            else:
                body, ctype = urllib.parse.urlencode(fields).encode(), "application/x-www-form-urlencoded"
            req = urllib.request.Request(url, data=body, headers={"Content-Type": ctype})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    j = json.loads(r.read())
            except urllib.error.HTTPError as e:
                j = json.loads(e.read() or b"{}")
            if j.get("ok"):
                return {"method": method, "ok": True, "message_id": j["result"]["message_id"]}
            last = j.get("description", str(j))
        except Exception as e:  # tarmoq xatosi
            last = str(e)
        if i < tries - 1:
            time.sleep(5)
    return {"method": method, "ok": False, "error": last}


def run(day=None, only=("motiv", "video", "script"), dry=False):
    day = day or dt.datetime.now(TZ).date()
    p = pick(day)
    chat = os.environ.get("BLITZ_CHAT_ID", "")
    res = {"date": day.isoformat(), "motiv": p["motiv"]["theme"], "video": p["video"]["topic"], "script": p["script"]["topic"], "sent": []}
    if dry:
        return res
    if "motiv" in only:
        res["sent"].append(tg("sendMessage", {"chat_id": chat, "text": p["motiv"]["text"]}))
    if "video" in only and p["video"].get("ovoz") != "koda":   # yangi ovoz hali yozilmagan — sun'iy ovozli video o'rniga dars matni
        res["sent"].append(tg("sendMessage", {"chat_id": chat, "text": p["video"]["caption"]}))
    elif "video" in only:
        with open(p["video_file"], "rb") as f:
            data = f.read()
        r = tg("sendVideoNote", {"chat_id": chat, "length": 640, "duration": p["video"].get("duration", 45)},
               {"video_note": ("dars.mp4", data, "video/mp4")})
        res["sent"].append(r)
        if r["ok"]:
            res["sent"].append(tg("sendMessage", {"chat_id": chat, "text": p["video"]["caption"]}))
    if "script" in only:
        res["sent"].append(tg("sendMessage", {"chat_id": chat, "text": p["script"]["text"]}))
    res["ok"] = all(s["ok"] for s in res["sent"])
    return res


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        secret = os.environ.get("CRON_SECRET")
        if not secret or self.headers.get("Authorization") != f"Bearer {secret}":
            self.send_response(401); self.end_headers(); self.wfile.write(b"unauthorized"); return
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        day = dt.date.fromisoformat(q["date"][0]) if "date" in q else None
        only = tuple(q["only"][0].split(",")) if "only" in q else ("motiv", "video", "script")
        res = run(day, only, dry="dry" in q)
        self.send_response(200 if res.get("ok", True) else 500)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(res, ensure_ascii=False).encode())


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    day = dt.date.fromisoformat(args[0]) if args else None
    res = run(day, dry="--dry" in sys.argv)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    sys.exit(0 if res.get("ok", True) else 1)
