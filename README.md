# UniBase — Universitet talabalar kontingenti boshqaruv tizimi

Diplom ishi: **"Universitet talabalar kontingenti uchun normallashtirilgan relyatsion
ma'lumotlar bazasini loyihalash va joriy etish"**.

Texnologiyalar: Python 3.11+, Django 5.1, PostgreSQL 14+ (sinov uchun SQLite ham bo'ladi), Chart.js.

## 1. O'rnatish (Windows)

```bat
cd unibase
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

(Linux/macOS: `python3 -m venv venv && source venv/bin/activate`)

## 2. Ma'lumotlar bazasi

### A) PostgreSQL (asosiy variant)
1. PostgreSQL'ni o'rnating (https://www.postgresql.org/download/), `postgres` foydalanuvchi paroli: `postgres`.
2. pgAdmin yoki `psql` orqali baza yarating:
   ```sql
   CREATE DATABASE unibase;
   ```
3. Boshqa login/parol bo'lsa, muhit o'zgaruvchilarini bering:
   `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`.

### B) SQLite (tezkor sinov, PostgreSQL'siz)
```bat
set DB_ENGINE=sqlite
```
(Linux/macOS: `export DB_ENGINE=sqlite`)

## 3. Jadvallarni yaratish va test ma'lumotlar bilan to'ldirish

```bat
python manage.py migrate
python manage.py seed
```

`seed` buyrug'i 6 fakultet, 28 kafedra, 126 yo'nalish, 324 guruh, 286 o'qituvchi,
12 846 ta kontingentdagi talaba va ularning harakat tarixini yaratadi.
Qayta to'ldirish: `python manage.py seed --reset`.

## 4. Ishga tushirish

```bat
python manage.py runserver
```

Brauzerda: http://127.0.0.1:8000 — login: **admin**, parol: **admin123**

Rollarni sinash uchun test foydalanuvchilar (parol hammasida `Unibase2026`):

| Login | Rol |
|---|---|
| `asadbek` | Administrator |
| `dilnoza`, `davron` | Dekan |
| `temur`, `zarina`, `akmal` | Registrator |
| `mohinur`, `nodira` | Operator (`javohir` — nofaol) |

## 5. Testlar

```bat
python manage.py test core
```

## Modullar

- **Boshqaruv paneli, Talabalar, Fakultetlar, Kafedralar, Yo'nalishlar** — CRUD, filtrlar, Excel eksport.
- **Guruhlar** — guruhlar ro'yxati, haftalik dars jadvali, davomat statistikasi.
- **Kontingent** — 6 ta asosiy ko'rsatkich, oylik/yillik dinamika, fakultet → yo'nalish kesimidagi jadval,
  jins / ta'lim shakli / status bo'yicha taqsimot; **Harakatlar jurnali** va buyruqlar.
- **Hisobotlar** — hisobot konstruktori (8 ta tur), PDF va Excel eksport, oldindan ko'rish, hisobotlar arxivi.
- **UniBase AI** — o'zbek tilidagi savolni tahlil qilib, ma'lumotlar bazasidan javob beradi (matn, diagramma,
  bajarilgan SQL so'rov). Internetsiz ishlaydi: savoldan fakultet, kurs, to'lov turi, jins, viloyat va hokazo
  ajratiladi va Django ORM so'roviga aylantiriladi (`core/ai.py`).
- **Admin va sozlamalar** — foydalanuvchilar va rollar (Administrator, Dekan, Registrator, Operator),
  kuchli parol siyosati, sessiya muddati, IP cheklovi, zaxira nusxa (backup), tizim holati, qorong'i rejim.

### UniBase 2.0 modullari

- **Smart Data Control** (`core/sifat.py`) — ma'lumotlar sifatini avtomatik tekshirish: dublikatlar, to'ldirilmagan
  maydonlar, mantiqiy FK xatolari (grant o'rni yo'q yo'nalishda grant talaba va h.k.), formatlar (telefon,
  JShShIR ↔ tug'ilgan sana/jins). Sifat darajasi, 7 kunlik dinamika, muammolarni tasdiqlash va avtomatik tuzatish.
- **UniBase AI** — so'rovlar tarixi bazada (`ai_sorov`), javobni baholash (👍/👎), saqlash, ulashish, PDF/Excel.
- **Database Visualizer** — modellardan avtomatik ER-diagramma (sudrab joylashtirish, PNG eksport), jadvallar
  ro'yxati va xavfsiz SQL konsol (faqat SELECT, READ ONLY tranzaksiya, 5 s limit).
- **Xavfsizlik markazi / O'zgarishlar tarixi** (`core/audit.py`) — har bir yaratish/o'zgartirish/o'chirish,
  kirish va xato kirish audit jurnaliga yoziladi (eski → yangi qiymatlar). 15 daqiqada 5 ta xato urinishdan so'ng
  hisob bloklanadi. Faol sessiyalarni tugatish, zaxira nusxalar.
- **Smart Import** — Excel'dan talabalarni yuklash: tekshirish → tasdiqlash → yakun (namuna fayl bilan).
- **Talabaning raqamli profili** — Umumiy / Davomat (fanlar bo'yicha) / Tarix / Hujjatlar (PDF ma'lumotnoma).
- **Mobile First** — telefon va planshet uchun moslashuvchan interfeys, PWA (o'rnatiladigan ilova).

### UniBase 2.0 — qo'shimcha imkoniyatlar

- **Talabaning raqamli profili** — rasm, QR kodli raqamli talaba ID (imzolangan havola orqali ochiq tekshirish
  sahifasi), ta'lim yo'li (qabuldan bitirishgacha), baholar va semestrlar bo'yicha GPA (kredit bilan o'lchangan),
  davomat, hujjatlar yuklash, qarindoshlar, izohlar, o'zgarishlar lentasi, chop etish.
- **Smart Reports** — fakultet / kurs / yo'nalish / ta'lim shakli / davr bo'yicha hisobot, Excel/PDF/chop etish,
  saqlangan hisobotlar, **avtomatik hisobotlar** (`python manage.py hisobot_rejasi` — cron orqali har soatda),
  8 ta shablon.
- **Xavfsizlik markazi** — kirishlar statistikasi va manbai (qurilma turi), avtomatik ogohlantirishlar,
  tizim sog'lig'i, zaxira nusxadan **tiklash** (bitta tranzaksiyada — xato bo'lsa ma'lumotlar o'zgarmaydi).
- **Smart Data Control** — AI tahlil: har bir muammo turi uchun ehtimoliy sabab, ustuvorlik va qaysi fakultetda
  ko'p uchrashi; Excel eksport.
- **Database Visualizer** — masshtab, siljitish, mini-xarita, PK/FK va maydon turlarini yoqish/o'chirish,
  jadval tafsilotlari paneli, jadvallar hajmi statistikasi.

Avtomatik hisobotlar uchun cron namunasi (Linux):
```
0 * * * *  cd /srv/unibase && python manage.py hisobot_rejasi
```

Zaxira nusxadan tiklash:
```bat
python manage.py loaddata media\zaxira\unibase_YYYYMMDD_HHMMSS.json.gz
```

## Loyiha tuzilmasi

| Fayl | Vazifasi |
|---|---|
| `core/models.py` | Ma'lumotlar bazasi sxemasi (3NF): 12 ta jadval, kalitlar, CHECK/UNIQUE cheklovlar, indekslar |
| `core/ai.py` | UniBase AI: tabiiy tildagi savolni SQL so'rovga aylantirish |
| `core/reports.py` | Hisobot konstruktori, PDF (reportlab) va Excel (openpyxl) |
| `core/roles.py`, `core/middleware.py` | Rollar, ruxsatlar va tizim sozlamalarini qo'llash |
| `core/services.py` | Biznes-mantiq: kontingent hisoblash, buyruqlarni tranzaksiyada bajarish |
| `core/views.py` | Sahifalar (boshqaruv paneli, talabalar, fakultetlar, kafedralar, yo'nalishlar, guruhlar, kontingent, hisobotlar) |
| `core/templates/core/` | HTML shablonlar (dizayn) |
| `core/static/` | CSS, JS, shriftlar, Chart.js (internetsiz ishlaydi) |
| `core/management/commands/seed.py` | Test ma'lumotlar generatori |
| `core/tests.py` | Avtomatik testlar |

## Ma'lumotlar bazasi jadvallari

`oquv_yili`, `viloyat`, `tuman`, `xodim`, `fakultet`, `kafedra`, `yonalish`, `guruh`, `talaba`,
`buyruq`, `talaba_harakati`, `kontingent_arxivi`, `fan`, `dars_jadvali`, `davomat`, `hisobot`,
`tizim_sozlamalari` (+ Django `auth_user`, `auth_group`).

Davomat jadvalida faqat **qoldirilgan** darslar saqlanadi; qatnashilgan darslar soni dars jadvali va
semestr sanalari asosida hisoblanadi (ortiqcha ma'lumot saqlanmaydi).

Normallashtirish: talabaning fakulteti alohida saqlanmaydi — u
`talaba → guruh → yo'nalish → kafedra → fakultet` bog'lanishi orqali aniqlanadi (tranzitiv
bog'liqlik yo'q, 3NF). Manzil `viloyat`/`tuman` ma'lumotnomalariga ajratilgan. Talaba holatidagi har
bir o'zgarish `buyruq` asosida `talaba_harakati` jadvalida tarix sifatida saqlanadi.

PostgreSQL uchun SQL DDL skriptini olish:
```bat
python manage.py sqlmigrate core 0001
```

## Dizayn sifatini avtomatik tekshirish

`tools/dizayn_audit.js` barcha 31 sahifani 3 xil ekranda (kompyuter 1672px, planshet 1024px, telefon 390px) va
2 ta mavzuda (yorug' / qorong'i) ochib tekshiradi: gorizontal toshish, kartadan chiqib ketgan (kesilgan) matn,
qorong'i rejimda oq qolib ketgan elementlar va JavaScript xatolari. Server ishlab turganda:

```bash
npm install playwright && npx playwright install chromium
TALABA_ID=1 node tools/dizayn_audit.js
```
Natija `tayyor` bo'lsa va boshqa qator chiqmasa — 186 ta holatning barchasi muammosiz.

### Faqat ko‘rish rollari

`python manage.py migrate` ishga tushirilganda ikki rol avtomatik ro‘yxatga qo‘shiladi.
Administrator ularni **Admin va sozlamalar → Yangi foydalanuvchi** yoki mavjud
foydalanuvchini tahrirlash oynasidagi **Rol** maydonidan tayinlaydi.

- **Hisobot kuzatuvchisi** fakultetlar bo‘yicha jami, grant va kontrakt sonlarini ko‘radi.
- **Akademik kuzatuvchi** fakultetlar, kafedralar va ta’lim yo‘nalishlari ro‘yxatini ko‘radi.

Bu rollar kirganda o‘zining **Ish maydonim** sahifasiga o‘tadi. Talaba profillari,
sozlamalar, tahrirlash va eksport bu rollarga ochilmaydi. Yangilanish demo yoki
haqiqiy akkauntlarni avtomatik yaratmaydi.

### Talaba kabineti

**Admin va sozlamalar → Yangi foydalanuvchi → Rol: Talaba**. Talabalar ro‘yxatidagi
aniq **Talaba ID** ni kiriting va yangi akkaunt uchun boshlang‘ich parol belgilang.
Har bir talaba yozuvi bitta akkauntga bog‘lanadi, mavjud xodim akkauntlari talaba
akkauntiga aylantirilmaydi. Talaba odatiy kirish sahifasidan o‘z kabinetiga o‘tadi:
profil, bugungi va haftalik darslar, baholar hamda davomat. O‘z parolini kabinetdan
yangilashi mumkin. Jadval, baholar va davomat mavjud akademik jadvallardan olinadi.
