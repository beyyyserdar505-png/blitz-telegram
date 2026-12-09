# Blitz Telegram avtomatlashtirish

Claude obunasiga bog'liq emas. Ikki qismdan iborat:

| Vazifa | Qayerda | Vaqt (Toshkent) |
|---|---|---|
| Blitz Audit kanaliga 3 ta post (motivatsiya, dumaloq video dars + izoh, skript) | Vercel Cron → `api/blitz-post.py` | har kuni ~08:47 (Hobby tarifda ±1 soat ichida) |
| Sotuv1 hisoboti (rasm + PDF) | GitHub Actions → `sotuv.yml` | har kuni 12:00 |
| Guruhsiz holati (rasm + PDF) | GitHub Actions → `guruhsiz.yml` | 2 kunda bir, 12:00 |
| Blitz posti — qo'lda zaxira | GitHub Actions → `blitz-post.yml` | faqat qo'lda |

## Kontent banki (`bank/`)
- `motivation.json` — 45 oddiy + 10 dushanba (haftalik maqsad) + 10 juma (hafta yakuni)
- `videos.json` + `videos/vNN.mp4` — 30 ta arxiv darsi (35–45 soniya)
- `scripts.json` — 44 ta skript (11 mavzu × 4 variant)

Postlar sanaga qarab tanlanadi (2026-12-10 dan boshlab), bank tugasa boshidan aylanadi.
Yangi video qo'shish: `videos.json` ga qo'shib, `TTS_CA=... python tools/build_videos.py <raqam>`.

## Sozlamalar (secrets)
**Vercel → Project → Settings → Environment Variables:** `BLITZ_BOT_TOKEN`, `BLITZ_CHAT_ID`, `CRON_SECRET` (istalgan uzun tasodifiy matn).

**GitHub → repo → Settings → Secrets → Actions:** `REPORT_BOT_TOKEN`, `REPORT_CHAT_ID`, `SOTUV_SHEET_ID`, `GURUHSIZ_SHEET_ID` (jadval havolasidagi `/d/` dan keyingi qism), `BLITZ_BOT_TOKEN`, `BLITZ_CHAT_ID`, ixtiyoriy `GOOGLE_SA_JSON`.

## Google Sheets ruxsati
- `GOOGLE_SA_JSON` bo'lsa — service account orqali (jadvallarni service account email'iga Viewer qilib ulashing).
- Bo'lmasa — jadvallar "havolasi bor har kim ko'ra oladi" bo'lishi kerak.

## Qo'lda sinash
- Vercel: `curl -H "Authorization: Bearer $CRON_SECRET" "https://<domen>/api/blitz-post?dry=1"` (dry = yubormasdan nima tanlanishini ko'rsatadi)
- GitHub: Actions → workflow → Run workflow.
