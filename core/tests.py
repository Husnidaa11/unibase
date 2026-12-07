from datetime import date, timedelta

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Buyruq, Fakultet, Guruh, Talaba, TalabaHarakati, Tuman, Yonalish
from .services import KONTINGENT


class UniBaseTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", verbosity=0, stdout=open("/dev/null", "w"))

    def setUp(self):
        self.client.login(username="admin", password="admin123")

    def test_namunaviy_malumotlar(self):
        self.assertEqual(Talaba.objects.filter(holati__in=KONTINGENT).count(), 12846)
        self.assertEqual(Talaba.objects.filter(holati__in=KONTINGENT, tolov_turi="grant").count(), 5698)
        self.assertEqual(Yonalish.objects.count(), 126)
        self.assertEqual(Guruh.objects.count(), 324)

    def test_sahifalar_ochiladi(self):
        t = Talaba.objects.first()
        for name, args in [("dashboard", []), ("talabalar", []), ("fakultetlar", []), ("kafedralar", []),
                           ("yonalishlar", []), ("guruhlar", []), ("kontingent", []), ("hisobotlar", []),
                           ("talaba_detail", [t.pk]), ("talaba_yangi", []), ("harakat_yangi", []),
                           ("fakultet_yangi", []), ("kafedra_yangi", []), ("yonalish_yangi", []), ("guruh_yangi", [])]:
            r = self.client.get(reverse(name, args=args))
            self.assertEqual(r.status_code, 200, name)
        self.assertContains(self.client.get(reverse("qidiruv") + "?q=Karimov"), "Karimov")

    def test_login_talab_qilinadi(self):
        self.client.logout()
        r = self.client.get(reverse("talabalar"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("login"), r["Location"])

    def test_filtr_va_excel(self):
        f = Fakultet.objects.get(kod="IT")
        r = self.client.get(reverse("talabalar"), {"fakultet": f.pk, "tolov": "grant"})
        self.assertTrue(all(t.tolov_turi == "grant" for t in r.context["page"]))
        r = self.client.get(reverse("talabalar_excel"), {"fakultet": f.pk})
        self.assertEqual(r["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        r = self.client.get(reverse("hisobotlar"), {"excel": "kontingent"})
        self.assertEqual(r.status_code, 200)

    def test_talabalar_excel_table_keeps_filters_and_cell_types(self):
        from io import BytesIO

        from openpyxl import load_workbook

        student = Talaba.objects.first()
        response = self.client.get(reverse("talabalar_excel"), {"q": student.talaba_id})
        self.assertEqual(response.status_code, 200)
        self.assertIn("talabalar.xlsx", response["Content-Disposition"])
        worksheet = load_workbook(BytesIO(response.content))["Talabalar"]
        self.assertEqual(worksheet.freeze_panes, "D2")
        self.assertEqual(worksheet.tables["UniBaseData"].ref, "A1:N2")
        self.assertEqual(worksheet.tables["UniBaseData"].autoFilter.ref, "A1:N2")
        self.assertEqual(worksheet["B2"].value, student.talaba_id)
        self.assertEqual(worksheet["B2"].data_type, "s")
        self.assertEqual(worksheet["E2"].value.date(), student.tugilgan_sana)
        self.assertGreater(worksheet.row_dimensions[1].height, 24)
        self.assertEqual([worksheet[f"{c}1"].value for c in "IJK"], ["Kurs", "Ta'lim shakli", "To'lov turi"])

        empty = self.client.get(reverse("talabalar_excel"), {"q": "uni-base-no-student-match"})
        worksheet = load_workbook(BytesIO(empty.content))["Talabalar"]
        self.assertEqual(worksheet.max_row, 1)
        self.assertEqual(len(worksheet.tables), 0)

    def test_yangi_talaba_va_qabul_harakati(self):
        g = Guruh.objects.filter(yonalish__kontrakt_mavjud=True, kurs=1).first()
        data = {"familiya": "Testov", "ism": "Sinov", "otasining_ismi": "Ali o'g'li", "jins": "E",
                "tugilgan_sana": "2007-05-01", "jshshir": "12345678901234", "pasport": "AZ1234567",
                "tuman": Tuman.objects.first().pk, "guruh": g.pk, "tolov_turi": "kontrakt", "holati": "faol",
                "royxatga_olingan": date.today().isoformat()}
        r = self.client.post(reverse("talaba_yangi"), data)
        self.assertEqual(r.status_code, 302)
        t = Talaba.objects.get(jshshir="12345678901234")
        self.assertRegex(t.talaba_id, r"^U\d{8}$")
        self.assertTrue(t.harakatlar.filter(buyruq__turi="qabul").exists())

    def test_buyruq_guruhni_ozgartiradi_va_tarix_yoziladi(self):
        t = Talaba.objects.filter(holati="faol").first()
        yangi = Guruh.objects.exclude(pk=t.guruh_id).first()
        eski = t.guruh
        r = self.client.post(reverse("harakat_yangi"), {"turi": "guruh", "raqam": "TEST-1", "sana": "2026-11-20",
                                                        "talabalar": [t.pk], "yangi_guruh": yangi.pk})
        self.assertEqual(r.status_code, 302)
        t.refresh_from_db()
        self.assertEqual(t.guruh, yangi)
        h = TalabaHarakati.objects.get(talaba=t, buyruq__raqam="TEST-1")
        self.assertEqual((h.eski_guruh, h.yangi_guruh), (eski, yangi))

    def test_chetlatish_kontingentni_kamaytiradi(self):
        oldin = Talaba.objects.filter(holati__in=KONTINGENT).count()
        t = Talaba.objects.filter(holati="faol").first()
        self.client.post(reverse("harakat_yangi"), {"turi": "chetlatish", "raqam": "TEST-2", "sana": "2026-11-20",
                                                    "talabalar": [t.pk]})
        self.assertEqual(Talaba.objects.filter(holati__in=KONTINGENT).count(), oldin - 1)

    def test_takroriy_buyruq_raqami_rad_etiladi(self):
        b = Buyruq.objects.first()
        t = Talaba.objects.first()
        r = self.client.post(reverse("harakat_yangi"), {"turi": "tatil", "raqam": b.raqam, "sana": "2026-11-20",
                                                        "talabalar": [t.pk]})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context["form"].errors.get("raqam"))

    def test_bogliq_fakultetni_ochirib_bolmaydi(self):
        f = Fakultet.objects.first()
        self.client.post(reverse("fakultet_delete", args=[f.pk]))
        self.assertTrue(Fakultet.objects.filter(pk=f.pk).exists())

    def test_cheklovlar(self):
        # CHECK: yo'nalishda kamida bitta to'lov turi bo'lishi shart
        y = Yonalish.objects.first()
        y.grant_mavjud = y.kontrakt_mavjud = False
        with self.assertRaises(IntegrityError), transaction.atomic():
            y.save()
        # UNIQUE: JShShIR takrorlanmaydi
        t = Talaba.objects.first()
        t2 = Talaba.objects.last()
        t2.jshshir = t.jshshir
        with self.assertRaises(IntegrityError), transaction.atomic():
            t2.save()

    def test_yil_tanlash(self):
        from .models import OquvYili
        y = OquvYili.objects.get(nomi="2024/2025")
        self.client.post(reverse("yil_tanlash"), {"yil": y.pk, "next": "/"})
        r = self.client.get(reverse("dashboard"))
        self.assertEqual(r.context["jami"], 9781)


# ---------------------------------------------------------------------------
# 2-bosqich: AI, hisobotlar, rollar, sozlamalar
# ---------------------------------------------------------------------------
import json  # noqa: E402
import tempfile  # noqa: E402

from django.contrib.auth.models import Group, User  # noqa: E402
from django.test import override_settings  # noqa: E402

from . import ai  # noqa: E402
from .models import AiSorov, Hisobot, TizimSozlamalari  # noqa: E402

TMP_MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class IkkinchiBosqichTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", verbosity=0, stdout=open("/dev/null", "w"))

    def setUp(self):
        self.client.login(username="admin", password="admin123")

    def test_yangi_sahifalar(self):
        for name in ("ai", "kontingent", "harakatlar", "guruhlar", "hisobotlar", "hisobotlar_barchasi", "admin_panel",
                     "foydalanuvchi_yangi"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get(reverse("kontingent"), {"shakl": "sirtqi", "din": "yillik"}).status_code, 200)
        g = Guruh.objects.first()
        r = self.client.get(reverse("guruhlar"), {"g": g.pk})
        self.assertEqual(r.context["tanlangan"], g)

    def test_ai_javoblari(self):
        r = ai.javob("Axborot texnologiyalari fakultetida nechta grant asosida o'qiydigan talaba bor?")
        f = Fakultet.objects.get(kod="IT")
        kutilgan = Talaba.objects.filter(holati__in=KONTINGENT, tolov_turi="grant",
                                         guruh__yonalish__kafedra__fakultet=f).count()
        self.assertIn(f"{kutilgan:,}".replace(",", " "), r["matn"])
        self.assertEqual(r["fakultet"], f.pk)
        self.assertIn("SELECT", r["sql"])
        # "Iqtisodiyot fakulteti" yo'nalish sifatida emas, fakultet sifatida tushunilishi kerak
        e = ai.ajrat("Iqtisodiyot fakultetida 2-kursda nechta qiz bor?")
        self.assertEqual(e["fakultet"].kod, "IQ")
        self.assertIsNone(e["yonalish"])
        self.assertEqual((e["kurs"], e["jins"]), (2, "A"))
        for q in ("Fakultetlar bo'yicha statistika", "O'tgan yillar bilan taqqoslash", "Davomat qanday?",
                  "Tavsiyalar bering", "Eng ko'p talaba qaysi viloyatdan?", "salom"):
            self.assertTrue(ai.javob(q)["matn"], q)

    def test_ai_endpoint_va_tarix(self):
        r = self.client.post(reverse("ai_sorov"), json.dumps({"savol": "Kurslar kesimida talabalar"}),
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["javob"]["chart"]["type"], "bar2")
        self.assertEqual(AiSorov.objects.filter(foydalanuvchi__username="admin").count(), 1)
        self.assertEqual(self.client.post(reverse("ai_sorov"), "{}", content_type="application/json").status_code, 400)

    def test_hisobot_pdf_va_excel(self):
        oldin = Hisobot.objects.count()
        for fmt, boshi in (("pdf", b"%PDF"), ("xlsx", b"PK")):
            r = self.client.post(reverse("hisobot_yarat"), {"turi": "kontingent", "format": fmt, "status": ""})
            self.assertEqual(r.status_code, 200)
            self.assertTrue(b"".join(r.streaming_content).startswith(boshi))
        self.assertEqual(Hisobot.objects.count(), oldin + 2)
        r = self.client.get(reverse("hisobot_korish"), {"turi": "fakultet", "json": 1})
        self.assertEqual(r.json()["jami"], 12846)
        self.assertEqual(self.client.get(reverse("hisobot_korish"), {"turi": "davomat"}).status_code, 200)

    def test_xodim_rollari_va_ish_panellari(self):
        for role, allowed, denied in (
            ("Dekan", "smart_reports", "talaba_yangi"),
            ("Registrator", "talaba_yangi", "smart_reports"),
            (None, None, "talabalar"),
        ):
            with self.subTest(role=role):
                user = User.objects.create_user(f"role-test-{role}")
                if role:
                    user.groups.add(Group.objects.get(name=role))
                self.client.force_login(user)
                response = self.client.get(reverse("dashboard"))
                self.assertContains(response, f"{role or 'Rol tayinlanmagan'} paneli")
                if allowed:
                    self.assertEqual(self.client.get(reverse(allowed)).status_code, 200)
                self.assertEqual(self.client.get(reverse(denied)).status_code, 403)
                self.assertEqual(self.client.get(reverse("admin_panel")).status_code, 403)

    def test_talaba_kabineti_faqat_oz_profilini_korsatadi(self):
        student, other = Talaba.objects.order_by("pk")[:2]
        user = User.objects.create_user("student-portal")
        user.groups.add(Group.objects.get(name="Talaba"))
        self.client.force_login(user)
        url = reverse("talaba_kabinet")
        self.assertContains(self.client.get(url), "administratorga murojaat")
        student.akkaunt = user
        student.save(update_fields=["akkaunt"])
        self.assertRedirects(self.client.get(reverse("dashboard")), url)
        self.assertContains(self.client.get(url, {"pk": other.pk}), student.talaba_id)
        self.assertNotContains(self.client.get(url, {"pk": other.pk}), other.talaba_id)
        self.assertEqual(self.client.get(reverse("talaba_detail", args=[other.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin_panel")).status_code, 403)

    def test_kuchli_parol_va_foydalanuvchi(self):
        rol = Group.objects.get(name="Dekan").pk
        r = self.client.post(reverse("foydalanuvchi_yangi"), {"username": "d1", "rol": rol, "parol": "oddiy", "is_active": "on"})
        self.assertFalse(User.objects.filter(username="d1").exists())
        self.assertTrue(r.context["form"].errors["parol"])
        self.client.post(reverse("foydalanuvchi_yangi"), {"username": "d1", "rol": rol, "parol": "Kuchli2026", "is_active": "on"})
        self.assertTrue(User.objects.get(username="d1").groups.filter(name="Dekan").exists())

    def test_sozlamalar_va_zaxira(self):
        self.client.post(reverse("sozlamalar_saqlash"), {"tizim_nomi": "UniBase Pro", "vaqt_zonasi": "Asia/Tashkent",
                                                         "sessiya_daqiqa": 45, "kuchli_parol": "on"})
        s = TizimSozlamalari.ol()
        self.assertEqual((s.tizim_nomi, s.sessiya_daqiqa, s.sessiya_cheklov), ("UniBase Pro", 45, False))
        self.assertContains(self.client.get(reverse("dashboard")), "UniBase Pro")
        self.client.post(reverse("zaxira_yarat"))
        r = self.client.get(reverse("zaxira_yuklash"))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(b"".join(r.streaming_content).startswith(b"\x1f\x8b"))  # gzip


# ---------------------------------------------------------------------------
# UniBase 2.0: Smart Data Control, audit, xavfsizlik, SQL, import
# ---------------------------------------------------------------------------
from io import BytesIO  # noqa: E402

from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402

from . import sifat  # noqa: E402
from .models import AiSorov, AuditLog, MalumotMuammo, SifatTekshiruvi  # noqa: E402


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class UniBase2Test(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", verbosity=0, stdout=open("/dev/null", "w"))

    def setUp(self):
        self.client.login(username="admin", password="admin123")

    def test_sahifalar(self):
        t = Talaba.objects.first()
        for url in ["/smart-data/", "/smart-data/tarix/", "/malumotlar-bazasi/?tab=er", "/malumotlar-bazasi/?tab=jadvallar",
                    "/malumotlar-bazasi/?tab=sql", "/xavfsizlik/", "/ozgarishlar/", "/import/", "/ai/",
                    f"/talabalar/{t.pk}/?tab=davomat", f"/talabalar/{t.pk}/?tab=tarix", f"/talabalar/{t.pk}/?tab=hujjatlar",
                    "/manifest.webmanifest", "/sw.js"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        r = self.client.get(f"/talabalar/{t.pk}/malumotnoma/")
        self.assertTrue(r.content.startswith(b"%PDF"))

    def test_sifat_tekshiruvi_aniqlaydi_va_tuzatadi(self):
        t = SifatTekshiruvi.objects.first()
        self.assertGreater(t.muammoli, 0)
        self.assertTrue(MalumotMuammo.objects.filter(kod="dub_fish").exists())
        self.assertTrue(MalumotMuammo.objects.filter(kod="grant_yoq").exists())
        # Telefon formatini avtomatik tuzatish
        talaba = MalumotMuammo.objects.filter(kod="tel_format").first().talaba
        self.client.post("/smart-data/tuzat/")
        talaba.refresh_from_db()
        self.assertRegex(talaba.telefon, r"^\+998 \d{2} \d{3} \d{2} \d{2}$")
        self.assertFalse(MalumotMuammo.objects.filter(talaba=talaba, kod="tel_format").exists())
        # JShShIR va tug'ilgan sana mosligi
        x = Talaba.objects.exclude(pk=talaba.pk).first()
        Talaba.objects.filter(pk=x.pk).update(jshshir="5" + "010101" + x.jshshir[7:])
        sifat.ishga_tushir()
        self.assertTrue(MalumotMuammo.objects.filter(talaba=x, kod="jshshir_sana").exists() or x.tugilgan_sana.strftime("%d%m%y") == "010101")
        self.assertEqual(sifat.telefon_normallash("901234567"), "+998 90 123 45 67")

    def test_tasdiqlangan_muammo_qayta_chiqmaydi(self):
        m = MalumotMuammo.objects.first()
        self.client.post(f"/smart-data/muammo/{m.pk}/", {"holat": "tasdiqlangan"})
        sifat.ishga_tushir()
        self.assertEqual(MalumotMuammo.objects.get(pk=m.pk).holat, "tasdiqlangan")

    def test_audit_jurnali(self):
        t = Talaba.objects.first()
        oldin = AuditLog.objects.count()
        data = {f: getattr(t, f) for f in ("familiya", "ism", "otasining_ismi", "jins", "jshshir", "pasport", "email",
                                           "manzil", "tolov_turi", "holati", "talaba_id")}
        data.update(tugilgan_sana=t.tugilgan_sana.isoformat(), royxatga_olingan=t.royxatga_olingan.isoformat(),
                    tuman=t.tuman_id, guruh=t.guruh_id, telefon="+998 90 000 00 01")
        self.client.post(reverse("talaba_edit", args=[t.pk]), data)
        a = AuditLog.objects.filter(amal="ozgartirish", obyekt_id=str(t.pk)).first()
        self.assertIsNotNone(a)
        self.assertEqual(a.login, "admin")
        self.assertEqual(a.ozgarishlar["telefon"][1], "+998 90 000 00 01")
        self.assertGreater(AuditLog.objects.count(), oldin)

    def test_kirishni_bloklash(self):
        self.client.logout()
        for _ in range(5):
            self.client.post(reverse("login"), {"username": "temur", "password": "xato"})
        r = self.client.post(reverse("login"), {"username": "temur", "password": "Unibase2026"})
        self.assertContains(r, "bloklandi")
        self.assertEqual(AuditLog.objects.filter(amal="xato_kirish", login="temur").count() >= 5, True)

    def test_sql_konsol_faqat_oqish(self):
        from .views_smart import sql_tekshir
        self.assertIsNone(sql_tekshir("DELETE FROM talaba")[0])
        self.assertIsNone(sql_tekshir("SELECT 1; DROP TABLE talaba")[0])
        self.assertIsNone(sql_tekshir("WITH x AS (DELETE FROM talaba RETURNING *) SELECT * FROM x")[0])
        r = self.client.post("/malumotlar-bazasi/sql/", {"sql": "SELECT COUNT(*) AS n FROM talaba"})
        self.assertEqual(r.json()["qatorlar"][0][0], Talaba.objects.count())
        self.assertEqual(self.client.post("/malumotlar-bazasi/sql/", {"sql": "UPDATE talaba SET ism='x'"}).status_code, 400)

    def test_smart_import(self):
        r = self.client.get("/import/shablon/?namuna=1")
        f = SimpleUploadedFile("namuna.xlsx", r.content)
        self.client.post("/import/", {"fayl": f})
        natija = self.client.session["import_natija"]["qatorlar"]
        xato = [q for q in natija if q["xatolar"]]
        self.assertEqual(len(natija), 24)
        self.assertEqual(len(xato), 3)  # JShShIR formati, guruh yo'q, JShShIR bazada bor
        oldin = Talaba.objects.count()
        self.client.post("/import/tasdiqlash/", {"ogoh": "1"})
        self.assertEqual(Talaba.objects.count(), oldin + 21)
        self.assertTrue(AuditLog.objects.filter(amal="import").exists())

    def test_ai_tarix_va_baho(self):
        r = self.client.post(reverse("ai_sorov"), json.dumps({"savol": "Grant va kontrakt nisbati"}), content_type="application/json")
        sid = r.json()["id"]
        self.assertIn("k", r.json()["javob"])
        self.client.post(f"/ai/{sid}/baho/", {"amal": "1"})
        self.client.post(f"/ai/{sid}/baho/", {"amal": "saqla"})
        s = AiSorov.objects.get(pk=sid)
        self.assertEqual((s.baho, s.saqlangan), (1, True))
        self.assertEqual(self.client.get(f"/ai/{sid}/hisobot/").status_code, 200)


# ---------------------------------------------------------------------------
# UniBase 2.0 (davomi): talaba profili, Smart Reports, xavfsizlik, AI tahlil
# ---------------------------------------------------------------------------
from .models import Baho, Izoh, Qarindosh, RejaHisobot, TalabaHujjat  # noqa: E402


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class Profil2Test(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", verbosity=0, stdout=open("/dev/null", "w"))

    def setUp(self):
        self.client.login(username="admin", password="admin123")
        self.t = Talaba.objects.filter(guruh__kurs=3, holati="faol").first()

    def test_profil_tablari_va_gpa(self):
        for tab in ("umumiy", "baholar", "davomat", "tarix", "hujjatlar", "ozgarishlar", "qarindoshlar", "izohlar"):
            self.assertEqual(self.client.get(f"/talabalar/{self.t.pk}/?tab={tab}").status_code, 200, tab)
        from .views_profil import akademik
        ak = akademik(self.t)
        self.assertEqual(ak["jami"], 4 * 6)  # 3-kurs: 4 ta yakunlangan semestr × 6 fan
        self.assertTrue(0 <= ak["gpa"] <= 4)
        self.assertEqual(Baho.baholash(95), ("A", 4.0))
        self.assertEqual(Baho.baholash(59), ("F", 0.0))

    def test_qr_va_tekshirish_sahifasi(self):
        r = self.client.get(f"/talabalar/{self.t.pk}/qr/")
        self.assertIn(b"<svg", r.content)
        self.assertTrue(self.client.get(f"/talabalar/{self.t.pk}/qr/?yukla=1").content.startswith(b"\x89PNG"))
        from django.core import signing
        self.client.logout()
        tok = signing.dumps(self.t.pk, salt="unibase.talaba-id")
        r = self.client.get(f"/tekshir/{tok}/")
        self.assertContains(r, self.t.talaba_id)
        self.assertNotContains(r, self.t.jshshir)  # shaxsiy ma'lumot ko'rsatilmaydi
        self.assertEqual(self.client.get("/tekshir/soxta-token/").status_code, 404)

    def test_hujjat_qarindosh_izoh(self):
        f = SimpleUploadedFile("pasport.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        self.client.post(f"/talabalar/{self.t.pk}/hujjat/", {"turi": "pasport", "fayl": f})
        h = TalabaHujjat.objects.get(talaba=self.t)
        self.assertEqual(self.client.get(f"/hujjat/{h.pk}/").status_code, 200)
        bad = SimpleUploadedFile("virus.exe", b"MZ", content_type="application/octet-stream")
        self.client.post(f"/talabalar/{self.t.pk}/hujjat/", {"turi": "boshqa", "fayl": bad})
        self.assertEqual(TalabaHujjat.objects.filter(talaba=self.t).count(), 1)
        n = Qarindosh.objects.filter(talaba=self.t).count()
        self.client.post(f"/talabalar/{self.t.pk}/qarindosh/", {"kim": "aka", "fish": "Test Aka", "telefon": "+998 90 111 22 33"})
        self.assertEqual(Qarindosh.objects.filter(talaba=self.t).count(), n + 1)
        self.client.post(f"/talabalar/{self.t.pk}/izoh/", {"matn": "Kurator bilan suhbat"})
        self.assertTrue(Izoh.objects.filter(talaba=self.t, muallif__username="admin").exists())

    def test_smart_reports(self):
        f = Fakultet.objects.get(kod="IT")
        r = self.client.get("/smart-reports/", {"fakultet": f.pk})
        self.assertEqual(r.context["jami"], Talaba.objects.filter(holati__in=KONTINGENT, guruh__yonalish__kafedra__fakultet=f).count())
        self.assertEqual(sum(x["n"] for x in r.context["page"].paginator.object_list), r.context["jami"])
        r = self.client.get("/smart-reports/", {"fakultet": f.pk, "eksport": "xlsx"})
        self.assertEqual(r.content[:2], b"PK")
        for tab in ("saqlangan", "avto", "shablon"):
            self.assertEqual(self.client.get(f"/smart-reports/?tab={tab}").status_code, 200)
        self.client.post("/smart-reports/reja/", {"turi": "status", "davr": "kunlik", "format": "xlsx", "nomi": "Test"})
        reja = RejaHisobot.objects.get(nomi="Test")
        reja.keyingi = timezone.now() - timedelta(minutes=1)
        reja.save()
        oldin = Hisobot.objects.count()
        call_command("hisobot_rejasi", stdout=open("/dev/null", "w"))
        self.assertGreater(Hisobot.objects.count(), oldin)
        reja.refresh_from_db()
        self.assertGreater(reja.keyingi, timezone.now())

    def test_xavfsizlik_va_ai_tahlil(self):
        r = self.client.get("/xavfsizlik/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["sog"]["foiz"], 100)
        r = self.client.get("/smart-data/?ai=1")
        self.assertTrue(r.context["ai"]["xulosalar"])
        self.assertEqual(self.client.get("/smart-data/?eksport=1").content[:2], b"PK")
        self.assertEqual(self.client.get("/malumotlar-bazasi/?tab=statistika").status_code, 200)

    def test_zaxiradan_tiklash(self):
        self.client.post(reverse("zaxira_yarat"))
        from .views_extra import _zaxiralar
        nom = _zaxiralar()[0].name
        Talaba.objects.filter(pk=self.t.pk).update(ism="OZGARGAN")
        self.client.post("/xavfsizlik/tiklash/", {"nom": nom, "tasdiq": "xato"})
        self.assertEqual(Talaba.objects.get(pk=self.t.pk).ism, "OZGARGAN")  # tasdiqsiz tiklanmaydi
        # To'liq tiklash (flush + loaddata) test tranzaksiyasi ichida bajarilmaydi — dev bazada qo'lda tekshirilgan.
