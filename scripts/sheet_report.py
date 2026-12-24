"""Google Sheets varag'idan qisqa xulosa + to'liq PDF ni Telegram'ga yuboradi.

python scripts/sheet_report.py sotuv|guruhsiz [--dry fayl.xlsx | --check]
Muhit: REPORT_BOT_TOKEN, REPORT_CHAT_ID, SOTUV_SHEET_ID / GURUHSIZ_SHEET_ID, ixtiyoriy GOOGLE_SA_JSON.
GOOGLE_SA_JSON bo'lmasa, jadval "havolasi bor har kim ko'ra oladi" bo'lishi kerak.
DIQQAT: repo ochiq — jurnalga (print) xulosa matni yoki ism-telefon yozilmaydi.
"""
import collections
import datetime as dt
import html
import io
import json
import os
import re
import sys
import time
import warnings

import openpyxl

warnings.filterwarnings("ignore")
TZ = dt.timezone(dt.timedelta(hours=5))
OY = ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"]
REPORTS = {
    "sotuv": {"id_env": "SOTUV_SHEET_ID", "tab": "Sotuv1", "pdf": "Sotuv_{d}.pdf"},
    "guruhsiz": {"id_env": "GURUHSIZ_SHEET_ID", "tab": "Guruhsiz", "pdf": "Guruhsiz_{d}.pdf"},
}
esc = lambda x: html.escape(str(x), quote=False)
b = lambda x: f"<b>{esc(x)}</b>"
s = lambda x: re.sub(r"\s+", " ", str(x if x is not None else "")).strip()


def day(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", s(v)) or None
    if m:
        return dt.date(*map(int, m.groups()))
    m = re.match(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", s(v))
    return dt.date(int(m[3]), int(m[2]), int(m[1])) if m else None


def fil(v):
    v = re.sub(r"\s*branch$", "", s(v), flags=re.I)
    return {"bukhoro": "Buxoro", "fargona": "Farg'ona"}.get(v.lower(), v)


def tab(wb, name):
    for w in wb.worksheets:
        if w.title.strip().lower() == name.lower():
            return w
    raise ValueError(f"«{name}» varag'i topilmadi")


def pairs(c, n=None):
    return " · ".join(f"{esc(k)} {v}" for k, v in c.most_common(n))


def sotuv(wb, today):
    """Sotuv1: B=holat (142 = uspeshniy), C=ism, F=filial, G=audit xodimi, I=sana."""
    rows = []
    for r in tab(wb, "Sotuv1").iter_rows(min_row=1, max_col=9, values_only=True):
        d = day(r[8])
        if d and (s(r[2]) or s(r[3])):
            rows.append((d, s(r[1]) == "142", fil(r[5]), s(r[6]).split(" ")[0] or "Belgilanmagan"))
    if not rows:
        return f"📊 {b('Arxiv sotuv · ' + today.strftime('%d.%m'))}\nBu oy varaqqa hali sotuv yozilmagan."
    y = today - dt.timedelta(1)
    month = max(d.replace(day=1) for d, *_ in rows)
    M = [r for r in rows if r[0].replace(day=1) == month]
    sold = [r for r in M if r[1]]
    ys = [r for r in rows if r[0] == y]
    who, br = collections.Counter(r[3] for r in sold), collections.Counter(r[2] or "Filialsiz" for r in sold)
    yw = collections.Counter(r[3] for r in ys if r[1])
    out = [f"📊 {b('Arxiv sotuv · ' + today.strftime('%d.%m'))}", ""]
    if ys:
        out.append(f"Kecha: {b(sum(r[1] for r in ys))} sotuv, {len(ys)} keldi" + (f" ({pairs(yw)})" if yw else ""))
    else:
        out.append("Kecha: varaqqa yozilmagan")
    out.append(f"{OY[month.month - 1]}: {b(len(sold))} sotuv, {len(M)} keldi ({round(len(sold) / len(M) * 100)}%)")
    out += ["", "👤 " + pairs(who), "🏢 " + pairs(br, 4)]
    weak = [(k, v) for k, v in reversed(br.most_common()) if v <= max(br.values()) * 0.3][:3]
    if weak:
        out.append("⚠️ Sust: " + " · ".join(f"{esc(k)} {v}" for k, v in weak))
    return "\n".join(out)


def guruhsiz(wb, today):
    """Guruhsiz: B=ism, D=filial, F=hodim, G=sana, I=holat; P ustunidagi «Plan» — oylik reja."""
    w = tab(wb, "Guruhsiz")
    V = [list(r) for r in w.iter_rows(values_only=True, max_col=21)]
    rows = [(s(r[5]), day(r[6]), fil(r[3]), s(r[8])) for r in V[1:] if s(r[1]) and s(r[5])]
    if not rows:
        return f"👥 {b('Guruhsiz · ' + today.strftime('%d.%m'))}\nVaraqqa hali talaba yozilmagan."
    n = len(rows)
    st = collections.Counter("f" if "Faol" in r[3] else "s" if "Sinov" in r[3] else "k" for r in rows)
    fresh = sum(1 for r in rows if r[1] and 0 < (today - r[1]).days <= 2)
    plan, pc = {}, None
    for r in V[:8]:
        for j, c in enumerate(r):
            if s(c).lower() == "plan":
                pc = j
        if pc and pc < len(r) and isinstance(r[pc], (int, float)):
            plan[re.sub(r"^[\d.\s]+", "", s(r[pc - 1])).strip()] = int(r[pc])
    out = [f"👥 {b('Guruhsiz · ' + today.strftime('%d.%m'))}", "",
           f"Yozilgan: {b(n)}" + (f" (oxirgi 2 kunda +{fresh})" if fresh else " (oxirgi 2 kunda yangi yozuv yo'q)"),
           f"✅ Qaytdi {b(st['f'])} ({round(st['f'] / n * 100)}%) · 🕐 Sinovda {st['s']} · ❌ Kelmadi {st['k']}", ""]
    for h, c in collections.Counter(r[0] for r in rows).most_common():
        f = sum(1 for r in rows if r[0] == h and "Faol" in r[3])
        k = sum(1 for r in rows if r[0] == h and "Faol" not in r[3] and "Sinov" not in r[3])
        p = plan.get(h)
        out.append(f"👤 {esc(h)}: {b(f)}" + (f"/{p} ({round(f / p * 100)}%)" if p else " faol") + f" · kelmadi {k}")
    lost = collections.Counter(r[2] for r in rows if r[2] and "Faol" not in r[3] and "Sinov" not in r[3])
    if lost:
        out += ["", "⚠️ Ko'p kelmagan: " + pairs(lost, 3)]
    return "\n".join(out)


def export(file_id, fmt, gid=None):
    import requests
    url = f"https://docs.google.com/spreadsheets/d/{file_id}/export?format={fmt}"
    if gid is not None:
        url += f"&gid={gid}&portrait=true&fitw=true&gridlines=false"
    headers = {}
    sa = os.environ.get("GOOGLE_SA_JSON", "").strip()
    if sa:
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account
        cred = service_account.Credentials.from_service_account_info(
            json.loads(sa), scopes=["https://www.googleapis.com/auth/drive.readonly"])
        cred.refresh(Request())
        headers["Authorization"] = f"Bearer {cred.token}"
    sig = b"%PDF" if fmt == "pdf" else b"PK"
    code = 0
    for i in range(3):
        r = requests.get(url, headers=headers, timeout=120)
        code = r.status_code
        if code == 200 and r.content.startswith(sig):
            return r.content
        time.sleep(8 * (i + 1))
    raise RuntimeError(f"Jadvalni yuklab bo'lmadi (HTTP {code}). Ruxsatni tekshiring.")


def tg(method, data, files=None):
    import requests
    url = f"https://api.telegram.org/bot{os.environ['REPORT_BOT_TOKEN']}/{method}"
    for i in range(3):
        try:
            j = requests.post(url, data=data, files=files, timeout=120).json()
        except Exception as e:
            j = {"description": type(e).__name__}
        if j.get("ok"):
            print(method, "ok")
            return True
        print(method, "xato:", j.get("description"))
        time.sleep(5)
    return False


def main(kind, dry=None, check=False):
    cfg, today = REPORTS[kind], dt.datetime.now(TZ).date()
    make = {"sotuv": sotuv, "guruhsiz": guruhsiz}[kind]
    if check:   # yubormaydi: jadval o'qilyaptimi va xulosa tuzilyaptimi — faqat hajmi ko'rsatiladi
        sheet = os.environ[cfg["id_env"]].strip()
        text = make(openpyxl.load_workbook(io.BytesIO(export(sheet, "xlsx")), data_only=True), today)
        print(kind, "xulosa", len(text), "belgi,", text.count("\n") + 1, "qator; PDF", len(pages(export(sheet, "pdf"), kind)) // 1024, "KB")
        return 0
    if dry:
        print(make(openpyxl.load_workbook(dry, data_only=True), today))
        return 0
    sheet, chat = os.environ[cfg["id_env"]].strip(), os.environ["REPORT_CHAT_ID"]
    text = make(openpyxl.load_workbook(io.BytesIO(export(sheet, "xlsx")), data_only=True), today)
    if not tg("sendMessage", {"chat_id": chat, "text": text, "parse_mode": "HTML"}):
        return 1
    try:   # to'liq ro'yxat — bitta PDF; chiqmasa ham xulosa yuborilgan hisoblanadi
        pdf = pages(export(sheet, "pdf"), kind)
        tg("sendDocument", {"chat_id": chat, "caption": "To'liq ro'yxat"},
           {"document": (cfg["pdf"].format(d=today.isoformat()), pdf, "application/pdf")})
    except Exception as e:
        print("PDF chiqmadi:", type(e).__name__)
    return 0


def pages(data, kind):
    """Butun jadval PDF'idan faqat kerakli varaq sahifalarini qoldiradi."""
    import logging
    from pypdf import PdfReader, PdfWriter
    logging.disable(logging.CRITICAL)
    rd, wr = PdfReader(io.BytesIO(data)), PdfWriter()
    key = {"sotuv": "Administrator", "guruhsiz": "Hodim Sana"}[kind]
    for p in rd.pages:
        if key in (p.extract_text() or ""):
            wr.add_page(p)
    if not wr.pages:
        return data
    out = io.BytesIO()
    wr.write(out)
    return out.getvalue()


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(main(a[0], a[a.index("--dry") + 1] if "--dry" in a else None, "--check" in a))
