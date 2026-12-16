# Blitz Telegram avtomatlashtirish

Claude obunasiga bog'liq emas. Ikki qismdan iborat:

| Vazifa | Qayerda | Vaqt (Toshkent) |
|---|---|---|
| Blitz Audit kanaliga 3 ta post (motivatsiya, dumaloq video dars + izoh, skript) | GitHub Actions → `blitz-post.yml` | har kuni ~08:47 (GitHub bir necha daqiqa kechiktirishi mumkin) |
| Sotuv1 hisoboti (rasm + PDF) | GitHub Actions → `sotuv.yml` | har kuni 12:00 |
| Guruhsiz holati (rasm + PDF) | GitHub Actions → `guruhsiz.yml` | 2 kunda bir, 12:00 |
| «Blitz-Yanvarga» guruhiga post (yanvar chegirmalari: 2+6, qaytganlarga 10%, bo'lib to'lash) | GitHub Actions → `yanvar.yml` (`scripts/yanvar_post.py`, `bank/yanvar.json`) | 2 kunda bir, ~09:47 |
| «Natija qilganlar» jadvali (amoCRM → Google Sheets) | GitHub Actions → `natija.yml` | har 6 soatda (05:17, 11:17, 17:17, 23:17) |

## Natija qilganlar jadvali (`scripts/natija_sync.py`)
amoCRM'dan «Visa / sertifikat olgan» bosqichidagi va «Natija» / «Arxiv: Sertifikat/Visa» tegli lidlarni olib,
jadvalning «Barchasi» varag'ini qayta yozadi va «Hududlar»dagi sonlarni yangilaydi. Hudud varaqlari
«Barchasi»dan formula bilan olinadi. Talabalar ma'lumoti repoga yozilmaydi (repo ochiq).
Kerakli secrets: `AMO_TOKEN`, `NATIJA_SHEET_ID`, `GOOGLE_SA_JSON` (jadvalni service account email'iga **Muharrir** qilib ulashing).

## Kontent banki (`bank/`)
- `motivation.json` — 45 oddiy + 10 dushanba (haftalik maqsad) + 10 juma (hafta yakuni)
- `videos.json` + `videos/vNN.mp4` — 30 ta arxiv darsi (35–45 soniya)
- `scripts.json` — 44 ta skript (11 mavzu × 4 variant)

Postlar sanaga qarab tanlanadi (2026-12-10 dan boshlab), bank tugasa boshidan aylanadi.
Yangi video qo'shish: `videos.json` ga qo'shib, `TTS_CA=... python tools/build_videos.py <raqam>`.

## Sozlamalar (secrets)
Vercel ixtiyoriy (`api/blitz-post.py` u yerda ham ishlaydi): unda `BLITZ_BOT_TOKEN`, `BLITZ_CHAT_ID`, `CRON_SECRET` kerak. Ikkalasini birga yoqmang, aks holda post ikki marta chiqadi.

**GitHub → repo → Settings → Secrets → Actions:** `REPORT_BOT_TOKEN`, `REPORT_CHAT_ID`, `SOTUV_SHEET_ID`, `GURUHSIZ_SHEET_ID` (jadval havolasidagi `/d/` dan keyingi qism), `BLITZ_BOT_TOKEN`, `BLITZ_CHAT_ID`, ixtiyoriy `GOOGLE_SA_JSON`.

## Google Sheets ruxsati
- `GOOGLE_SA_JSON` bo'lsa — service account orqali (jadvallarni service account email'iga Viewer qilib ulashing).
- Bo'lmasa — jadvallar "havolasi bor har kim ko'ra oladi" bo'lishi kerak.

## Qo'lda sinash
- Vercel: `curl -H "Authorization: Bearer $CRON_SECRET" "https://<domen>/api/blitz-post?dry=1"` (dry = yubormasdan nima tanlanishini ko'rsatadi)
- GitHub: Actions → workflow → Run workflow.

## Blitz-Yanvarga guruhi
`BLITZ_BOT_TOKEN` dagi botni guruhga qo'shing (admin qilish tavsiya etiladi). Birinchi ishga tushishda guruh ID'si avtomatik topilib `bank/yanvar_chat_id.txt` ga yoziladi (bot qo'shilgandan keyin 24 soat ichida ishga tushiring: Actions → yanvar → Run workflow). Xohlasangiz `YANVAR_CHAT_ID` secret bilan ham berish mumkin.
