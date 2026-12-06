from ipaddress import ip_address

from django import forms

from .models import Buyruq, Fakultet, Guruh, Kafedra, Talaba, Yonalish, Xodim


class StyledMixin:
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for f in self.fields.values():
            w = f.widget
            if isinstance(w, (forms.CheckboxInput, forms.ClearableFileInput)):
                continue
            if isinstance(w, forms.Select):
                continue
            w.attrs.setdefault("class", "input")


class TalabaForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Talaba
        fields = ["familiya", "ism", "otasining_ismi", "jins", "tugilgan_sana", "jshshir", "pasport",
                  "telefon", "email", "tuman", "manzil", "guruh", "tolov_turi", "holati",
                  "royxatga_olingan", "talaba_id", "rasm"]
        widgets = {
            "tugilgan_sana": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "royxatga_olingan": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["guruh"].queryset = Guruh.objects.select_related("yonalish")
        self.fields["tuman"].queryset = self.fields["tuman"].queryset.select_related("viloyat")
        self.fields["talaba_id"].required = False
        self.fields["talaba_id"].help_text = "Bo'sh qoldirilsa avtomatik yaratiladi"

    def clean(self):
        data = super().clean()
        guruh, tolov = data.get("guruh"), data.get("tolov_turi")
        if guruh and tolov:
            y = guruh.yonalish
            if tolov == Talaba.TolovTuri.GRANT and not y.grant_mavjud:
                self.add_error("tolov_turi", "Bu yo'nalishda grant asosida o'qish mavjud emas.")
            if tolov == Talaba.TolovTuri.KONTRAKT and not y.kontrakt_mavjud:
                self.add_error("tolov_turi", "Bu yo'nalishda kontrakt asosida o'qish mavjud emas.")
        return data


class FakultetForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Fakultet
        fields = ["nomi", "qisqa_nomi", "kod", "dekan", "telefon", "email", "ikonka", "holat", "tashkil_etilgan"]
        widgets = {"tashkil_etilgan": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}


class KafedraForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Kafedra
        fields = ["nomi", "fakultet", "mudir", "holat"]


class YonalishForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Yonalish
        fields = ["kod", "nomi", "kafedra", "daraja", "oqish_muddati", "grant_mavjud", "kontrakt_mavjud",
                  "qabul_ochiq", "holat"]

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["kafedra"].queryset = Kafedra.objects.select_related("fakultet")
        self.fields["kafedra"].label_from_instance = lambda k: f"{k.nomi} ({k.fakultet.qisqa_nomi})"


class GuruhForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Guruh
        fields = ["nomi", "yonalish", "kurs", "talim_shakli", "talim_tili", "kurator", "qabul_yili"]


class XodimForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Xodim
        fields = "__all__"


class HarakatForm(StyledMixin, forms.Form):
    """Kontingent harakati: buyruq asosida talabaning holatini o'zgartirish."""
    turi = forms.ChoiceField(label="Buyruq turi", choices=[c for c in Buyruq.Turi.choices if c[0] != "qabul"])
    raqam = forms.CharField(label="Buyruq raqami", max_length=20)
    sana = forms.DateField(label="Buyruq sanasi", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    talabalar = forms.ModelMultipleChoiceField(
        label="Talabalar", queryset=Talaba.objects.select_related("guruh"),
        widget=forms.SelectMultiple(attrs={"size": 8, "class": "input", "style": "height:auto;padding:6px"}))
    yangi_guruh = forms.ModelChoiceField(label="Yangi guruh", queryset=Guruh.objects.all(), required=False,
                                         help_text="Guruh / kurs / yo'nalish o'zgarganda")
    yangi_tolov = forms.ChoiceField(label="Yangi to'lov turi", required=False,
                                    choices=[("", "— o'zgarmaydi —")] + list(Talaba.TolovTuri.choices))
    izoh = forms.CharField(label="Izoh (asos)", required=False, widget=forms.Textarea)

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["talabalar"].label_from_instance = lambda t: f"{t.talaba_id} — {t.fish} ({t.guruh.nomi}, {t.get_holati_display()})"
        self.fields["yangi_guruh"].queryset = Guruh.objects.select_related("yonalish")
        self.fields["yangi_guruh"].label_from_instance = lambda g: f"{g.nomi} — {g.yonalish.nomi}, {g.kurs}-kurs"

    def clean_raqam(self):
        r = self.cleaned_data["raqam"]
        if Buyruq.objects.filter(raqam=r).exists():
            raise forms.ValidationError("Bunday raqamli buyruq allaqachon mavjud.")
        return r

    def clean(self):
        d = super().clean()
        t = d.get("turi")
        if t in ("kurs", "guruh", "otkazish") and not d.get("yangi_guruh"):
            self.add_error("yangi_guruh", "Ushbu buyruq turi uchun yangi guruhni tanlang.")
        if t == "tolov" and not d.get("yangi_tolov"):
            self.add_error("yangi_tolov", "Yangi to'lov turini tanlang.")
        return d


# ---------------------------------------------------------------------------
# Admin: foydalanuvchilar va tizim sozlamalari
# ---------------------------------------------------------------------------
import re  # noqa: E402

from django.contrib.auth.models import Group, User  # noqa: E402

from .models import TalabaKirish, TizimSozlamalari  # noqa: E402
from .roles import TALABA  # noqa: E402
from django.db import transaction  # noqa: E402


class FoydalanuvchiForm(StyledMixin, forms.ModelForm):
    rol = forms.ModelChoiceField(label="Rol", queryset=Group.objects.order_by("id"))
    talaba_kodi = forms.CharField(
        label="Talaba ID", max_length=12, required=False,
        help_text="Faqat Talaba roli uchun. Talabalar bo‘limidagi ID ni kiriting (masalan, U24010001).",
    )
    parol = forms.CharField(label="Parol", required=False, widget=forms.PasswordInput(render_value=False),
                            help_text="Tahrirlashda bo'sh qoldirilsa, parol o'zgarmaydi")

    class Meta:
        model = User
        fields = ["username", "last_name", "first_name", "email", "is_active"]
        labels = {"username": "Login", "last_name": "Familiya", "first_name": "Ism", "email": "E-pochta",
                  "is_active": "Faol"}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["username"].help_text = ""
        if self.instance.pk:
            self.fields["rol"].initial = self.instance.groups.first()
            link = TalabaKirish.objects.select_related("talaba").filter(foydalanuvchi=self.instance).first()
            if link or self.instance.groups.filter(name=TALABA).exists():
                self.fields["rol"].disabled = True
                self.fields["rol"].initial = Group.objects.get(name=TALABA)
            if link:
                self.fields["talaba_kodi"].initial = link.talaba.talaba_id
                self.fields["talaba_kodi"].disabled = True
            elif not self.fields["rol"].disabled:
                self.fields["rol"].queryset = self.fields["rol"].queryset.exclude(name=TALABA)
        else:
            self.fields["parol"].required = True

    def clean_parol(self):
        p = self.cleaned_data.get("parol")
        if p and TizimSozlamalari.ol().kuchli_parol:
            if len(p) < 8 or not re.search(r"\d", p) or not re.search(r"[a-z]", p) or not re.search(r"[A-Z]", p):
                raise forms.ValidationError("Kuchli parol talab qilinadi: kamida 8 belgi, katta va kichik harf hamda raqam.")
        return p

    def clean(self):
        d = super().clean()
        rol = d.get("rol")
        kod = (d.get("talaba_kodi") or "").strip().upper()
        if not rol:
            return d
        if rol.name != TALABA:
            if kod:
                self.add_error("talaba_kodi", "Talaba ID faqat Talaba roli uchun kiritiladi.")
            return d
        talaba = Talaba.objects.filter(talaba_id=kod).first()
        if not talaba:
            self.add_error("talaba_kodi", "Mavjud talabaning ID raqamini kiriting.")
        elif TalabaKirish.objects.filter(talaba=talaba).exclude(foydalanuvchi_id=self.instance.pk).exists():
            self.add_error("talaba_kodi", "Bu talabaga kirish akkaunti allaqachon biriktirilgan.")
        else:
            d["talaba"] = talaba
        return d

    @transaction.atomic
    def save(self, commit=True):
        u = super().save(commit=False)
        if self.cleaned_data.get("parol"):
            u.set_password(self.cleaned_data["parol"])
        rol = self.cleaned_data["rol"]
        u.is_staff = rol.name == "Administrator"
        u.save()
        u.groups.set([rol])
        if rol.name == TALABA:
            TalabaKirish.objects.get_or_create(foydalanuvchi=u, defaults={"talaba": self.cleaned_data["talaba"]})
        return u


class SozlamalarForm(forms.ModelForm):
    VAQT_ZONALARI = [("Asia/Tashkent", "UTC +5 (Toshkent)"), ("Asia/Samarkand", "UTC +5 (Samarqand)"),
                     ("Asia/Almaty", "UTC +5 (Olmaota)"), ("Europe/Moscow", "UTC +3 (Moskva)"), ("UTC", "UTC +0")]
    vaqt_zonasi = forms.ChoiceField(label="Tizim zonasi (vaqt)", choices=VAQT_ZONALARI)
    sessiya_daqiqa = forms.IntegerField(label="Sessiya muddati", min_value=5, max_value=600)

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("ip_cheklov"):
            return cleaned

        addresses = [line.strip() for line in cleaned.get("ruxsat_ip", "").splitlines() if line.strip()]
        if not addresses:
            self.add_error("ruxsat_ip", "IP cheklovi uchun kamida bitta IP manzil kiriting.")
            return cleaned

        try:
            normalized = [str(ip_address(address)) for address in addresses]
        except ValueError:
            self.add_error("ruxsat_ip", "Har qatorga bitta yaroqli IPv4 yoki IPv6 manzil kiriting.")
            return cleaned
        cleaned["ruxsat_ip"] = "\n".join(dict.fromkeys(normalized))
        return cleaned


    class Meta:
        model = TizimSozlamalari
        fields = ["tizim_nomi", "vaqt_zonasi", "kuchli_parol", "sessiya_cheklov", "sessiya_daqiqa", "ip_cheklov",
                  "ruxsat_ip", "tizim_xabarlari", "zaxira_xabari", "qorongi_rejim"]


# ---------------------------------------------------------------------------
# Kirish: ketma-ket xato urinishlardan himoya (brute-force)
# ---------------------------------------------------------------------------
from datetime import timedelta  # noqa: E402

from django.contrib.auth.forms import AuthenticationForm  # noqa: E402
from django.utils import timezone  # noqa: E402

BLOK_URINISH, BLOK_DAQIQA = 5, 15


class KirishForm(AuthenticationForm):
    def clean(self):
        from .models import AuditLog
        login = (self.data.get("username") or "").strip()
        xato = AuditLog.objects.filter(amal="xato_kirish", login=login,
                                       vaqt__gte=timezone.now() - timedelta(minutes=BLOK_DAQIQA)).count()
        if login and xato >= BLOK_URINISH:
            raise forms.ValidationError(
                f"Ketma-ket {BLOK_URINISH} marta noto'g'ri parol kiritildi. Hisob {BLOK_DAQIQA} daqiqaga bloklandi.",
                code="bloklangan")
        return super().clean()
