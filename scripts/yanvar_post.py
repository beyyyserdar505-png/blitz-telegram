"""«Blitz-Yanvarga» Telegram guruhiga 2 kunda bir post (yanvar chegirmalari).

GitHub Actions:  python scripts/yanvar_post.py [YYYY-MM-DD] [--dry] [--find]
Muhit: BLITZ_BOT_TOKEN (shart), YANVAR_CHAT_ID (ixtiyoriy).

Guruh ID topilishi tartibi: YANVAR_CHAT_ID -> bank/yanvar_chat_id.txt -> getUpdates
(bot guruhga qo'shilgandan keyin 24 soat ichida nomi «Blitz-Yanvarga» bo'lgan guruhni topadi
va ID'ni faylga yozadi; workflow uni repoga commit qiladi).
Faqat standart kutubxona.
"""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANK = os.path.join(ROOT, "bank")
ID_FILE = os.path.join(BANK, "yanvar_chat_id.txt")
BANNER = os.path.join(BANK, "yanvar-banner.jpg")
START = dt.date(2026, 12, 17)
TZ = dt.timezone(dt.timedelta(hours=5))
TITLE = "blitz-yanvarga"


class TgError(Exception):
    def __init__(self, data):
        super().__init__(data.get("description"))
        self.data = data


def api(method, fields=None, files=None):
    token = os.environ["BLITZ_BOT_TOKEN"]
    url = f"https://api.telegram.org/bot{token}/{method}"
    if files:
        b = uuid.uuid4().hex
        parts = []
        for k, v in (fields or {}).items():
            parts.append(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
        for k, (fname, data, ctype) in files.items():
            parts += [f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{fname}\"\r\nContent-Type: {ctype}\r\n\r\n".encode(), data, b"\r\n"]
        parts.append(f"--{b}--\r\n".encode())
        req = urllib.request.Request(url, b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={b}"})
    else:
        req = urllib.request.Request(url, urllib.parse.urlencode(fields or {}).encode())
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        data = json.load(e)
    if not data.get("ok"):
        raise TgError(data)
    return data["result"]


def find_chats():
    found = {}
    for u in api("getUpdates", {"allowed_updates": json.dumps(["message", "my_chat_member"])}):
        for key in ("my_chat_member", "message"):
            chat = (u.get(key) or {}).get("chat")
            if chat and chat.get("type") in ("group", "supergroup"):
                found[chat["id"]] = chat.get("title", "")
    return found


def chat_id():
    cid = os.environ.get("YANVAR_CHAT_ID", "").strip()
    if cid:
        return cid
    if os.path.exists(ID_FILE):
        return open(ID_FILE).read().strip()
    for cid, title in find_chats().items():
        if title.strip().lower().startswith(TITLE):
            save_id(cid)
            return str(cid)
    sys.exit("«Blitz-Yanvarga» guruhi topilmadi: botni guruhga qo'shing (va 24 soat ichida workflow'ni ishga tushiring).")


def save_id(cid):
    with open(ID_FILE, "w") as f:
        f.write(f"{cid}\n")
    print(f"Guruh ID saqlandi: {cid}")


def send(cid, text, with_banner):
    if with_banner:
        with open(BANNER, "rb") as f:
            return api("sendPhoto", {"chat_id": cid, "caption": text, "parse_mode": "HTML"},
                       {"photo": ("blitz-yanvar.jpg", f.read(), "image/jpeg")})
    return api("sendMessage", {"chat_id": cid, "text": text, "parse_mode": "HTML"})


def main():
    args = [a for a in sys.argv[1:] if a]
    if "--find" in args:
        for cid, title in find_chats().items():
            print(cid, title)
        return
    if "--save-id" in args:
        print("Guruh ID:", chat_id())
        return
    dates = [a for a in args if not a.startswith("--")]
    day = dt.date.fromisoformat(dates[0]) if dates else dt.datetime.now(TZ).date()
    posts = json.load(open(os.path.join(BANK, "yanvar.json"), encoding="utf-8"))
    # cron "*/2" oyning toq kunlarida ishlaydi; shu kunlarni sanab, post takrorlanmasin
    n = max(0, sum(1 for i in range((day - START).days + 1) if (START + dt.timedelta(i)).day % 2 == 1) - 1)
    text = posts[n % len(posts)]
    banner = n % 3 == 0
    print(f"{day}: post #{n % len(posts)} (banner={banner})\n{text}")
    if "--dry" in args:
        return
    cid = chat_id()
    try:
        send(cid, text, banner)
    except TgError as e:
        new = (e.data.get("parameters") or {}).get("migrate_to_chat_id")
        if not new:
            raise
        save_id(new)  # guruh supergroup'ga aylangan
        send(new, text, banner)
    print("Yuborildi.")


if __name__ == "__main__":
    main()
