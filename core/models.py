"""
UniBase — Universitet talabalar kontingenti ma'lumotlar bazasi.

Sxema 3NF (uchinchi normal shakl) talablariga mos loyihalangan:
  * har bir jadvalda faqat bitta mavzuga oid atributlar saqlanadi;
  * hosila (hisoblanadigan) qiymatlar saqlanmaydi — masalan, talabaning
    fakulteti talaba -> guruh -> yo'nalish -> kafedra -> fakultet zanjiri
    orqali aniqlanadi;
  * takrorlanuvchi ma'lumotlar (viloyat, tuman, o'quv yili, xodim) alohida
    ma'lumotnoma jadvallariga ajratilgan.
"""
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator, RegexValidator
from django.db import models
from django.db.models import Q


# ---------------------------------------------------------------------------
# Ma'lumotnomalar
# ---------------------------------------------------------------------------
class OquvYili(models.Model):
    nomi = models.CharField("O'quv yili", max_length=9, unique=True,
                            validators=[RegexValidator(r"^\d{4}/\d{4}$", "Format: 2024/2025")])
    boshlanish = models.DateField("Boshlanish sanasi")
    tugash = models.DateField("Tugash sanasi")
    joriy = models.BooleanField("Joriy o'quv yili", default=False)

    class Meta:
        db_table = "oquv_yili"
        ordering = ["boshlanish"]
        verbose_name = "O'quv yili"
        verbose_name_plural = "O'quv yillari"
        constraints = [
            models.CheckConstraint(condition=Q(tugash__gt=models.F("boshlanish")), name="oquv_yili_sana_tartibi"),
            models.UniqueConstraint(fields=["joriy"], condition=Q(joriy=True), name="oquv_yili_bitta_joriy"),
        ]

    def __str__(self):
        return self.nomi


class Viloyat(models.Model):
    nomi = models.CharField("Nomi", max_length=60, unique=True)

    class Meta:
        db_table = "viloyat"
        ordering = ["nomi"]
        verbose_name = "Viloyat"
        verbose_name_plural = "Viloyatlar"

    def __str__(self):
        return self.nomi


class Tuman(models.Model):
    viloyat = models.ForeignKey(Viloyat, on_delete=models.PROTECT, related_name="tumanlar")
    nomi = models.CharField("Nomi", max_length=60)

    class Meta:
        db_table = "tuman"
        ordering = ["nomi"]
        verbose_name = "Tuman (shahar)"
        verbose_name_plural = "Tumanlar (shaharlar)"
        constraints = [models.UniqueConstraint(fields=["viloyat", "nomi"], name="tuman_unique")]

    def __str__(self):
        return f"{self.nomi} ({self.viloyat})"


class Holat(models.TextChoices):
    FAOL = "faol", "Faol"
    TOXTATILGAN = "toxtatilgan", "Vaqtincha to'xtatilgan"
    YOPILGAN = "yopilgan", "Yopilgan"


class Jins(models.TextChoices):
    ERKAK = "E", "Erkak"
    AYOL = "A", "Ayol"


# ---------------------------------------------------------------------------
# Tashkiliy tuzilma
# ---------------------------------------------------------------------------
class Xodim(models.Model):
    """Professor-o'qituvchilar (dekan va kafedra mudirlari ham shu jadvalda)."""

    class Unvon(models.TextChoices):
        PROF = "Prof.", "Professor"
        DOTS = "Dots.", "Dotsent"
        KATTA = "K.o'q.", "Katta o'qituvchi"
        ASS = "Ass.", "Assistent"

    familiya = models.CharField("Familiya", max_length=50)
    ism = models.CharField("Ism", max_length=50)
    otasining_ismi = models.CharField("Otasining ismi", max_length=50, blank=True)
    jins = models.CharField("Jins", max_length=1, choices=Jins.choices, default=Jins.ERKAK)
    unvon = models.CharField("Ilmiy unvon", max_length=8, choices=Unvon.choices, default=Unvon.KATTA)
    kafedra = models.ForeignKey("Kafedra", on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="xodimlar", verbose_name="Kafedra")
    telefon = models.CharField("Telefon", max_length=20, blank=True)
    email = models.EmailField("E-pochta", blank=True)

    class Meta:
        db_table = "xodim"
        ordering = ["familiya", "ism"]
        verbose_name = "Xodim"
        verbose_name_plural = "Professor-o'qituvchilar"

    def __str__(self):
        return f"{self.unvon} {self.familiya} {self.ism}"

    @property
    def qisqa(self):
        return f"{self.unvon} {self.familiya} {self.ism[:1]}."

    @property
    def toliq(self):
        return f"{self.unvon} {self.familiya} {self.ism}"

    @property
    def initsial(self):
        return (self.familiya[:1] + self.ism[:1]).upper()


class Fakultet(models.Model):
    class Ikonka(models.TextChoices):
        LAPTOP = "laptop", "Kompyuter"
        CHART = "chart", "Diagramma"
        GEAR = "gear", "Shesterna"
        BOOK = "book", "Kitob"
        FLASK = "flask", "Kolba"
        LEAF = "leaf", "Barg"
        BANK = "bank", "Bino"
        USERS = "users", "Odamlar"

    nomi = models.CharField("Fakultet nomi", max_length=120, unique=True)
    qisqa_nomi = models.CharField("Qisqa nomi", max_length=20, unique=True)
    kod = models.CharField("Kod", max_length=4, unique=True, help_text="Masalan: IT, IQ, FL")
    dekan = models.OneToOneField(Xodim, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="dekanlik", verbose_name="Dekan")
    telefon = models.CharField("Telefon", max_length=20, blank=True)
    email = models.EmailField("E-pochta", blank=True)
    ikonka = models.CharField("Ikonka", max_length=10, choices=Ikonka.choices, default=Ikonka.BANK)
    holat = models.CharField("Holat", max_length=12, choices=Holat.choices, default=Holat.FAOL)
    tashkil_etilgan = models.DateField("Tashkil etilgan sana", null=True, blank=True)

    class Meta:
        db_table = "fakultet"
        ordering = ["id"]
        verbose_name = "Fakultet"
        verbose_name_plural = "Fakultetlar"

    def __str__(self):
        return self.nomi


class Kafedra(models.Model):
    nomi = models.CharField("Kafedra nomi", max_length=150)
    fakultet = models.ForeignKey(Fakultet, on_delete=models.PROTECT, related_name="kafedralar",
                                 verbose_name="Fakultet")
    mudir = models.OneToOneField(Xodim, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="mudirlik", verbose_name="Kafedra mudiri")
    holat = models.CharField("Holat", max_length=12, choices=Holat.choices, default=Holat.FAOL)

    class Meta:
        db_table = "kafedra"
        ordering = ["fakultet_id", "id"]
        verbose_name = "Kafedra"
        verbose_name_plural = "Kafedralar"
        constraints = [models.UniqueConstraint(fields=["fakultet", "nomi"], name="kafedra_unique")]

    def __str__(self):
        return self.nomi


class Yonalish(models.Model):
    class Daraja(models.TextChoices):
        BAKALAVR = "bakalavr", "Bakalavr"
        MAGISTR = "magistratura", "Magistratura"

    kod = models.CharField("Yo'nalish kodi", max_length=12, unique=True)
    nomi = models.CharField("Yo'nalish nomi", max_length=150)
    kafedra = models.ForeignKey(Kafedra, on_delete=models.PROTECT, related_name="yonalishlar",
                                verbose_name="Bitiruvchi kafedra")
    daraja = models.CharField("Ta'lim darajasi", max_length=12, choices=Daraja.choices, default=Daraja.BAKALAVR)
    oqish_muddati = models.PositiveSmallIntegerField(
        "O'qish davomiyligi (yil)", default=4, validators=[MinValueValidator(1), MaxValueValidator(6)])
    grant_mavjud = models.BooleanField("Grant asosida qabul", default=True)
    kontrakt_mavjud = models.BooleanField("Kontrakt asosida qabul", default=True)
    qabul_ochiq = models.BooleanField("Qabul jarayoni faol", default=False)
    holat = models.CharField("Holat", max_length=12, choices=Holat.choices, default=Holat.FAOL)

    class Meta:
        db_table = "yonalish"
        ordering = ["id"]
        verbose_name = "Yo'nalish"
        verbose_name_plural = "Yo'nalishlar"
        constraints = [
            models.CheckConstraint(condition=Q(grant_mavjud=True) | Q(kontrakt_mavjud=True),
                                   name="yonalish_tolov_turi_mavjud"),
            models.CheckConstraint(condition=Q(oqish_muddati__gte=1) & Q(oqish_muddati__lte=6),
                                   name="yonalish_muddat_oraliq"),
        ]

    def __str__(self):
        return f"{self.kod} — {self.nomi}"


class Guruh(models.Model):
    class TalimShakli(models.TextChoices):
        KUNDUZGI = "kunduzgi", "Kunduzgi"
        SIRTQI = "sirtqi", "Sirtqi"
        KECHKI = "kechki", "Kechki"

    class Til(models.TextChoices):
        UZ = "uz", "O'zbek"
        RU = "ru", "Rus"
        EN = "en", "Ingliz"

    nomi = models.CharField("Guruh nomi", max_length=20, unique=True)
    yonalish = models.ForeignKey(Yonalish, on_delete=models.PROTECT, related_name="guruhlar",
                                 verbose_name="Yo'nalish")
    kurs = models.PositiveSmallIntegerField("Kurs", validators=[MinValueValidator(1), MaxValueValidator(6)])
    talim_shakli = models.CharField("Ta'lim shakli", max_length=10, choices=TalimShakli.choices,
                                    default=TalimShakli.KUNDUZGI)
    talim_tili = models.CharField("Ta'lim tili", max_length=2, choices=Til.choices, default=Til.UZ)
    kurator = models.ForeignKey(Xodim, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="kuratorlik", verbose_name="Kurator (tyutor)")
    qabul_yili = models.ForeignKey(OquvYili, on_delete=models.PROTECT, related_name="guruhlar",
                                   verbose_name="Qabul yili")

    class Meta:
        db_table = "guruh"
        ordering = ["nomi"]
        verbose_name = "Guruh"
        verbose_name_plural = "Guruhlar"
        constraints = [
            models.CheckConstraint(condition=Q(kurs__gte=1) & Q(kurs__lte=6), name="guruh_kurs_oraliq"),
        ]

    def __str__(self):
        return self.nomi


class Talaba(models.Model):
    class TolovTuri(models.TextChoices):
        GRANT = "grant", "Grant"
        KONTRAKT = "kontrakt", "Kontrakt"

    class Holati(models.TextChoices):
        FAOL = "faol", "Faol"
        TATILDA = "tatilda", "Ta'tilda"
        CHETLATILGAN = "chetlatilgan", "Chetlatilgan"
        BITIRGAN = "bitirgan", "Bitirgan"

    talaba_id = models.CharField("Talaba ID", max_length=12, unique=True,
                                 validators=[RegexValidator(r"^U\d{8}$", "Format: U24010001")])
    familiya = models.CharField("Familiya", max_length=50)
    ism = models.CharField("Ism", max_length=50)
    otasining_ismi = models.CharField("Otasining ismi", max_length=50, blank=True)
    jins = models.CharField("Jins", max_length=1, choices=Jins.choices)
    tugilgan_sana = models.DateField("Tug'ilgan sana")
    jshshir = models.CharField("JShShIR", max_length=14, unique=True,
                               validators=[RegexValidator(r"^\d{14}$", "JShShIR 14 ta raqamdan iborat")])
    pasport = models.CharField("Pasport seriya va raqami", max_length=9, unique=True,
                               validators=[RegexValidator(r"^[A-Z]{2}\d{7}$", "Format: AB1234567")])
    telefon = models.CharField("Telefon", max_length=20, blank=True)
    email = models.EmailField("E-pochta", blank=True)
    tuman = models.ForeignKey(Tuman, on_delete=models.PROTECT, related_name="talabalar",
                              verbose_name="Doimiy yashash joyi (tuman)")
    manzil = models.CharField("Manzil (ko'cha, uy)", max_length=200, blank=True)
    rasm = models.ImageField("Rasm", upload_to="talabalar/", blank=True)

    guruh = models.ForeignKey(Guruh, on_delete=models.PROTECT, related_name="talabalar", verbose_name="Guruh")
    tolov_turi = models.CharField("To'lov turi", max_length=10, choices=TolovTuri.choices)
    holati = models.CharField("Holati", max_length=14, choices=Holati.choices, default=Holati.FAOL)
    royxatga_olingan = models.DateField("Ro'yxatga olingan sana")

    class Meta:
        db_table = "talaba"
        ordering = ["familiya", "ism"]
        verbose_name = "Talaba"
        verbose_name_plural = "Talabalar"
        indexes = [
            models.Index(fields=["holati"]),
            models.Index(fields=["tolov_turi"]),
            models.Index(fields=["familiya", "ism"]),
            models.Index(fields=["-royxatga_olingan"]),
        ]

    def __str__(self):
        return self.fish

    @property
    def fish(self):
        return f"{self.familiya} {self.ism} {self.otasining_ismi}".strip()

    @property
    def initsial(self):
        return (self.familiya[:1] + self.ism[:1]).upper()


class TalabaKirish(models.Model):
    """Bitta kirish akkaunti faqat bitta talaba yozuviga tegishli."""
    foydalanuvchi = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="talaba_kirish",
        verbose_name="Kirish akkaunti",
    )
    talaba = models.OneToOneField(Talaba, on_delete=models.CASCADE, related_name="kirish_akkaunti")

    class Meta:
        verbose_name = "Talaba kirish akkaunti"
        verbose_name_plural = "Talaba kirish akkauntlari"


# ---------------------------------------------------------------------------
# Kontingent harakati (buyruqlar)
# ---------------------------------------------------------------------------
class Buyruq(models.Model):
    class Turi(models.TextChoices):
        QABUL = "qabul", "Qabul qilish"
        KURS = "kurs", "Kursdan kursga o'tkazish"
        GURUH = "guruh", "Guruhni o'zgartirish"
        OTKAZISH = "otkazish", "Boshqa yo'nalishga o'tkazish"
        TOLOV = "tolov", "To'lov turini o'zgartirish"
        TATIL = "tatil", "Akademik ta'til"
        TIKLASH = "tiklash", "Tiklash"
        CHETLATISH = "chetlatish", "Chetlatish"
        BITIRISH = "bitirish", "Bitirish"

    raqam = models.CharField("Buyruq raqami", max_length=20, unique=True)
    sana = models.DateField("Buyruq sanasi")
    turi = models.CharField("Buyruq turi", max_length=12, choices=Turi.choices)
    oquv_yili = models.ForeignKey(OquvYili, on_delete=models.PROTECT, related_name="buyruqlar",
                                  verbose_name="O'quv yili")
    izoh = models.TextField("Izoh", blank=True)

    class Meta:
        db_table = "buyruq"
        ordering = ["-sana", "-id"]
        verbose_name = "Buyruq"
        verbose_name_plural = "Buyruqlar"

    def __str__(self):
        return f"№{self.raqam} ({self.sana:%d.%m.%Y})"


class TalabaHarakati(models.Model):
    """Talabaning holati/guruhi/to'lov turi o'zgarishlari tarixi (audit jurnali)."""
    talaba = models.ForeignKey(Talaba, on_delete=models.CASCADE, related_name="harakatlar")
    buyruq = models.ForeignKey(Buyruq, on_delete=models.PROTECT, related_name="harakatlar")
    eski_guruh = models.ForeignKey(Guruh, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    yangi_guruh = models.ForeignKey(Guruh, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    eski_holat = models.CharField(max_length=14, choices=Talaba.Holati.choices, blank=True)
    yangi_holat = models.CharField(max_length=14, choices=Talaba.Holati.choices, blank=True)
    eski_tolov = models.CharField(max_length=10, choices=Talaba.TolovTuri.choices, blank=True)
    yangi_tolov = models.CharField(max_length=10, choices=Talaba.TolovTuri.choices, blank=True)
    yaratilgan = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "talaba_harakati"
        ordering = ["-yaratilgan", "-id"]
        verbose_name = "Talaba harakati"
        verbose_name_plural = "Kontingent harakati"
        constraints = [models.UniqueConstraint(fields=["talaba", "buyruq"], name="harakat_unique")]

    def __str__(self):
        return f"{self.talaba} — {self.buyruq.get_turi_display()}"


class KontingentArxivi(models.Model):
    """O'quv yili yakunidagi kontingent holati (tarixiy hisobotlar uchun).

    Joriy ko'rsatkichlar har doim jonli hisoblanadi; o'tgan yillar uchun esa
    yil yakunida olingan 'surat' (snapshot) saqlanadi.
    """
    oquv_yili = models.ForeignKey(OquvYili, on_delete=models.CASCADE, related_name="arxiv")
    fakultet = models.ForeignKey(Fakultet, on_delete=models.CASCADE, related_name="arxiv")
    talabalar_soni = models.PositiveIntegerField(default=0)
    grant_soni = models.PositiveIntegerField(default=0)
    yonalishlar_soni = models.PositiveIntegerField(default=0)
    sirtqi_soni = models.PositiveIntegerField(default=0)
    kechki_soni = models.PositiveIntegerField(default=0)
    qabul_soni = models.PositiveIntegerField("Yil davomida qabul", default=0)
    bitirgan_soni = models.PositiveIntegerField("Bitirganlar", default=0)
    tatil_soni = models.PositiveIntegerField("Akademik ta'tilga chiqqanlar", default=0)
    kochirilgan_soni = models.PositiveIntegerField("Ko'chirilganlar", default=0)
    chetlatilgan_soni = models.PositiveIntegerField("Chetlashtirilganlar", default=0)

    class Meta:
        db_table = "kontingent_arxivi"
        verbose_name = "Kontingent arxivi"
        verbose_name_plural = "Kontingent arxivi"
        constraints = [models.UniqueConstraint(fields=["oquv_yili", "fakultet"], name="arxiv_unique")]


# ---------------------------------------------------------------------------
# O'quv jarayoni: fanlar, dars jadvali, davomat
# ---------------------------------------------------------------------------
class Fan(models.Model):
    nomi = models.CharField("Fan nomi", max_length=120)
    kafedra = models.ForeignKey(Kafedra, on_delete=models.PROTECT, related_name="fanlar")
    kredit = models.PositiveSmallIntegerField("Kredit", default=4)

    class Meta:
        db_table = "fan"
        ordering = ["nomi"]
        verbose_name = "Fan"
        verbose_name_plural = "Fanlar"
        constraints = [models.UniqueConstraint(fields=["kafedra", "nomi"], name="fan_unique")]

    def __str__(self):
        return self.nomi


class DarsJadvali(models.Model):
    class Kun(models.IntegerChoices):
        DU = 1, "Du"
        SE = 2, "Se"
        CH = 3, "Ch"
        PA = 4, "Pa"
        JU = 5, "Ju"
        SH = 6, "Sh"

    PARA_VAQTI = {1: "08:30 – 10:00", 2: "10:15 – 11:45", 3: "13:00 – 14:30", 4: "14:45 – 16:15"}

    guruh = models.ForeignKey(Guruh, on_delete=models.CASCADE, related_name="jadval")
    hafta_kuni = models.PositiveSmallIntegerField("Hafta kuni", choices=Kun.choices)
    para = models.PositiveSmallIntegerField("Para", validators=[MinValueValidator(1), MaxValueValidator(4)])
    fan = models.ForeignKey(Fan, on_delete=models.PROTECT, related_name="darslar")
    oqituvchi = models.ForeignKey(Xodim, on_delete=models.SET_NULL, null=True, blank=True, related_name="darslar")
    xona = models.CharField("Xona", max_length=10, blank=True)

    class Meta:
        db_table = "dars_jadvali"
        ordering = ["guruh", "hafta_kuni", "para"]
        verbose_name = "Dars jadvali"
        verbose_name_plural = "Dars jadvali"
        constraints = [
            models.UniqueConstraint(fields=["guruh", "hafta_kuni", "para"], name="jadval_guruh_vaqt_unique"),
            models.CheckConstraint(condition=Q(para__gte=1) & Q(para__lte=4), name="jadval_para_oraliq"),
        ]

    def __str__(self):
        return f"{self.guruh} {self.get_hafta_kuni_display()} {self.para}-para: {self.fan}"


class Davomat(models.Model):
    """Faqat darsga qatnashmaganlik qayd etiladi; qatnashish — yozuv yo'qligi (ortiqcha ma'lumot saqlanmaydi)."""
    talaba = models.ForeignKey(Talaba, on_delete=models.CASCADE, related_name="qoldirgan_darslar")
    dars = models.ForeignKey(DarsJadvali, on_delete=models.CASCADE, related_name="davomat")
    sana = models.DateField("Dars sanasi")
    sababli = models.BooleanField("Sababli", default=False)

    class Meta:
        db_table = "davomat"
        verbose_name = "Davomat (qoldirilgan dars)"
        verbose_name_plural = "Davomat"
        constraints = [models.UniqueConstraint(fields=["talaba", "dars", "sana"], name="davomat_unique")]
        indexes = [models.Index(fields=["sana"])]


# ---------------------------------------------------------------------------
# Hisobotlar va tizim sozlamalari
# ---------------------------------------------------------------------------
class Hisobot(models.Model):
    class Turi(models.TextChoices):
        KONTINGENT = "kontingent", "Kontingent hisoboti"
        FAKULTET = "fakultet", "Fakultetlar kesimida talabalar soni"
        STATUS = "status", "Statuslar bo'yicha talabalar"
        GURUH = "guruh", "Guruhlar ro'yxati va to'ldirilishi"
        TALABA = "talaba", "Talabalar ro'yxati"
        HARAKAT = "harakat", "Kontingent harakati"
        DAVOMAT = "davomat", "Guruhlar bo'yicha davomat"
        HUDUD = "hudud", "Hududlar bo'yicha talabalar"

    class Format(models.TextChoices):
        PDF = "pdf", "PDF"
        XLSX = "xlsx", "Excel"

    nomi = models.CharField("Hisobot nomi", max_length=200)
    turi = models.CharField("Hisobot turi", max_length=12, choices=Turi.choices)
    format = models.CharField("Format", max_length=4, choices=Format.choices)
    parametrlar = models.JSONField("Parametrlar", default=dict, blank=True)
    fayl = models.FileField("Fayl", upload_to="hisobotlar/")
    muallif = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, related_name="hisobotlar")
    yaratilgan = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "hisobot"
        ordering = ["-yaratilgan"]
        verbose_name = "Hisobot"
        verbose_name_plural = "Yaratilgan hisobotlar"

    def __str__(self):
        return self.nomi


class TizimSozlamalari(models.Model):
    """Yagona yozuvli (singleton) jadval: pk har doim 1."""
    tizim_nomi = models.CharField("Tizim nomi", max_length=60, default="UniBase")
    vaqt_zonasi = models.CharField("Vaqt zonasi", max_length=40, default="Asia/Tashkent")
    kuchli_parol = models.BooleanField("Parol siyosati (kuchli parol)", default=True)
    sessiya_daqiqa = models.PositiveSmallIntegerField("Sessiya muddati (daqiqa)", default=30)
    sessiya_cheklov = models.BooleanField("Sessiya muddatini cheklash", default=True)
    ip_cheklov = models.BooleanField("IP bo'yicha cheklov", default=False)
    ruxsat_ip = models.TextField("Ruxsat etilgan IP manzillar", blank=True,
                                 help_text="Har bir qatorda bitta IP, masalan 127.0.0.1")
    tizim_xabarlari = models.BooleanField("Tizim xabarlari (qo'ng'iroqcha)", default=True)
    zaxira_xabari = models.BooleanField("Zaxira nusxa haqida xabar", default=True)
    qorongi_rejim = models.BooleanField("Qorong'i rejim (standart)", default=False)

    class Meta:
        db_table = "tizim_sozlamalari"
        verbose_name = "Tizim sozlamalari"
        verbose_name_plural = "Tizim sozlamalari"
        constraints = [models.CheckConstraint(condition=Q(id=1), name="sozlamalar_yagona")]

    def save(self, *a, **kw):
        self.pk = 1
        super().save(*a, **kw)

    @classmethod
    def ol(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


# ---------------------------------------------------------------------------
# 2.0: Smart Data Control, UniBase AI tarixi, audit jurnali
# ---------------------------------------------------------------------------
class MalumotMuammo(models.Model):
    """Ma'lumotlar sifati tekshiruvida aniqlangan muammo (talaba yozuvi bo'yicha)."""

    class Turi(models.TextChoices):
        DUBLIKAT = "dublikat", "Dublikat"
        TOLDIRILMAGAN = "toldirilmagan", "To'ldirilmagan"
        BOGLANISH = "boglanish", "Bog'lanish xatosi"
        FORMAT = "format", "Format xatosi"

    class Holat(models.TextChoices):
        YANGI = "yangi", "Yangi"
        KORILMOQDA = "korilmoqda", "Ko'rib chiqilmoqda"
        TASDIQLANGAN = "tasdiqlangan", "Tasdiqlangan (xato emas)"

    talaba = models.ForeignKey(Talaba, on_delete=models.CASCADE, related_name="muammolar")
    turi = models.CharField(max_length=14, choices=Turi.choices)
    kod = models.CharField("Tekshiruv kodi", max_length=40)
    tavsif = models.CharField(max_length=200)
    holat = models.CharField(max_length=12, choices=Holat.choices, default=Holat.YANGI)
    aniqlangan = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "malumot_muammo"
        ordering = ["-aniqlangan", "id"]
        verbose_name = "Ma'lumot muammosi"
        verbose_name_plural = "Ma'lumot muammolari"
        constraints = [models.UniqueConstraint(fields=["talaba", "kod"], name="muammo_unique")]


class SifatTekshiruvi(models.Model):
    """Har bir tekshiruv natijasi (sifat dinamikasi uchun)."""
    vaqt = models.DateTimeField(db_index=True)
    jami = models.PositiveIntegerField()
    muammoli = models.PositiveIntegerField()
    dublikat = models.PositiveIntegerField(default=0)
    toldirilmagan = models.PositiveIntegerField(default=0)
    boglanish = models.PositiveIntegerField(default=0)
    format = models.PositiveIntegerField(default=0)
    davomiylik_ms = models.PositiveIntegerField(default=0)
    bajardi = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "sifat_tekshiruvi"
        ordering = ["-vaqt"]
        verbose_name = "Sifat tekshiruvi"
        verbose_name_plural = "Sifat tekshiruvlari"

    @property
    def sifat(self):
        return (self.jami - self.muammoli) * 100 / self.jami if self.jami else 100


class AiSorov(models.Model):
    foydalanuvchi = models.ForeignKey("auth.User", on_delete=models.CASCADE, related_name="ai_sorovlar")
    savol = models.CharField(max_length=500)
    javob = models.JSONField(default=dict)
    baho = models.SmallIntegerField("Baho (+1 / -1)", null=True, blank=True)
    saqlangan = models.BooleanField(default=False)
    vaqt = models.DateTimeField(auto_now_add=True)
    davomiylik_ms = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "ai_sorov"
        ordering = ["-vaqt"]
        verbose_name = "AI so'rovi"
        verbose_name_plural = "AI so'rovlari"


class AuditLog(models.Model):
    class Amal(models.TextChoices):
        YARATISH = "yaratish", "Yaratildi"
        OZGARTIRISH = "ozgartirish", "O'zgartirildi"
        OCHIRISH = "ochirish", "O'chirildi"
        KIRISH = "kirish", "Tizimga kirdi"
        CHIQISH = "chiqish", "Tizimdan chiqdi"
        XATO_KIRISH = "xato_kirish", "Muvaffaqiyatsiz kirish"
        IMPORT = "import", "Import"
        EKSPORT = "eksport", "Eksport / hisobot"
        ZAXIRA = "zaxira", "Zaxira nusxa"
        SQL = "sql", "SQL so'rov"

    vaqt = models.DateTimeField(auto_now_add=True, db_index=True)
    foydalanuvchi = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True)
    login = models.CharField(max_length=150, blank=True)
    amal = models.CharField(max_length=12, choices=Amal.choices)
    obyekt_turi = models.CharField(max_length=60, blank=True)
    obyekt_id = models.CharField(max_length=40, blank=True)
    obyekt = models.CharField(max_length=200, blank=True)
    ozgarishlar = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    qurilma = models.CharField("Qurilma", max_length=12, blank=True)

    class Meta:
        db_table = "audit_log"
        ordering = ["-vaqt", "-id"]
        verbose_name = "Audit yozuvi"
        verbose_name_plural = "Audit jurnali"
        indexes = [models.Index(fields=["amal", "-vaqt"])]


# ---------------------------------------------------------------------------
# Talabaning raqamli profili: baholar, hujjatlar, qarindoshlar, izohlar
# ---------------------------------------------------------------------------
class Baho(models.Model):
    """Yakuniy baho (100 ballik). Harf baho va GPA ball hisoblanadi (saqlanmaydi)."""
    SHKALA = [(90, "A", 4.0), (85, "B+", 3.5), (80, "B", 3.0), (75, "C+", 2.5), (70, "C", 2.0), (60, "D", 1.0), (0, "F", 0.0)]

    talaba = models.ForeignKey(Talaba, on_delete=models.CASCADE, related_name="baholar")
    fan = models.ForeignKey(Fan, on_delete=models.PROTECT, related_name="baholar")
    semestr = models.PositiveSmallIntegerField("Semestr", validators=[MinValueValidator(1), MaxValueValidator(12)])
    ball = models.PositiveSmallIntegerField("Ball", validators=[MaxValueValidator(100)])
    sana = models.DateField("Topshirilgan sana")

    class Meta:
        db_table = "baho"
        ordering = ["semestr", "fan__nomi"]
        verbose_name = "Baho"
        verbose_name_plural = "Baholar"
        constraints = [
            models.UniqueConstraint(fields=["talaba", "fan", "semestr"], name="baho_unique"),
            models.CheckConstraint(condition=Q(ball__lte=100), name="baho_ball_oraliq"),
        ]

    @classmethod
    def baholash(cls, ball):
        for chegara, harf, gpa in cls.SHKALA:
            if ball >= chegara:
                return harf, gpa
        return "F", 0.0

    @property
    def harf(self):
        return self.baholash(self.ball)[0]

    @property
    def gpa(self):
        return self.baholash(self.ball)[1]

    @property
    def topshirildi(self):
        return self.ball >= 60


class TalabaHujjat(models.Model):
    class Turi(models.TextChoices):
        SHARTNOMA = "shartnoma", "Talaba shartnomasi"
        PASPORT = "pasport", "Pasport nusxasi"
        DIPLOM = "diplom", "Diplom / attestat"
        RASM = "rasm", "Rasm (3x4)"
        BOSHQA = "boshqa", "Boshqa hujjat"

    talaba = models.ForeignKey(Talaba, on_delete=models.CASCADE, related_name="hujjatlar")
    turi = models.CharField("Hujjat turi", max_length=10, choices=Turi.choices)
    nomi = models.CharField("Nomi", max_length=150)
    fayl = models.FileField("Fayl", upload_to="hujjatlar/%Y/")
    yuklagan = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True)
    yuklangan = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "talaba_hujjat"
        ordering = ["-yuklangan"]
        verbose_name = "Talaba hujjati"
        verbose_name_plural = "Talaba hujjatlari"


class Qarindosh(models.Model):
    class Kim(models.TextChoices):
        OTA = "ota", "Otasi"
        ONA = "ona", "Onasi"
        AKA = "aka", "Aka / uka"
        OPA = "opa", "Opa / singil"
        VASIY = "vasiy", "Vasiy"

    talaba = models.ForeignKey(Talaba, on_delete=models.CASCADE, related_name="qarindoshlar")
    kim = models.CharField("Qarindoshligi", max_length=6, choices=Kim.choices)
    fish = models.CharField("F.I.Sh.", max_length=150)
    telefon = models.CharField("Telefon", max_length=20, blank=True)
    ish_joyi = models.CharField("Ish joyi", max_length=150, blank=True)

    class Meta:
        db_table = "qarindosh"
        verbose_name = "Qarindosh"
        verbose_name_plural = "Qarindoshlar"


class Izoh(models.Model):
    talaba = models.ForeignKey(Talaba, on_delete=models.CASCADE, related_name="izohlar")
    muallif = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True)
    matn = models.TextField("Izoh")
    vaqt = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "izoh"
        ordering = ["-vaqt"]
        verbose_name = "Izoh"
        verbose_name_plural = "Izohlar"


class RejaHisobot(models.Model):
    """Avtomatik (rejalashtirilgan) hisobot: `python manage.py hisobot_rejasi` buyrug'i bajaradi."""

    class Davr(models.TextChoices):
        KUNLIK = "kunlik", "Har kuni"
        HAFTALIK = "haftalik", "Har hafta"
        OYLIK = "oylik", "Har oy"

    nomi = models.CharField("Nomi", max_length=150)
    turi = models.CharField("Hisobot turi", max_length=12, choices=Hisobot.Turi.choices)
    format = models.CharField("Format", max_length=4, choices=Hisobot.Format.choices, default="pdf")
    davr = models.CharField("Davriylik", max_length=8, choices=Davr.choices, default=Davr.HAFTALIK)
    parametrlar = models.JSONField(default=dict, blank=True)
    keyingi = models.DateTimeField("Keyingi bajarilish")
    oxirgi = models.DateTimeField("Oxirgi bajarilgan", null=True, blank=True)
    faol = models.BooleanField("Faol", default=True)
    muallif = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True)

    class Meta:
        db_table = "reja_hisobot"
        ordering = ["keyingi"]
        verbose_name = "Avtomatik hisobot"
        verbose_name_plural = "Avtomatik hisobotlar"
