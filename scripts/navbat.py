"""Navbatchi: hisobot va postlarni Toshkent vaqti bilan aynan belgilangan daqiqada yuboradi.

Nega kerak: GitHub'ning o'z jadvali 5–17 soat kechikib ishga tushiryapti (12:00 dagi hisobot 19:30 da ketgan).
Yechim: workflow kun bo'yi tez-tez uyg'onadi; navbatchi yaqin vazifaga qancha qolganini hisoblab, o'sha daqiqagacha
kutib turadi va yuboradi. Kechikib uyg'onsa — darhol yuboradi. Yuborilgani state/sent.json ga yoziladi, shuning uchun
bir kunda ikki marta ketmaydi. Repo ochiq: bu faylga va jurnalga faqat sana yoziladi, talaba ma'lumoti emas.

python scripts/navbat.py [--dry]
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "state", "sent.json")
TZ = dt.timezone(dt.timedelta(hours=5))   # Asia/Tashkent
MAX_RUN = 5 * 3600 + 35 * 60              # GitHub bitta ishga 6 soat beradi
LAST_HOUR = 22                            # shundan kech bo'lsa, tunda bezovta qilinmaydi — ertaga yuboriladi

# id, vaqt, necha kunda bir, buyruq
JOBS = [
    ("kanal", "08:47", 1, ["api/blitz-post.py"]),
    ("yanvar", "09:47", 2, ["scripts/yanvar_post.py"]),
    ("sotuv", "12:00", 1, ["scripts/sheet_report.py", "sotuv"]),
    ("guruhsiz", "12:00", 2, ["scripts/sheet_report.py", "guruhsiz"]),
]


def now():
    return dt.datetime.now(TZ)


def load():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def plan(state, t):
    """(hozir yuboriladiganlar, bugungi keyingi vazifa vaqti)"""
    due, nxt = [], None
    for jid, hm, every, cmd in JOBS:
        last = state.get(jid)
        if last and (t.date() - dt.date.fromisoformat(last)).days < every:
            continue
        h, m = map(int, hm.split(":"))
        at = t.replace(hour=h, minute=m, second=0, microsecond=0)
        if t >= at:
            if t.hour < LAST_HOUR:
                due.append((jid, cmd))
        elif nxt is None or at < nxt:
            nxt = at
    return due, nxt


def git(*a, check=True):
    return subprocess.run(["git", *a], cwd=ROOT, check=check, capture_output=True, text=True)


def pull():
    git("fetch", "-q", "origin", "main", check=False)
    git("reset", "-q", "--hard", "origin/main", check=False)


def save(jid, day):
    """Yuborildi degan belgini saqlaydi. Boshqa commit aralashsa — qayta uriniladi."""
    for i in range(6):
        pull()
        st = load()
        st[jid] = day
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(st, f, indent=1, sort_keys=True)
            f.write("\n")
        git("add", "state/sent.json")
        git("commit", "-q", "-m", f"{jid}: {day} yuborildi")
        if git("push", "-q", "origin", "HEAD:main", check=False).returncode == 0:
            return True
        time.sleep(3 + 3 * i)
    print("DIQQAT: holat saqlanmadi", jid)
    return False


def another_running():
    """Oldinroq boshlangan navbatchi ishlab turgan bo'lsa — bu ishga hojat yo'q."""
    repo, me, tok = (os.environ.get(k) for k in ("GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_TOKEN"))
    if not (repo and me and tok):
        return False
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/workflows/navbat.yml/runs?status=in_progress&per_page=20",
        headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return any(x["id"] < int(me) for x in json.load(r)["workflow_runs"])
    except Exception as e:   # tekshirib bo'lmasa — hisobot ketmay qolgandan ko'ra davom etgan yaxshi
        print("Boshqa navbatchini tekshirib bo'lmadi:", e)
        return False


def main():
    dry, t0, failed = "--dry" in sys.argv, time.time(), {}
    if dry:
        due, nxt = plan(load(), now())
        print("hozir:", [d[0] for d in due], "keyingi:", nxt)
        return 0
    if another_running():
        print("Boshqa navbatchi kutib turibdi — chiqildi.")
        return 0
    while True:
        pull()
        due, nxt = plan(load(), now())
        due = [d for d in due if failed.get(d[0], 0) < 3]
        for jid, cmd in due:
            print(f"{now():%H:%M:%S} {jid} yuborilmoqda", flush=True)
            ok = subprocess.run([sys.executable, *cmd], cwd=ROOT).returncode == 0
            if ok:
                save(jid, now().date().isoformat())
            else:
                failed[jid] = failed.get(jid, 0) + 1
                print(f"{jid}: xato ({failed[jid]}-urinish)", flush=True)
        if any(0 < failed.get(j, 0) < 3 for j, _ in due):
            time.sleep(120)                       # 2 daqiqadan keyin qayta urinish
            continue
        if not nxt:
            break
        wait = (nxt - now()).total_seconds()
        if time.time() - t0 + wait > MAX_RUN:
            print(f"Keyingi vazifa {nxt:%H:%M} — uzoq, keyingi navbatchi kutadi.")
            break
        print(f"Keyingi vazifa {nxt:%H:%M}, {wait / 60:.0f} daqiqa kutiladi", flush=True)
        time.sleep(max(0, wait) + 1)
    return 1 if any(v >= 3 for v in failed.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
