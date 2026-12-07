from django.contrib import admin

from .models import (Buyruq, Fakultet, Guruh, Kafedra, KontingentArxivi, OquvYili, Talaba, TalabaHarakati,
                     Tuman, Viloyat, Xodim, Yonalish)


@admin.register(OquvYili)
class OquvYiliAdmin(admin.ModelAdmin):
    list_display = ("nomi", "boshlanish", "tugash", "joriy")


@admin.register(Viloyat)
class ViloyatAdmin(admin.ModelAdmin):
    search_fields = ("nomi",)


@admin.register(Tuman)
class TumanAdmin(admin.ModelAdmin):
    list_display = ("nomi", "viloyat")
    list_filter = ("viloyat",)
    search_fields = ("nomi",)


@admin.register(Xodim)
class XodimAdmin(admin.ModelAdmin):
    list_display = ("familiya", "ism", "otasining_ismi", "unvon", "kafedra", "telefon")
    list_filter = ("unvon", "kafedra__fakultet")
    search_fields = ("familiya", "ism")


@admin.register(Fakultet)
class FakultetAdmin(admin.ModelAdmin):
    list_display = ("nomi", "kod", "dekan", "telefon", "email", "holat")


@admin.register(Kafedra)
class KafedraAdmin(admin.ModelAdmin):
    list_display = ("nomi", "fakultet", "mudir", "holat")
    list_filter = ("fakultet", "holat")
    search_fields = ("nomi",)


@admin.register(Yonalish)
class YonalishAdmin(admin.ModelAdmin):
    list_display = ("kod", "nomi", "kafedra", "daraja", "oqish_muddati", "grant_mavjud", "kontrakt_mavjud", "qabul_ochiq")
    list_filter = ("daraja", "kafedra__fakultet", "qabul_ochiq")
    search_fields = ("kod", "nomi")


@admin.register(Guruh)
class GuruhAdmin(admin.ModelAdmin):
    list_display = ("nomi", "yonalish", "kurs", "talim_shakli", "talim_tili", "kurator")
    list_filter = ("kurs", "talim_shakli", "yonalish__kafedra__fakultet")
    search_fields = ("nomi",)
    autocomplete_fields = ("yonalish",)


@admin.register(Talaba)
class TalabaAdmin(admin.ModelAdmin):
    list_display = ("talaba_id", "familiya", "ism", "guruh", "tolov_turi", "holati")
    list_filter = ("holati", "tolov_turi", "guruh__kurs", "guruh__yonalish__kafedra__fakultet")
    search_fields = ("talaba_id", "familiya", "ism", "jshshir")
    autocomplete_fields = ("guruh", "tuman", "akkaunt")
    list_per_page = 50


class HarakatInline(admin.TabularInline):
    model = TalabaHarakati
    extra = 0
    autocomplete_fields = ("talaba",)
    raw_id_fields = ("eski_guruh", "yangi_guruh")


@admin.register(Buyruq)
class BuyruqAdmin(admin.ModelAdmin):
    list_display = ("raqam", "sana", "turi", "oquv_yili")
    list_filter = ("turi", "oquv_yili")
    search_fields = ("raqam",)
    inlines = [HarakatInline]


@admin.register(KontingentArxivi)
class KontingentArxiviAdmin(admin.ModelAdmin):
    list_display = ("oquv_yili", "fakultet", "talabalar_soni", "grant_soni", "yonalishlar_soni")
    list_filter = ("oquv_yili",)
