"""amoCRM'dagi natija qilgan talabalarni Google Sheets'ga yozadi.

python scripts/natija_sync.py
Muhit:
  AMO_TOKEN         — amoCRM uzoq muddatli token (Integratsiya → Kalitlar va kirish)
  AMO_DOMAIN        — ixtiyoriy, standart: blitznemistili.amocrm.ru
  NATIJA_SHEET_ID   — jadval ID'si (havoladagi /d/ dan keyingi qism)
  GOOGLE_SA_JSON    — service account JSON matni (jadvalga Muharrir sifatida ulashilgan bo'lsin)

Nima yangilanadi:
  «Barchasi» varag'i A:K — to'liq qayta yoziladi.
  «Hududlar» varag'i — sarlavha (sana) va B4:B12 sonlari.
  Hudud varaqlari (Toshkent, Samarqand, ...) «Barchasi»dan formula bilan olinadi, ularga tegilmaydi.

Natija qilgan = «Audit: bo'lim» voronkasining «Visa / sertifikat olgan» bosqichi
yoki «Natija» / «Arxiv: Sertifikat/Visa» tegi bor lid. Bir telefon — bir qator.
"""
import datetime as dt, json, os, re, sys, time
import requests

DOMAIN = os.environ.get("AMO_DOMAIN", "blitznemistili.amocrm.ru").strip()
AUDIT_PIPELINE, NATIJA_STATUS = 9960058, 80919854
HUDUD_FIELD, FILIAL_FIELD = 1197993, 749533
NATIJA_TAGS = re.compile(r"^(natija|arxiv: sertifikat/visa)$", re.I)
HEADER = ["№", "Ism familiya", "Telefon", "Yashash hududi", "Filial", "Sertifikat (teg/izohdan)",
          "amoCRM bosqichi", "Teglar", "Izoh (oxirgi tegishli)", "Lid yaratilgan", "amoCRM havola"]
TZ = dt.timezone(dt.timedelta(hours=5))

S = requests.Session()


def amo(path, params=None):
    url = f"https://{DOMAIN}{path}"
    for attempt in range(6):
        r = S.get(url, params=params, timeout=60)
        if r.status_code == 204:
            return None
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(2 + attempt * 3); continue
        raise SystemExit(f"amoCRM xatosi {r.status_code} ({path}): {r.text[:300]}")
    raise SystemExit(f"amoCRM javob bermadi: {path}")


def fv(entity, fid):
    for f in entity.get("custom_fields_values") or []:
        if f.get("field_id") == fid:
            return ", ".join(str(v.get("value")) for v in f.get("values") or [])
    return ""


def phones(contact):
    out = []
    for f in (contact or {}).get("custom_fields_values") or []:
        if f.get("field_code") == "PHONE":
            out += [str(v.get("value")) for v in f.get("values") or []]
    return out


def last9(p):
    d = re.sub(r"\D", "", p or "")
    return d[-9:] if len(d) >= 9 else ""


def all_leads():
    leads, page = [], 1
    while True:
        j = amo("/api/v4/leads", {"limit": 250, "page": page, "with": "contacts", "order[id]": "asc"})
        batch = (j or {}).get("_embedded", {}).get("leads", [])
        leads += batch
        if len(batch) < 250:
            return leads
        page += 1
        if page % 50 == 0:
            print(f"  {len(leads)} ta lid o'qildi...", flush=True)


def by_ids(path, key, ids, size=200, extra=None):
    out = []
    ids = list(ids)
    for i in range(0, len(ids), size):
        params = [("limit", 250)] + [("filter[id][]", x) for x in ids[i:i + size]] + list((extra or {}).items())
        j = amo(path, params)
        out += (j or {}).get("_embedded", {}).get(key, [])
    return out


def notes_for(lead_ids):
    notes = {}
    lead_ids = list(lead_ids)
    for i in range(0, len(lead_ids), 50):
        page = 1
        while True:
            params = [("limit", 250), ("page", page)] + [("filter[entity_id][]", x) for x in lead_ids[i:i + 50]]
            j = amo("/api/v4/leads/notes", params)
            batch = (j or {}).get("_embedded", {}).get("notes", [])
            for n in batch:
                t = (n.get("params") or {}).get("text") or ""
                if t:
                    notes.setdefault(n["entity_id"], []).append((n.get("created_at") or 0, t))
            if len(batch) < 250:
                break
            page += 1
    return {k: [t for _, t in sorted(v, reverse=True)] for k, v in notes.items()}


def pick_hudud(vals):
    """vals: [(updated_at, hudud)] → eng yangi aniq hudud ("Boshqa hudud"dan aniqroq bo'lsa o'shani)."""
    if not vals:
        return ""
    vals = sorted(vals, reverse=True)
    exact = [v for _, v in vals if v and v != "Boshqa hudud"]
    return exact[0] if exact else vals[0][1]


LVL = re.compile(r"\b(A1|A2|B1|B2|C1|C2)\b", re.I)
EXAM = re.compile(r"goethe|gote|gyote|telc|ösd|\bosd\b|testdaf|test daf", re.I)


def exam_name(s):
    s = s.lower()
    if "telc" in s: return "TELC"
    if "ösd" in s or "osd" in s: return "ÖSD"
    if "testdaf" in s or "test daf" in s: return "TestDaF"
    return "Goethe"


def build_rows():
    print("amoCRM: barcha lidlar o'qilmoqda...", flush=True)
    leads = all_leads()
    print(f"  jami {len(leads)} ta lid", flush=True)

    pj = amo("/api/v4/leads/pipelines")
    pn, sn = {}, {}
    for p in pj["_embedded"]["pipelines"]:
        pn[p["id"]] = p["name"]
        for s in p["_embedded"]["statuses"]:
            sn[(p["id"], s["id"])] = s["name"]

    lead_hudud, contact_hudud = {}, {}
    for l in leads:
        h = fv(l, HUDUD_FIELD)
        if h:
            lead_hudud[l["id"]] = (l.get("updated_at") or 0, h)
            for c in (l.get("_embedded") or {}).get("contacts") or []:
                contact_hudud.setdefault(c["id"], []).append((l.get("updated_at") or 0, h))

    def is_natija(l):
        if l.get("pipeline_id") == AUDIT_PIPELINE and l.get("status_id") == NATIJA_STATUS:
            return True
        return any(NATIJA_TAGS.match(t.get("name", "")) for t in (l.get("_embedded") or {}).get("tags") or [])

    sel = [l for l in leads if is_natija(l)]
    print(f"  natija qilgan lidlar: {len(sel)}", flush=True)
    del leads

    cids = {c["id"] for l in sel for c in (l.get("_embedded") or {}).get("contacts") or []}
    contacts = {c["id"]: c for c in by_ids("/api/v4/contacts", "contacts", cids)}
    notes = notes_for([l["id"] for l in sel])

    rows, seen = [], set()
    for l in sel:
        tags = [t["name"] for t in (l.get("_embedded") or {}).get("tags") or []]
        ns = notes.get(l["id"], [])
        alltxt = "\n".join(ns)
        cl = (l.get("_embedded") or {}).get("contacts") or []
        c = contacts.get(cl[0]["id"]) if cl else None
        name = (c or {}).get("name") or l.get("name") or ""
        m = re.search(r"Ism:\s*([^\n]+?)\s*(?:Telefon:|\n|$)", alltxt)
        if m and (not c or name == l.get("name")):
            name = m.group(1).strip()
        tel = ", ".join(phones(c))
        if not tel:
            m = re.search(r"Telefon:\s*(\+?\d[\d\s\-]{8,})", alltxt)
            tel = re.sub(r"\s", "", m.group(1)) if m else ""
        filial = fv(l, FILIAL_FIELD)
        if not filial:
            m = re.search(r"Filial:\s*([^\n]+?)\s*(?:Arxivlangan|\n|$)", alltxt)
            filial = m.group(1).strip() if m else ""
        txt = " ".join(tags + ns)
        lv = list(dict.fromkeys(x.upper() for x in LVL.findall(txt)))
        ex = list(dict.fromkeys(exam_name(x) for x in EXAM.findall(txt)))
        sert = " ".join(x for x in ["/".join(ex), "/".join(lv)] if x)
        izoh = next((t for t in ns if re.search(r"sertif|visa|viza|imtihon|natija|goethe|telc|b1|b2|a2|c1", t, re.I)),
                    ns[0] if ns else "")
        vals = [v for x in cl for v in contact_hudud.get(x["id"], [])]
        if l["id"] in lead_hudud:
            vals.append(lead_hudud[l["id"]])
        key = last9(tel.split(",")[0]) or f"id{l['id']}"
        if key in seen:
            continue
        seen.add(key)
        rows.append({
            "name": name, "tel": tel, "hudud": pick_hudud(vals), "filial": filial, "sert": sert or "—",
            "stage": f"{pn.get(l['pipeline_id'], '')} / {sn.get((l['pipeline_id'], l['status_id']), '')}",
            "tags": ", ".join(t for t in tags if not t.isdigit()),
            "izoh": re.sub(r"\s+", " ", izoh)[:250],
            "created": dt.datetime.fromtimestamp(l.get("created_at") or 0, TZ).strftime("%Y-%m-%d"),
            "url": f"https://{DOMAIN}/leads/detail/{l['id']}",
        })

    # Hududi topilmaganlar: telefon bo'yicha boshqa kontaktlardagi lidlardan qidirish
    missing = [r for r in rows if not r["hudud"] and last9(r["tel"].split(",")[0])]
    print(f"  hududi yo'q: {len(missing)} ta, telefon bo'yicha qidirilmoqda...", flush=True)
    for r in missing:
        j = amo("/api/v4/contacts", {"limit": 50, "with": "leads", "query": last9(r["tel"].split(",")[0])})
        vals = []
        for c in (j or {}).get("_embedded", {}).get("contacts", []):
            vals += [v for x in (c.get("_embedded") or {}).get("leads") or [] for v in contact_hudud.get(c["id"], [])]
            vals += [lead_hudud[x["id"]] for x in (c.get("_embedded") or {}).get("leads") or [] if x["id"] in lead_hudud]
        r["hudud"] = pick_hudud(vals)

    for r in rows:
        r["hudud"] = r["hudud"] or "Aniqlanmagan"
    rows.sort(key=lambda r: ((r["filial"] or "zz").lower(), r["name"].lower()))
    return rows


# ---------------- Google Sheets ----------------

def sheets_token():
    sa = os.environ.get("GOOGLE_SA_JSON", "").strip()
    if not sa:
        raise SystemExit("GOOGLE_SA_JSON secret o'rnatilmagan: jadvalga yozish uchun service account kerak.")
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request
    cred = service_account.Credentials.from_service_account_info(
        json.loads(sa), scopes=["https://www.googleapis.com/auth/spreadsheets"])
    cred.refresh(Request())
    return cred.token


def gs(method, sid, path, token, **kw):
    url = f"https://sheets.googleapis.com/v4/spreadsheets/{sid}{path}"
    r = requests.request(method, url, headers={"Authorization": f"Bearer {token}"}, timeout=120, **kw)
    if r.status_code != 200:
        raise SystemExit(f"Google Sheets xatosi {r.status_code}: {r.text[:400]}\n"
                         "Jadval service account email'iga Muharrir (Editor) sifatida ulashilganmi?")
    return r.json()


def write_sheet(rows):
    sid = os.environ.get("NATIJA_SHEET_ID", "").strip()
    if not sid:
        raise SystemExit("NATIJA_SHEET_ID secret o'rnatilmagan.")
    tok = sheets_token()
    clean = lambda s: re.sub(r"[\t\r\n]+", " ", str(s or "")).strip()
    values = [HEADER] + [[i + 1] + [clean(r[k]) for k in
                                    ("name", "tel", "hudud", "filial", "sert", "stage", "tags", "izoh", "created", "url")]
                         for i, r in enumerate(rows)]
    gs("POST", sid, "/values/Barchasi!A2:K:clear", tok, json={})
    gs("PUT", sid, f"/values/Barchasi!A1:K{len(values)}", tok,
       params={"valueInputOption": "RAW"}, json={"values": values})

    # «Hududlar»: A4:A12 dagi har bir hudud uchun son
    names = gs("GET", sid, "/values/Hududlar!A4:A12", tok).get("values", [])
    cnt = {}
    for r in rows:
        cnt[r["hudud"]] = cnt.get(r["hudud"], 0) + 1
    listed = [n[0] if n else "" for n in names]
    gs("PUT", sid, f"/values/Hududlar!B4:B{3 + len(listed)}", tok,
       params={"valueInputOption": "RAW"}, json={"values": [[cnt.get(n, 0)] for n in listed]})
    now = dt.datetime.now(TZ).strftime("%d.%m.%Y %H:%M")
    gs("PUT", sid, "/values/Hududlar!A1", tok, params={"valueInputOption": "RAW"},
       json={"values": [[f"Natija qilgan talabalar — yashash hududi bo'yicha (amoCRM, yangilandi: {now})"]]})
    extra = {k: v for k, v in cnt.items() if k not in listed}
    print(f"Yozildi: {len(rows)} ta talaba. Hududlar: {cnt}")
    if extra:
        print(f"DIQQAT: «Hududlar» ro'yxatida yo'q hududlar bor (o'z varag'i yo'q): {extra}")


if __name__ == "__main__":
    tok = os.environ.get("AMO_TOKEN", "").strip()
    if not tok:
        raise SystemExit("AMO_TOKEN secret o'rnatilmagan (amoCRM uzoq muddatli token).")
    S.headers["Authorization"] = f"Bearer {tok}"
    rows = build_rows()
    if not rows:
        raise SystemExit("Natija qilgan lid topilmadi — jadval o'zgartirilmadi.")
    if "--dry" in sys.argv:
        print(json.dumps(rows[:3], ensure_ascii=False, indent=1)); print(len(rows), "ta qator")
    else:
        write_sheet(rows)
