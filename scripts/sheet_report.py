"""Google Sheets varag'ini PDF + rasm qilib Telegram'ga yuboradi.

python scripts/sheet_report.py sotuv|guruhsiz
Muhit: REPORT_BOT_TOKEN, REPORT_CHAT_ID, SOTUV_SHEET_ID / GURUHSIZ_SHEET_ID, ixtiyoriy GOOGLE_SA_JSON (service account JSON matni).
GOOGLE_SA_JSON bo'lmasa, jadval "havolasi bor har kim ko'ra oladi" bo'lishi kerak.
"""
import datetime as dt, glob, json, logging, os, shutil, subprocess, sys, tempfile, time
import requests
from pypdf import PdfReader, PdfWriter

logging.disable(logging.CRITICAL)
REPORTS = {
    "sotuv": {"id_env": "SOTUV_SHEET_ID", "match": "Administrator",
              "photo": "📊 Sotuv hisoboti — {d}", "pdf": "Sotuv_{d}.pdf", "doc": "Sotuv1 — {d} (PDF)"},
    "guruhsiz": {"id_env": "GURUHSIZ_SHEET_ID", "match": "Hodim Sana Summa",
                 "photo": "👥 Guruhsiz holati — {d}", "pdf": "Guruhsiz_{d}.pdf", "doc": "Guruhsiz — {d} (PDF)"},
}


def get_pdf(file_id):
    url = f"https://docs.google.com/spreadsheets/d/{file_id}/export?format=pdf"
    headers = {}
    sa = os.environ.get("GOOGLE_SA_JSON", "").strip()
    if sa:
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request
        cred = service_account.Credentials.from_service_account_info(
            json.loads(sa), scopes=["https://www.googleapis.com/auth/drive.readonly"])
        cred.refresh(Request())
        headers["Authorization"] = f"Bearer {cred.token}"
    r = requests.get(url, headers=headers, timeout=120)
    if r.status_code != 200 or not r.content.startswith(b"%PDF"):
        raise SystemExit(f"Jadvalni yuklab bo'lmadi (HTTP {r.status_code}). Ruxsatni tekshiring: "
                         "service account'ga ulashilganmi yoki havola ochiqmi?")
    return r.content


def tg(method, data, files=None):
    url = f"https://api.telegram.org/bot{os.environ['REPORT_BOT_TOKEN']}/{method}"
    for i in range(2):
        fh = {k: open(v, "rb") for k, v in (files or {}).items()}
        try:
            j = requests.post(url, data=data, files=fh, timeout=120).json()
        finally:
            for f in fh.values(): f.close()
        if j.get("ok"):
            print(method, "ok"); return True
        print(method, "xato:", j.get("description")); time.sleep(5)
    return False


def main(kind):
    cfg = REPORTS[kind]
    d = dt.datetime.now(dt.timezone(dt.timedelta(hours=5))).strftime("%Y-%m-%d")
    w = tempfile.mkdtemp()
    sheet_id = os.environ.get(cfg["id_env"], "").strip()
    if not sheet_id:
        raise SystemExit(f"{cfg['id_env']} secret o'rnatilmagan (GitHub → Settings → Secrets → Actions).")
    open(f"{w}/all.pdf", "wb").write(get_pdf(sheet_id))
    reader, writer = PdfReader(f"{w}/all.pdf"), PdfWriter()
    for p in reader.pages:
        if cfg["match"] in (p.extract_text() or ""):
            writer.add_page(p)
    note = ""
    if not writer.pages:
        writer = PdfWriter(clone_from=reader); note = " (varaq topilmadi — butun jadval)"
    pdf = f"{w}/{cfg['pdf'].format(d=d)}"
    with open(pdf, "wb") as f: writer.write(f)
    subprocess.check_call(["pdftoppm", "-r", "170", "-png", pdf, f"{w}/img"])
    imgs = sorted(glob.glob(f"{w}/img*.png"))
    chat = os.environ["REPORT_CHAT_ID"]
    cap = cfg["photo"].format(d=d) + note
    ok = True
    if len(imgs) == 1:
        ok &= tg("sendPhoto", {"chat_id": chat, "caption": cap}, {"photo": imgs[0]})
    for g in range(0, len(imgs), 10) if len(imgs) > 1 else []:
        chunk = imgs[g:g + 10]
        media = [{"type": "photo", "media": f"attach://p{i}", **({"caption": cap} if g == 0 and i == 0 else {})}
                 for i in range(len(chunk))]
        ok &= tg("sendMediaGroup", {"chat_id": chat, "media": json.dumps(media, ensure_ascii=False)},
                 {f"p{i}": p for i, p in enumerate(chunk)})
    ok &= tg("sendDocument", {"chat_id": chat, "caption": cfg["doc"].format(d=d)}, {"document": pdf})
    shutil.rmtree(w, ignore_errors=True)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1])
