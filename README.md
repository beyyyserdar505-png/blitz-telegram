# Blitz Telegram avtomatlashtirish

Claude obunasiga bog'liq emas. Ikki qismdan iborat:

| Vazifa | Vaqt (Toshkent) |
|---|---|
| Blitz Audit kanali: qisqa motivatsiya, vertikal 4K video dars, qisqa skript | har kuni 08:47 |
| «Blitz-Yanvarga» guruhiga post | 2 kunda bir, 09:47 |
| Arxiv sotuv xulosasi + PDF | har kuni 12:00 |
| Guruhsiz xulosasi + PDF | 2 kunda bir, 12:00 |
| «Natija qilganlar» jadvali (amoCRM → Google Sheets) | har 6 soatda (`natija.yml`) |

Birinchi to'rttasini bitta navbatchi yuboradi: `navbat.yml` → `scripts/navbat.py`. GitHub jadvali 5–17 soat
kechikishi mumkin, shuning uchun navbatchi oldinroq uyg'onib, aniq daqiqagacha kutib turadi. Yuborilgan sana
`state/sent.json` da turadi (bir kunda ikki marta ketmaydi; qayta yuborish kerak bo'lsa o'sha qatorni o'chiring).
Vaqtni o'zgartirish: `navbat.py` dagi `JOBS`. Alohida workflow'lar (`sotuv.yml`, …) faqat qo'lda ishga tushirish uchun.

## Natija qilganlar jadvali (`scripts/natija_sync.py`)
amoCRM'dan «Visa / sertifikat olgan» bosqichidagi va «Natija» / «Arxiv: Sertifikat/Visa» tegli lidlarni olib,
jadvalning «Barchasi» varag'ini qayta yozadi va «Hududlar»dagi sonlarni yangilaydi. Hudud varaqlari
«Barchasi»dan formula bilan olinadi. Talabalar ma'lumoti repoga yozilmaydi (repo ochiq).
Kerakli secrets: `AMO_TOKEN`, `NATIJA_SHEET_ID`, `GOOGLE_SA_JSON` (jadvalni service account email'iga **Muharrir** qilib ulashing).

## Kontent banki (`bank/`)
- `motivation.json` — 45 oddiy + 10 dushanba (haftalik maqsad) + 10 juma (hafta yakuni)
- `videos.json` — 30 ta arxiv darsi. `caption` — video tagidagi bitta qator, `matn` — video hali yo'q kunlar uchun qisqa dars, `video4k: true` — 4K videosi tayyor
- Videolar (2160×3840, «Koda» ovozi) `videolar` tarmog'ida: `vNN.mp4` + `vNN.jpg` (muqova). Asosiy tarmoq yengil qolishi uchun alohida. `bank/videos/` — eski dumaloq videolar, ishlatilmaydi
- `scripts.json` — 44 ta qisqa skript (11 mavzu × 4 variant, 165–280 belgi)

Postlar sanaga qarab tanlanadi (2026-12-10 dan boshlab), bank tugasa boshidan aylanadi.
Yangi video qo'shish: Drive'dan `koda_NN.wav` ni oling → `python tools/video4k.py <ovoz papkasi> <chiqish papkasi> <raqam>` → `vNN.mp4` va `vNN.jpg` ni `videolar` tarmog'iga qo'ying → `videos.json` da `video4k: true` va `duration` yozing.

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
