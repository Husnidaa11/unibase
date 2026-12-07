"""Bazani namunaviy (test) ma'lumotlar bilan to'ldirish.

    python manage.py seed            # bo'sh bazaga yozadi
    python manage.py seed --reset    # avval barcha ma'lumotlarni o'chiradi
"""
import random
import re
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.models import (Buyruq, DarsJadvali, Davomat, Fan, Fakultet, Guruh, Hisobot, Kafedra, KontingentArxivi,
                         OquvYili, Talaba, TalabaHarakati, TizimSozlamalari,
                         Tuman, Viloyat, Xodim, Yonalish)

R = random.Random(2026)
JORIY = 2026  # joriy o'quv yili: 2026/2027

ERKAK = ["Asadbek", "Temur", "Javohir", "Azizbek", "Oybek", "Jasur", "Sardor", "Bekzod", "Sherzod", "Doniyor",
         "Akmal", "Otabek", "Jahongir", "Shahzod", "Farrux", "Diyorbek", "Islom", "Abdulloh", "Ulug'bek", "Mirjalol",
         "Behruz", "Sanjar", "Nodir", "Rustam", "Alisher", "Bobur", "Shuhrat", "Ilhom", "Farhod", "Kamron",
         "Muhammadali", "Abror", "Dilshod", "Elyor", "Hasan", "Husan", "Mansur", "Nurbek", "Ravshan", "Zafar"]
AYOL = ["Dilnoza", "Mohinur", "Sevinch", "Madina", "Nilufar", "Gulnoza", "Shahnoza", "Malika", "Zarina", "Kamola",
        "Dildora", "Nigora", "Sabina", "Mohira", "Feruza", "Gulbahor", "Iroda", "Laylo", "Munisa", "Nozima",
        "Charos", "Diyora", "Ruxshona", "Shohista", "Zuhra", "Marjona", "Oydin", "Barno", "Hilola", "Yulduz"]
FAMILIYA = ["Karimov", "Raximov", "Abdullayev", "Sattorov", "Yo'ldoshev", "Ismoilov", "Nuriddinov", "Qodirov",
            "Toshpulatov", "Usmonov", "Aliyev", "Tursunov", "Rahmonov", "Xolmatov", "Ergashev", "Jo'rayev",
            "Mirzayev", "Hasanov", "Normatov", "Sobirov", "Ahmedov", "Yusupov", "Nazarov", "Saidov", "Rashidov",
            "Mahmudov", "Umarov", "Qosimov", "Boboyev", "Haydarov", "Islomov", "Mamatov", "Sultonov", "Azimov",
            "Komilov", "Fayzullayev", "Shukurov", "Valiyev", "Zokirov", "Ortiqov"]
OTA = ["Shuhrat", "Alisher", "Bekzod", "Ilhom", "Akmal", "Jahongir", "Otabek", "Baxtiyor", "Farhod", "Anvar",
       "Rustam", "Sobir", "Hamid", "Karim", "Botir", "Nodir", "Erkin", "Murod", "Zafar", "Abdurashid"]

HUDUDLAR = {
    "Toshkent shahri": ["Chilonzor", "Yunusobod", "Mirzo Ulug'bek", "Yakkasaroy", "Sergeli", "Olmazor", "Shayxontohur"],
    "Toshkent viloyati": ["Chirchiq", "Olmaliq", "Zangiota", "Qibray", "Bo'stonliq", "Yangiyo'l"],
    "Samarqand viloyati": ["Samarqand sh.", "Urgut", "Kattaqo'rg'on", "Pastdarg'om", "Jomboy"],
    "Farg'ona viloyati": ["Farg'ona sh.", "Qo'qon", "Marg'ilon", "Quva", "Rishton"],
    "Andijon viloyati": ["Andijon sh.", "Asaka", "Xonobod", "Shahrixon", "Marhamat"],
    "Namangan viloyati": ["Namangan sh.", "Chust", "Pop", "Uychi", "Kosonsoy"],
    "Buxoro viloyati": ["Buxoro sh.", "G'ijduvon", "Kogon", "Vobkent"],
    "Qashqadaryo viloyati": ["Qarshi", "Shahrisabz", "Kitob", "G'uzor"],
    "Surxondaryo viloyati": ["Termiz", "Denov", "Sherobod", "Sho'rchi"],
    "Xorazm viloyati": ["Urganch", "Xiva", "Xonqa", "Shovot"],
    "Navoiy viloyati": ["Navoiy sh.", "Zarafshon", "Karmana", "Nurota"],
    "Jizzax viloyati": ["Jizzax sh.", "Zomin", "G'allaorol"],
    "Sirdaryo viloyati": ["Guliston", "Yangiyer", "Sirdaryo"],
    "Qoraqalpog'iston Respublikasi": ["Nukus", "Xo'jayli", "Beruniy", "To'rtko'l"],
}
HUDUD_VAZN = [24, 14, 9, 8, 8, 7, 5, 6, 5, 4, 3, 3, 2, 2]

# (nomi, qisqa, kod, ikonka, dekan(fam, ism, ota, jins), talabalar, guruhlar, kafedralar, bakalavr yo'nalishlari)
FAKULTETLAR = [
    ("IT fakulteti", "IT", "IT", "laptop", ("Karimov", "Olimjon", "Akmalovich", "E"), 3063, 77,
     ["Dasturiy injiniring", "Ma'lumotlar bazalari", "Kompyuter tizimlari", "Axborot xavfsizligi",
      "Sun'iy intellekt", "Telekommunikatsiya texnologiyalari"],
     ["Dasturiy injiniring", "Kompyuter injiniringi", "Axborot xavfsizligi", "Sun'iy intellekt",
      "Axborot tizimlari va texnologiyalari", "Ma'lumotlar ilmi (Data Science)", "Kiberxavfsizlik injiniringi",
      "Multimedia texnologiyalari", "Telekommunikatsiya texnologiyalari", "Mobil ilovalar ishlab chiqish",
      "Veb texnologiyalar", "Kompyuter tarmoqlari", "Raqamli iqtisodiyot texnologiyalari", "Robototexnika",
      "Bulutli hisoblash texnologiyalari", "O'yin ishlab chiqish (GameDev)", "AKT sohasida kasb ta'limi",
      "Televizion texnologiyalar", "Elektron hukumat tizimlari", "Raqamli marketing texnologiyalari"]),
    ("Iqtisodiyot fakulteti", "Iqtisod", "IQ", "chart", ("Raximova", "Dilnoza", "Alisherovna", "A"), 2538, 64,
     ["Iqtisodiyot nazariyasi", "Moliya va kredit", "Buxgalteriya hisobi va audit", "Menejment", "Marketing"],
     ["Iqtisodiyot", "Moliya va moliyaviy texnologiyalar", "Buxgalteriya hisobi va audit", "Bank ishi",
      "Soliqlar va soliqqa tortish", "Menejment", "Marketing", "Ma'muriy boshqaruv", "Biznesni boshqarish",
      "Xalqaro iqtisodiy munosabatlar", "Turizm va mehmondo'stlik", "Logistika", "Sug'urta ishi", "Statistika",
      "Davlat moliyasi", "Inson resurslarini boshqarish", "Raqamli iqtisodiyot"]),
    ("Filologiya fakulteti", "Filologiya", "FL", "gear", ("Abdullayev", "Temur", "Baxtiyorovich", "E"), 2353, 59,
     ["Ingliz tili va adabiyoti", "O'zbek tili va adabiyoti", "Rus tili va adabiyoti", "Tarjimashunoslik", "Tarix"],
     ["Ingliz tili va adabiyoti", "O'zbek tili va adabiyoti", "Rus tili va adabiyoti", "Nemis tili va adabiyoti",
      "Tarix", "Tarjima nazariyasi va amaliyoti", "Lingvistika (ingliz tili)", "Jurnalistika",
      "Fransuz tili va adabiyoti", "Arxeologiya", "Xorijiy til va adabiyoti (koreys tili)",
      "Xorijiy til va adabiyoti (xitoy tili)", "Xorijiy til va adabiyoti (turk tili)",
      "Filologiya va tillarni o'qitish (ingliz tili)", "Filologiya va tillarni o'qitish (rus tili)",
      "Kutubxona-axborot faoliyati", "Muzeyshunoslik"]),
    ("Pedagogika fakulteti", "Pedagogika", "PD", "book", ("Sattorova", "Mohinur", "Ilhomovna", "A"), 2087, 53,
     ["Pedagogika va psixologiya", "Boshlang'ich ta'lim", "Maktabgacha ta'lim", "Jismoniy madaniyat",
      "Musiqa ta'limi"],
     ["Boshlang'ich ta'lim", "Pedagogika", "Psixologiya", "Maktabgacha ta'lim", "Defektologiya",
      "Jismoniy madaniyat", "Sport faoliyati", "Musiqa ta'limi", "Tasviriy san'at va muhandislik grafikasi",
      "Pedagogika va psixologiya", "Maxsus pedagogika (logopediya)", "Texnologik ta'lim",
      "Milliy g'oya, ma'naviyat asoslari va huquq ta'limi", "Chaqiriqqacha harbiy ta'lim", "Ijtimoiy ish",
      "Oilaviy psixologiya", "Boshlang'ich ta'lim va sport-tarbiyaviy ish"]),
    ("Tabiiy fanlar fakulteti", "Tabiiy fanlar", "TF", "flask", ("Yo'ldoshev", "Javohir", "Akmalovich", "E"), 1701, 43,
     ["Fizika", "Matematika", "Kimyo", "Biologiya"],
     ["Fizika", "Matematika", "Amaliy matematika", "Kimyo", "Biologiya", "Ekologiya va atrof-muhit muhofazasi",
      "Geografiya", "Biotexnologiya", "Astronomiya", "Mexanika va matematik modellashtirish",
      "Kimyoviy texnologiya", "Gidrometeorologiya", "Geologiya", "Fizika va astronomiya o'qitish metodikasi"]),
    ("Texnika fakulteti", "Texnika", "TX", "leaf", ("Ismoilov", "Rustam", "Sobirovich", "E"), 1104, 28,
     ["Mashinasozlik", "Qurilish muhandisligi", "Energetika"],
     ["Mashinasozlik", "Qurilish muhandisligi", "Energetika", "Elektr energetikasi", "Avtomobilsozlik",
      "Transport logistikasi", "Arxitektura", "Issiqlik energetikasi", "Metallurgiya",
      "Mexatronika va robototexnika", "Yer usti transport tizimlari", "Qishloq xo'jaligini mexanizatsiyalash",
      "Muqobil energiya manbalari"]),
]
MAGISTR = [6, 5, 5, 5, 4, 3]           # jami 28 ta magistratura yo'nalishi
TOXTATILGAN = {"Fizika kafedrasi", "Musiqa ta'limi kafedrasi", "Telekommunikatsiya texnologiyalari kafedrasi",
               "Rus tili va adabiyoti kafedrasi"}
MUDIRLAR = {"Dasturiy injiniring kafedrasi": ("Karimov", "Asadbek", "Shuhratovich", "E", "Prof."),
            "Ma'lumotlar bazalari kafedrasi": ("Raximova", "Dilnoza", "Anvarovna", "A", "Dots."),
            "Iqtisodiyot nazariyasi kafedrasi": ("Abdullayev", "Temur", "Rustamovich", "E", "Prof."),
            "Pedagogika va psixologiya kafedrasi": ("Sattorova", "Mohinur", "Karimovna", "A", "Dots."),
            "Fizika kafedrasi": ("Yo'ldoshev", "Javohir", "Erkinovich", "E", "Prof.")}
FANLAR = {
    "IT": ["Dasturlash asoslari", "Algoritmlar", "Ma'lumotlar bazasi", "Tarmoq texnologiyalari", "Operatsion tizimlar",
           "Veb dasturlash", "Sun'iy intellekt asoslari", "Axborot xavfsizligi"],
    "IQ": ["Mikroiqtisodiyot", "Makroiqtisodiyot", "Moliya", "Buxgalteriya hisobi", "Menejment", "Marketing",
           "Statistika", "Ekonometrika"],
    "FL": ["Amaliy grammatika", "Adabiyotshunoslik", "Tilshunoslik nazariyasi", "Tarjima amaliyoti", "Leksikologiya",
           "Fonetika", "Stilistika", "Jahon adabiyoti"],
    "PD": ["Umumiy pedagogika", "Psixologiya", "Didaktika", "Tarbiya nazariyasi", "Pedagogik texnologiyalar",
           "Yosh psixologiyasi", "Metodika", "Inklyuziv ta'lim"],
    "TF": ["Umumiy fizika", "Analitik kimyo", "Matematik analiz", "Botanika", "Ekologiya", "Chiziqli algebra",
           "Organik kimyo", "Differensial tenglamalar"],
    "TX": ["Chizma geometriya", "Materiallar qarshiligi", "Nazariy mexanika", "Elektrotexnika",
           "Texnik mexanika", "Qurilish materiallari", "Issiqlik texnikasi", "Muhandislik grafikasi"],
}
JAMI_XODIM = 286
GRANT_JAMI = 5698
TATILDA = 534
CHETLATILGAN = 214
OTGAN_YILLAR = {2021: (7210, 108), 2022: (7894, 111), 2023: (8642, 114), 2024: (9781, 116), 2025: (11297, 121)}


def ayol_fam(f):
    return f + "a" if f.endswith(("ov", "ev", "yev")) else f


def odam(jins):
    fam = R.choice(FAMILIYA)
    ota = R.choice(OTA)
    if jins == "E":
        return fam, R.choice(ERKAK), f"{ota} o'g'li"
    return ayol_fam(fam), R.choice(AYOL), f"{ota} qizi"


def telefon():
    return f"+998 {R.choice([90, 91, 93, 94, 95, 97, 98, 99, 33, 88])} {R.randint(100, 999)} {R.randint(10, 99)} {R.randint(10, 99)}"


class Command(BaseCommand):
    help = "Bazani namunaviy ma'lumotlar bilan to'ldiradi"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Avval mavjud ma'lumotlarni o'chirish")

    def handle(self, *args, **opts):
        from core import audit
        audit.ochir(True)
        try:
            self._handle(*args, **opts)
        finally:
            audit.ochir(False)

    @transaction.atomic
    def _handle(self, *args, **opts):
        if opts["reset"]:
            Hisobot.objects.all().delete()
            from core.models import AiSorov, AuditLog, MalumotMuammo, SifatTekshiruvi
            for m in (MalumotMuammo, SifatTekshiruvi, AiSorov, AuditLog):
                m.objects.all().delete()
            get_user_model().objects.filter(is_superuser=False).delete()
            from core.models import Baho, Izoh, Qarindosh, RejaHisobot, TalabaHujjat
            for m in (Baho, Izoh, Qarindosh, TalabaHujjat, RejaHisobot):
                m.objects.all().delete()
            for m in (Davomat, DarsJadvali, Fan, TalabaHarakati, Buyruq, KontingentArxivi, Talaba, Guruh, Yonalish):
                m.objects.all().delete()
            Fakultet.objects.update(dekan=None)
            Kafedra.objects.update(mudir=None)
            Xodim.objects.update(kafedra=None)
            for m in (Kafedra, Fakultet, Xodim, Tuman, Viloyat, OquvYili):
                m.objects.all().delete()
        if Talaba.objects.exists():
            self.stderr.write("Baza bo'sh emas. Qayta to'ldirish uchun: python manage.py seed --reset")
            return

        # O'quv yillari
        yillar = {}
        for y in range(2021, JORIY + 1):
            yillar[y] = OquvYili.objects.create(nomi=f"{y}/{y + 1}", boshlanish=date(y, 9, 1),
                                                tugash=date(y + 1, 8, 31), joriy=(y == JORIY))
        # Hududlar
        tumanlar = []
        for vil, tlar in HUDUDLAR.items():
            v = Viloyat.objects.create(nomi=vil)
            tumanlar.append([Tuman.objects.create(viloyat=v, nomi=t) for t in tlar])

        # Fakultetlar, kafedralar, xodimlar
        fak_objs, kaf_by_fak, xodimlar = [], {}, []
        for i, (nomi, qisqa, kod, ik, dk, *_rest) in enumerate(FAKULTETLAR, 1):
            dekan = Xodim.objects.create(familiya=dk[0], ism=dk[1], otasining_ismi=dk[2], jins=dk[3], unvon="Prof.",
                                         telefon=telefon())
            f = Fakultet.objects.create(nomi=nomi, qisqa_nomi=qisqa, kod=kod, ikonka=ik, dekan=dekan,
                                        telefon=f"+998 71 234 56 0{i}", email=f"{nomi.split()[0].lower().replace(chr(39), '')}@unibase.uz",
                                        tashkil_etilgan=date(1995 + i * 3, 9, 1))
            if kod == "IT":
                f.email = "it@unibase.uz"
                f.save()
            fak_objs.append(f)
            kaf_by_fak[f.id] = []
            for kn in _rest[2]:
                knomi = f"{kn} kafedrasi"
                m = MUDIRLAR.get(knomi)
                if m:
                    mudir = Xodim.objects.create(familiya=m[0], ism=m[1], otasining_ismi=m[2], jins=m[3], unvon=m[4],
                                                 telefon=telefon())
                else:
                    j = R.choice("EEA")
                    fa, is_, _o = odam(j)
                    mudir = Xodim.objects.create(familiya=fa, ism=is_, otasining_ismi=R.choice(OTA) + ("ovich" if j == "E" else "ovna"),
                                                 jins=j, unvon=R.choice(["Prof.", "Dots.", "Dots."]), telefon=telefon())
                k = Kafedra.objects.create(nomi=knomi, fakultet=f, mudir=mudir,
                                           holat="toxtatilgan" if knomi in TOXTATILGAN else "faol")
                mudir.kafedra = k
                mudir.save()
                dekan.kafedra = dekan.kafedra or k
                dekan.save()
                kaf_by_fak[f.id].append(k)
        barcha_kaf = [k for ks in kaf_by_fak.values() for k in ks]
        qolgan = JAMI_XODIM - Xodim.objects.count()
        yangi = []
        for n in range(qolgan):
            j = R.choice("EA")
            fa, is_, _o = odam(j)
            yangi.append(Xodim(familiya=fa, ism=is_, otasining_ismi=R.choice(OTA) + ("ovich" if j == "E" else "ovna"),
                               jins=j, unvon=R.choices(["Prof.", "Dots.", "K.o'q.", "Ass."], [1, 3, 4, 3])[0],
                               kafedra=barcha_kaf[n % len(barcha_kaf)], telefon=telefon()))
        Xodim.objects.bulk_create(yangi)
        xodimlar = list(Xodim.objects.select_related("kafedra"))

        # Yo'nalishlar
        yon_by_fak = {}
        for fi, (f, spec) in enumerate(zip(fak_objs, FAKULTETLAR)):
            bak_nomlar = spec[8]
            ks = kaf_by_fak[f.id]
            lst = []
            for j, yn in enumerate(bak_nomlar, 1):
                lst.append(Yonalish.objects.create(
                    kod=f"{f.kod}-{j:02d}-01", nomi=yn, kafedra=ks[(j - 1) % len(ks)], daraja="bakalavr",
                    oqish_muddati=5 if yn in ("Arxitektura", "Qurilish muhandisligi") else 4,
                    grant_mavjud=R.random() > .08, kontrakt_mavjud=True, qabul_ochiq=False))
            for j, yn in enumerate(bak_nomlar[:MAGISTR[fi]], 1):
                lst.append(Yonalish.objects.create(
                    kod=f"{f.kod}-{j:02d}-02", nomi=yn if yn != "Iqtisodiyot" else "Ma'muriy boshqaruv",
                    kafedra=ks[(j - 1) % len(ks)], daraja="magistratura", oqish_muddati=2,
                    grant_mavjud=R.random() > .45, kontrakt_mavjud=True, qabul_ochiq=False))
            yon_by_fak[f.id] = lst
        # Magistraturadagi takror nomni tuzatish (Ma'muriy boshqaruv bakalavrda ham bor — kod farqlaydi)
        ochiq = R.sample(list(Yonalish.objects.values_list("id", flat=True)), 34)
        Yonalish.objects.filter(id__in=ochiq).update(qabul_ochiq=True)

        # Guruhlar
        guruhlar_by_fak = {}
        for f, spec in zip(fak_objs, FAKULTETLAR):
            g_soni = spec[6]
            ylar = yon_by_fak[f.id]
            bak = [y for y in ylar if y.daraja == "bakalavr"]
            mag = [y for y in ylar if y.daraja == "magistratura"]
            n_mag = max(len(mag), round(g_soni * .1))
            reja = []
            for n in range(n_mag):
                reja.append((mag[n % len(mag)], 1 + n % 2))
            for n in range(g_soni - n_mag):
                y = bak[(n // 4) % len(bak)]
                reja.append((y, 1 + n % min(4, y.oqish_muddati)))
            seq = {}
            gl = []
            for y, kurs in reja:
                ent = JORIY - kurs + 1
                key = ent % 100
                seq[key] = seq.get(key, 0) + 1
                shakl = R.choices(["kunduzgi", "sirtqi", "kechki"], [85, 10, 5])[0]
                gl.append(Guruh(nomi=f"{f.kod}-{key:02d}-{seq[key]:02d}", yonalish=y, kurs=kurs, talim_shakli=shakl,
                                talim_tili=R.choices(["uz", "ru", "en"], [80, 15, 5])[0],
                                kurator=R.choice(xodimlar), qabul_yili=yillar[max(ent, 2021)]))
            Guruh.objects.bulk_create(gl)
            guruhlar_by_fak[f.id] = list(Guruh.objects.filter(yonalish__kafedra__fakultet=f).select_related("yonalish"))

        # Talabalar
        used_j, used_p, talabalar = set(), set(), []
        id_seq = {}
        fak_index = {f.id: i for i, f in enumerate(fak_objs, 1)}
        for f, spec in zip(fak_objs, FAKULTETLAR):
            n = spec[5]
            gl = guruhlar_by_fak[f.id]
            # guruh hajmlari: magistratura guruhlari kichikroq
            vazn = [(.45 if g.yonalish.daraja == "magistratura" else 1) * R.uniform(.85, 1.15) for g in gl]
            s = sum(vazn)
            hajm = [int(n * v / s) for v in vazn]
            for k in range(n - sum(hajm)):
                hajm[k % len(hajm)] += 1
            for g, h in zip(gl, hajm):
                for _ in range(h):
                    talabalar.append(self._talaba(g, fak_index[f.id], id_seq, used_j, used_p, tumanlar))
        # chetlatilganlar (kontingentdan tashqari)
        hamma_g = [g for gl in guruhlar_by_fak.values() for g in gl]
        for _ in range(CHETLATILGAN):
            g = R.choice(hamma_g)
            fi = next(i for fid, i in fak_index.items() if g in guruhlar_by_fak[fid])
            t = self._talaba(g, fi, id_seq, used_j, used_p, tumanlar)
            t.holati = "chetlatilgan"
            talabalar.append(t)
        kontingent = [t for t in talabalar if t.holati == "faol"]
        for t in R.sample(kontingent, TATILDA):
            t.holati = "tatilda"
        eligible = [t for t in kontingent if t.guruh.yonalish.grant_mavjud]
        for t in talabalar:
            t.tolov_turi = "kontrakt"
        for t in R.sample(eligible, GRANT_JAMI):
            t.tolov_turi = "grant"
        for t in talabalar:
            if t.holati == "chetlatilgan" and t.guruh.yonalish.grant_mavjud and R.random() < .3:
                t.tolov_turi = "grant"
        Talaba.objects.bulk_create(talabalar, batch_size=2000)
        talabalar = list(Talaba.objects.select_related("guruh__yonalish__kafedra__fakultet"))

        # Buyruqlar va harakatlar
        harakatlar = []
        qabul_b = {}
        for t in talabalar:
            ent = t.royxatga_olingan.year
            fk = t.guruh.yonalish.kafedra.fakultet
            key = (ent, fk.kod)
            if key not in qabul_b:
                qabul_b[key] = Buyruq.objects.create(raqam=f"Q-{ent}-{fk.kod}", sana=date(ent, 8, 25), turi="qabul",
                                                     oquv_yili=yillar[max(ent, 2021)],
                                                     izoh=f"{fk.nomi}ga talabalikka qabul qilish")
            harakatlar.append(TalabaHarakati(talaba=t, buyruq=qabul_b[key], yangi_guruh=t.guruh, yangi_holat="faol",
                                             yangi_tolov=t.tolov_turi))
        kurs_b = {}
        for t in talabalar:
            if t.guruh.kurs >= 2:
                fk = t.guruh.yonalish.kafedra.fakultet
                if fk.kod not in kurs_b:
                    kurs_b[fk.kod] = Buyruq.objects.create(raqam=f"K-{JORIY}-{fk.kod}", sana=date(JORIY, 8, 28),
                                                           turi="kurs", oquv_yili=yillar[JORIY],
                                                           izoh="Kursdan kursga o'tkazish")
                harakatlar.append(TalabaHarakati(talaba=t, buyruq=kurs_b[fk.kod], eski_guruh=t.guruh,
                                                 yangi_guruh=t.guruh, eski_holat="faol", yangi_holat="faol"))

        def partiyalab(qs, turi, prefix, eski, yangi):
            qs = list(qs)
            R.shuffle(qs)
            for b, i in enumerate(range(0, len(qs), 25), 1):
                sana = date(JORIY, 9, 10) + timedelta(days=R.randint(0, 75))
                buy = Buyruq.objects.create(raqam=f"{prefix}-{JORIY}-{b:03d}", sana=sana, turi=turi,
                                            oquv_yili=yillar[JORIY])
                for t in qs[i:i + 25]:
                    harakatlar.append(TalabaHarakati(talaba=t, buyruq=buy, eski_guruh=t.guruh, yangi_guruh=t.guruh,
                                                     eski_holat=eski, yangi_holat=yangi))
        partiyalab([t for t in talabalar if t.holati == "tatilda"], "tatil", "T", "faol", "tatilda")
        partiyalab([t for t in talabalar if t.holati == "chetlatilgan"], "chetlatish", "CH", "faol", "chetlatilgan")
        TalabaHarakati.objects.bulk_create(harakatlar, batch_size=5000)

        # Guruh almashtirish namunalari (haqiqiy o'zgarish bilan)
        by_yk = {}
        for g in hamma_g:
            by_yk.setdefault((g.yonalish_id, g.kurs), []).append(g)
        nomzodlar = [t for t in talabalar if t.holati == "faol" and len(by_yk[(t.guruh.yonalish_id, t.guruh.kurs)]) > 1]
        b = Buyruq.objects.create(raqam=f"G-{JORIY}-001", sana=date(JORIY, 10, 14), turi="guruh",
                                  oquv_yili=yillar[JORIY], izoh="Talabalarning arizasiga ko'ra")
        for t in R.sample(nomzodlar, 30):
            yangi = R.choice([g for g in by_yk[(t.guruh.yonalish_id, t.guruh.kurs)] if g.id != t.guruh_id])
            TalabaHarakati.objects.create(talaba=t, buyruq=b, eski_guruh=t.guruh, yangi_guruh=yangi)
            t.guruh = yangi
            t.save(update_fields=["guruh"])

        # O'tgan yillar arxivi
        jami_hozir = sum(s[5] for s in FAKULTETLAR)
        yon_hozir = Yonalish.objects.count()
        for y, (tal, yon) in OTGAN_YILLAR.items():
            for f, spec in zip(fak_objs, FAKULTETLAR):
                ulush = spec[5] / jami_hozir
                n = round(tal * ulush * R.uniform(.96, 1.04))
                u = lambda a, b: round(n * R.uniform(a, b))  # noqa: E731
                KontingentArxivi.objects.create(oquv_yili=yillar[y], fakultet=f, talabalar_soni=n,
                                                grant_soni=u(.42, .47),
                                                yonalishlar_soni=round(yon * len(yon_by_fak[f.id]) / yon_hozir),
                                                sirtqi_soni=u(.09, .12), kechki_soni=u(.04, .06),
                                                qabul_soni=u(.25, .29), bitirgan_soni=u(.16, .19),
                                                tatil_soni=u(.028, .036), kochirilgan_soni=u(.012, .016),
                                                chetlatilgan_soni=u(.007, .011))
            # Yaxlitlash farqini birinchi fakultetga qo'shish — jami aniq bo'lsin
            arx = KontingentArxivi.objects.filter(oquv_yili=yillar[y])
            for maydon, kerak in (("talabalar_soni", tal), ("yonalishlar_soni", yon)):
                farq = kerak - sum(arx.values_list(maydon, flat=True))
                a = arx.get(fakultet=fak_objs[0])
                setattr(a, maydon, getattr(a, maydon) + farq)
                a.save()

        self._oquv_jarayoni(fak_objs, kaf_by_fak, xodimlar, yillar[JORIY])
        self._baholar()
        self._qarindoshlar()

        U = get_user_model()
        if not U.objects.filter(username="admin").exists():
            U.objects.create_superuser("admin", "admin@unibase.uz", "admin123", first_name="Admin")
        self._foydalanuvchilar()
        TizimSozlamalari.ol()
        self._hisobotlar()
        self._sifat_demo()
        self._audit_demo()
        self._reja_hisobotlar()
        # Katta hajmli yozuvdan keyin so'rovlar rejalashtiruvchisi uchun statistikani yangilash
        from django.db import connection
        if connection.vendor == "postgresql":
            with connection.cursor() as c:
                c.execute("ANALYZE")
        self.stdout.write(self.style.SUCCESS(
            f"Tayyor: {Fakultet.objects.count()} fakultet, {Kafedra.objects.count()} kafedra, "
            f"{Yonalish.objects.count()} yo'nalish, {Guruh.objects.count()} guruh, {Xodim.objects.count()} xodim, "
            f"{Talaba.objects.count()} talaba, {TalabaHarakati.objects.count()} harakat yozuvi.\n"
            f"Kirish: admin / admin123"))

    # ------------------------------------------------------------------
    def _oquv_jarayoni(self, fak_objs, kaf_by_fak, xodimlar, yil):
        """Fanlar, haftalik dars jadvali va davomat (qoldirilgan darslar)."""
        fanlar_by_fak = {}
        for f in fak_objs:
            ks = kaf_by_fak[f.id]
            lst = []
            for i, nom in enumerate(FANLAR[f.kod]):
                lst.append(Fan.objects.create(nomi=nom, kafedra=ks[i % len(ks)], kredit=R.choice([4, 5, 6])))
            fanlar_by_fak[f.id] = lst
        fl = next(f for f in fak_objs if f.kod == "FL")
        tf = next(f for f in fak_objs if f.kod == "TF")
        umumiy = [Fan.objects.create(nomi="Ingliz tili", kafedra=kaf_by_fak[fl.id][0]),
                  Fan.objects.create(nomi="O'zbekiston tarixi", kafedra=kaf_by_fak[fl.id][-1]),
                  Fan.objects.create(nomi="Falsafa", kafedra=kaf_by_fak[fl.id][-1]),
                  Fan.objects.create(nomi="Oliy matematika", kafedra=kaf_by_fak[tf.id][1])]
        oqit_by_fak = {}
        for x in xodimlar:
            if x.kafedra_id:
                oqit_by_fak.setdefault(x.kafedra.fakultet_id, []).append(x)
        jadval = []
        for g in Guruh.objects.select_related("yonalish__kafedra"):
            fid = g.yonalish.kafedra.fakultet_id
            fanlar = R.sample(fanlar_by_fak[fid], 5) + R.sample(umumiy, 2)
            slotlar = R.sample([(k, p) for k in range(1, 7) for p in (1, 2, 3) if not (k == 6 and p == 3)], R.randint(9, 11))
            for i, (k, p) in enumerate(sorted(slotlar)):
                jadval.append(DarsJadvali(guruh=g, hafta_kuni=k, para=p, fan=fanlar[i % len(fanlar)],
                                          oqituvchi=R.choice(oqit_by_fak[fid]), xona=f"{R.randint(1, 4)}{R.randint(1, 3)}{R.randint(0, 9)}"))
        DarsJadvali.objects.bulk_create(jadval, batch_size=5000)

        # Davomat: semestr boshidan bugungacha, o'rtacha 5,4% dars qoldiriladi
        bosh, oxir = yil.boshlanish, min(date.today(), yil.tugash)
        sanalar = {k: [] for k in range(1, 8)}
        d = bosh
        while d <= oxir:
            sanalar[d.isoweekday()].append(d)
            d += timedelta(days=1)
        talabalar = {}
        for tid, gid in Talaba.objects.filter(holati__in=["faol", "tatilda"]).values_list("id", "guruh_id"):
            talabalar.setdefault(gid, []).append(tid)
        guruh_p = {gid: R.uniform(.025, .09) for gid in talabalar}
        yozuv = []
        for dj in DarsJadvali.objects.values_list("id", "guruh_id", "hafta_kuni"):
            tlar = talabalar.get(dj[1], [])
            if not tlar:
                continue
            for sana in sanalar[dj[2]]:
                k = R.binomialvariate(len(tlar), guruh_p[dj[1]])
                for tid in R.sample(tlar, k):
                    yozuv.append(Davomat(talaba_id=tid, dars_id=dj[0], sana=sana, sababli=R.random() < .3))
        Davomat.objects.bulk_create(yozuv, batch_size=10000)

    def _foydalanuvchilar(self):
        from django.contrib.auth.models import Group
        from core.roles import rollarni_yarat
        rollarni_yarat()
        U = get_user_model()
        royxat = [("asadbek", "Asadbek Shuhrat o'g'li", "Karimov", "Administrator"),
                  ("dilnoza", "Dilnoza Alisher qizi", "Rustamova", "Dekan"),
                  ("temur", "Temur Bekzod o'g'li", "Abdullayev", "Registrator"),
                  ("mohinur", "Mohinur Ilhom qizi", "Sattorova", None),
                  ("javohir", "Javohir Akmal o'g'li", "Yo'ldoshev", None),
                  ("davron", "Davron", "Rahimov", "Dekan"), ("zarina", "Zarina", "Abdullayeva", "Registrator"),
                  ("akmal", "Akmal", "Tursunov", "Registrator"), ("nodira", "Nodira", "Karimova", None)]
        for i, (u, ism, fam, rol) in enumerate(royxat):
            usr = U.objects.create_user(u, f"{u}@unibase.uz", "Unibase2026", first_name=ism, last_name=fam,
                                        is_staff=(rol == "Administrator"), is_active=(u != "javohir"))
            if rol:
                usr.groups.add(Group.objects.get(name=rol))
            usr.last_login = timezone.now() - timedelta(hours=R.randint(1, 240))
            usr.date_joined = timezone.now() - timedelta(days=R.randint(20, 400))
            usr.save()

    def _hisobotlar(self):
        from core import reports
        U = get_user_model()
        mualliflar = [U.objects.get(username=u) for u in ("admin", "davron", "zarina", "akmal", "nodira", "admin")]
        joriy = OquvYili.objects.get(joriy=True).pk
        reja = [("kontingent", "pdf"), ("fakultet", "xlsx"), ("status", "pdf"), ("guruh", "xlsx"),
                ("hudud", "pdf"), ("kontingent", "xlsx")]
        for i, ((turi, fmt), m) in enumerate(zip(reja, mualliflar)):
            h = reports.yarat(turi, fmt, {"yil": joriy}, m)
            Hisobot.objects.filter(pk=h.pk).update(yaratilgan=timezone.now() - timedelta(days=(len(reja) - i) * 2,
                                                                                         hours=R.randint(0, 8)))

    def _sifat_demo(self):
        """Smart Data Control namoyishi uchun real hayotdagidek xatolar kiritiladi va tekshiruv o'tkaziladi."""
        from core import sifat
        from core.models import SifatTekshiruvi
        ids = R.sample(list(Talaba.objects.filter(holati="faol").order_by("id").values_list("id", flat=True)), 600)
        kq = list(Talaba.objects.filter(pk__in=ids).select_related("guruh__yonalish"))
        kq.sort(key=lambda t: ids.index(t.pk))
        it = iter(kq)
        # 1) Dublikatlar: bir xil shaxs ikki marta kiritilgan (21 juft)
        for _ in range(21):
            a, b = next(it), next(it)
            Talaba.objects.filter(pk=b.pk).update(familiya=a.familiya, ism=a.ism, otasining_ismi=a.otasining_ismi,
                                                  tugilgan_sana=a.tugilgan_sana, jins=a.jins)
        # 2) To'ldirilmagan maydonlar
        for _ in range(120):
            Talaba.objects.filter(pk=next(it).pk).update(telefon="")
        for _ in range(63):
            Talaba.objects.filter(pk=next(it).pk).update(manzil="")
        # 3) Bog'lanish xatosi: grant o'rni yo'q yo'nalishda grant (jami grant soni o'zgarmaydi)
        notogri = list(Talaba.objects.filter(holati="faol", tolov_turi="kontrakt", guruh__yonalish__grant_mavjud=False).order_by("id")[:15])
        almash = list(Talaba.objects.filter(holati="faol", tolov_turi="grant").exclude(pk__in=[t.pk for t in kq]).order_by("id")[:len(notogri)])
        Talaba.objects.filter(pk__in=[t.pk for t in notogri]).update(tolov_turi="grant")
        Talaba.objects.filter(pk__in=[t.pk for t in almash]).update(tolov_turi="kontrakt")
        # 4) Format xatolari
        for _ in range(40):
            t = next(it)
            raqam = re.sub(r"\D", "", t.telefon)[3:]
            Talaba.objects.filter(pk=t.pk).update(telefon=R.choice([raqam, "8" + raqam, "+998" + raqam]))
        for _ in range(20):
            t = next(it)
            Talaba.objects.filter(pk=t.pk).update(familiya=t.familiya.lower())
        # Oxirgi 7 kunlik tekshiruvlar tarixi (bugungi — haqiqiy tekshiruv)
        jami = Talaba.objects.count()
        for i, q in enumerate([0.931, 0.946, 0.957, 0.964, 0.958, 0.966], 0):
            m = round(jami * (1 - q))
            SifatTekshiruvi.objects.create(vaqt=timezone.now() - timedelta(days=6 - i, hours=R.randint(1, 5)), jami=jami,
                                           muammoli=m, dublikat=round(m * .14), toldirilmagan=round(m * .58),
                                           boglanish=round(m * .07), format=round(m * .21), davomiylik_ms=R.randint(800, 1500))
        sifat.ishga_tushir(get_user_model().objects.filter(username="admin").first())

    def _audit_demo(self):
        """Xavfsizlik markazi uchun so'nggi kunlardagi namunaviy faoliyat."""
        from core.models import AuditLog
        U = get_user_model()
        users = list(U.objects.all())
        talabalar = list(Talaba.objects.filter(pk__in=R.sample(list(Talaba.objects.values_list("id", flat=True)), 40)))
        log, vaqtlar = [], []
        for i in range(420):
            u = R.choice(users)
            vaqt = timezone.now() - timedelta(minutes=R.randint(5, 7 * 24 * 60))
            r = R.random()
            if r < .45:
                log.append(AuditLog(foydalanuvchi=u, login=u.username, amal="kirish", obyekt_turi="Sessiya",
                                    ip=f"10.0.{R.randint(1, 20)}.{R.randint(2, 250)}",
                                    qurilma=R.choices(["Kompyuter", "Telefon", "Planshet", "Boshqa"], [62, 28, 6, 4])[0]))
            elif r < .8:
                t = R.choice(talabalar)
                maydon = R.choice(["telefon", "manzil", "email"])
                log.append(AuditLog(foydalanuvchi=u, login=u.username, amal="ozgartirish", obyekt_turi="Talaba",
                                    obyekt_id=str(t.pk), obyekt=t.fish, ozgarishlar={maydon: ["", getattr(t, maydon)]},
                                    ip=f"10.0.{R.randint(1, 20)}.{R.randint(2, 250)}"))
            elif r < .9:
                log.append(AuditLog(foydalanuvchi=u, login=u.username, amal="eksport", obyekt_turi="Hisobot",
                                    obyekt="Kontingent hisoboti", ip=f"10.0.{R.randint(1, 20)}.{R.randint(2, 250)}"))
            else:
                log.append(AuditLog(login=R.choice(["admin", "root", "test", u.username]), amal="xato_kirish",
                                    obyekt_turi="Sessiya", ip=f"185.{R.randint(1, 250)}.{R.randint(1, 250)}.{R.randint(2, 250)}"))
            vaqtlar.append(vaqt)
        yaratilgan = AuditLog.objects.bulk_create(log)
        # auto_now_add bulk_create'da hozirgi vaqtni qo'yadi — haqiqiy vaqtlarni tiklaymiz
        for a, v in zip(yaratilgan, vaqtlar):
            a.vaqt = v
        AuditLog.objects.bulk_update(yaratilgan, ["vaqt"])

    def _baholar(self):
        """Yakunlangan semestrlar uchun yakuniy baholar (100 ballik)."""
        from core.models import Baho
        fanlar = {}
        for f in Fan.objects.select_related("kafedra"):
            fanlar.setdefault(f.kafedra.fakultet_id, []).append(f)
        umumiy = [f for f in Fan.objects.filter(nomi__in=["Ingliz tili", "O'zbekiston tarixi", "Falsafa", "Oliy matematika"])]
        reja = {}
        yozuv = []
        for t in Talaba.objects.select_related("guruh__yonalish__kafedra").iterator(chunk_size=3000):
            g = t.guruh
            tugagan = 2 * (g.kurs - 1)
            if not tugagan:
                continue
            qobiliyat = R.gauss(78, 9)
            ent = JORIY - g.kurs + 1
            for sem in range(1, tugagan + 1):
                key = (g.id, sem)
                if key not in reja:
                    fk = [f for f in fanlar[g.yonalish.kafedra.fakultet_id] if f.nomi not in [u.nomi for u in umumiy]]
                    reja[key] = R.sample(fk, 5) + R.sample(umumiy, 1)
                yil = ent + (sem + 1) // 2
                sana = date(yil, 1, 20) if sem % 2 else date(yil, 6, 20)
                for f in reja[key]:
                    ball = max(35, min(100, round(qobiliyat + R.gauss(0, 7))))
                    yozuv.append(Baho(talaba_id=t.id, fan_id=f.id, semestr=sem, ball=ball, sana=sana))
            if len(yozuv) > 20000:
                Baho.objects.bulk_create(yozuv, batch_size=10000)
                yozuv = []
        Baho.objects.bulk_create(yozuv, batch_size=10000)

    def _qarindoshlar(self):
        from core.models import Qarindosh
        ish = ["Xususiy tadbirkor", "O'qituvchi", "Shifokor", "Muhandis", "Davlat xizmatchisi", "Haydovchi", "Uy bekasi", "Nafaqada"]
        yozuv = []
        for t in Talaba.objects.only("id", "familiya", "otasining_ismi", "jins").iterator(chunk_size=4000):
            erkak_fam = t.familiya[:-1] if t.jins == "A" and t.familiya.endswith("a") else t.familiya
            ota = t.otasining_ismi.replace(" o'g'li", "").replace(" qizi", "")
            yozuv.append(Qarindosh(talaba_id=t.id, kim="ota", fish=f"{erkak_fam} {ota}", telefon=telefon(), ish_joyi=R.choice(ish)))
            yozuv.append(Qarindosh(talaba_id=t.id, kim="ona", fish=f"{ayol_fam(erkak_fam)} {R.choice(AYOL)}", telefon=telefon(),
                                   ish_joyi=R.choice(ish)))
        Qarindosh.objects.bulk_create(yozuv, batch_size=10000)

    def _reja_hisobotlar(self):
        from core.models import RejaHisobot
        admin = get_user_model().objects.filter(username="admin").first()
        bugun = timezone.localtime().replace(hour=3, minute=0, second=0, microsecond=0)
        RejaHisobot.objects.create(nomi="Haftalik kontingent hisoboti", turi="kontingent", format="pdf", davr="haftalik",
                                   keyingi=bugun + timedelta(days=7 - bugun.weekday()), muallif=admin)
        RejaHisobot.objects.create(nomi="Oylik davomat hisoboti", turi="davomat", format="xlsx", davr="oylik",
                                   keyingi=bugun.replace(day=1) + timedelta(days=32), muallif=admin)
        RejaHisobot.objects.create(nomi="Kunlik kontingent harakati", turi="harakat", format="xlsx", davr="kunlik",
                                   keyingi=bugun + timedelta(days=1), muallif=admin, faol=False)

    def _talaba(self, g, fak_no, id_seq, used_j, used_p, tumanlar):
        jins = R.choice("EA")
        fam, ism, ota = odam(jins)
        ent = JORIY - g.kurs + 1
        tug = date(ent - 18 - (4 if g.yonalish.daraja == "magistratura" else 0), 1, 1) + timedelta(days=R.randint(0, 600))
        prefix = f"U{ent % 100:02d}{fak_no:02d}"
        id_seq[prefix] = id_seq.get(prefix, 0) + 1
        while True:
            bosh = ("5" if jins == "E" else "6") if tug.year >= 2000 else ("3" if jins == "E" else "4")
            j = f"{bosh}{tug:%d%m%y}{R.randint(10000000, 99999999)}"[:14]
            if j not in used_j:
                used_j.add(j)
                break
        while True:
            p = f"A{R.choice('ABCDE')}{R.randint(1000000, 9999999)}"
            if p not in used_p:
                used_p.add(p)
                break
        hudud = R.choices(tumanlar, HUDUD_VAZN)[0]
        royxat = date(ent, 8, 18) + timedelta(days=R.randint(0, 20))
        if ent == JORIY and R.random() < .01:
            royxat = date(JORIY, 9, 15) + timedelta(days=R.randint(0, 70))
        return Talaba(talaba_id=f"{prefix}{id_seq[prefix]:04d}", familiya=fam, ism=ism, otasining_ismi=ota,
                      jins=jins, tugilgan_sana=tug, jshshir=j, pasport=p, telefon=telefon(), tuman=R.choice(hudud),
                      manzil=f"{R.choice(['Mustaqillik', 'Navoiy', 'Amir Temur', 'Bobur', 'Olmazor', 'Yangi hayot'])} ko'chasi, {R.randint(1, 120)}-uy",
                      guruh=g, tolov_turi="kontrakt", holati="faol", royxatga_olingan=royxat)
