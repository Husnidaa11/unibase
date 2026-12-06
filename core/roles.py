"""Foydalanuvchi rollari (Django guruhlari) va ularning ruxsatlari."""
from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect

HISOBOTCHI = "Hisobot kuzatuvchisi"
AKADEMIK = "Akademik kuzatuvchi"
TALABA = "Talaba"
CHEKLANGAN_ROLLAR = (TALABA, HISOBOTCHI, AKADEMIK)

ROLLAR = {
    "Administrator": {
        "tavsif": "To'liq tizim boshqaruvi, barcha modullar va sozlamalar",
        "ikonka": "crown", "rang": "blue",
        "ruxsatlar": "__all__",
    },
    "Dekan": {
        "tavsif": "Fakultet boshqaruvi, talabalar, o'quv jarayoni va hisobotlar",
        "ikonka": "landmark", "rang": "green",
        "ruxsatlar": ["view_*", "change_talaba", "add_buyruq", "add_talabaharakati", "add_hisobot",
                      "add_guruh", "change_guruh", "change_kafedra", "change_yonalish"],
    },
    "Registrator": {
        "tavsif": "O'quv jarayoni, ro'yxatga olish, kontrakt va akademik ma'lumotlar",
        "ikonka": "clipboard", "rang": "violet",
        "ruxsatlar": ["view_*", "add_talaba", "change_talaba", "add_buyruq", "add_talabaharakati",
                      "add_guruh", "change_guruh", "add_hisobot", "add_davomat", "change_davomat"],
    },
    "Operator": {
        "tavsif": "Kundalik operatsion ishlar, ma'lumot kiritish va yangilash",
        "ikonka": "user-cog", "rang": "orange",
        "ruxsatlar": ["view_*", "add_talaba", "change_talaba", "add_hisobot", "add_davomat"],
    },
    TALABA: {
        "tavsif": "Shaxsiy kabinet: profil, guruh jadvali, baholar va davomat.",
        "ikonka": "cap", "rang": "blue", "ruxsatlar": [],
    },
    HISOBOTCHI: {
        "tavsif": "Fakultetlar boʻyicha jamlangan hisobotlar. Faqat koʻrish.",
        "ikonka": "bars", "rang": "violet", "ruxsatlar": [],
    },
    AKADEMIK: {
        "tavsif": "Fakultetlar, kafedralar va taʼlim yoʻnalishlari. Faqat koʻrish.",
        "ikonka": "book", "rang": "green", "ruxsatlar": [],
    },
}


def rollarni_yarat(**kwargs):
    from django.contrib.auth.models import Group, Permission
    core = Permission.objects.filter(content_type__app_label="core")
    for nomi, r in ROLLAR.items():
        g, _ = Group.objects.get_or_create(name=nomi)
        if r["ruxsatlar"] == "__all__":
            perms = Permission.objects.filter(content_type__app_label__in=["core", "auth", "sessions"])
        else:
            kodlar = set()
            for p in r["ruxsatlar"]:
                if p.endswith("*"):
                    kodlar |= set(core.filter(codename__startswith=p[:-1]).values_list("codename", flat=True))
                else:
                    kodlar.add(p)
            perms = core.filter(codename__in=kodlar)
        g.permissions.set(perms)


def cheklangan_rol(user):
    """Cheklangan rol boshqa oddiy guruh bilan tasodifan qoʻshilsa ham cheklov qoladi."""
    if not user.is_authenticated or user.is_superuser:
        return None
    names = set(user.groups.filter(name__in=CHEKLANGAN_ROLLAR).values_list("name", flat=True))
    if TALABA in names:
        return TALABA
    # Guruh tasodifan olib tashlansa ham bogʻlangan akkauntga kengroq kirish berilmaydi.
    from .models import TalabaKirish
    if TalabaKirish.objects.filter(foydalanuvchi=user).exists():
        return TALABA
    return next((name for name in CHEKLANGAN_ROLLAR if name in names), None)


def foydalanuvchi_roli(user):
    if user.is_superuser:
        return "Administrator"
    g = user.groups.first()
    return g.name if g else "—"


def ruxsat(perm):
    """Ko'rinish (view) uchun ruxsat tekshiruvi: ruxsat bo'lmasa xabar bilan qaytaradi."""
    def deco(fn):
        @wraps(fn)
        def wrapper(request, *a, **kw):
            p = perm(request, *a, **kw) if callable(perm) else perm
            if not request.user.has_perm(p):
                messages.error(request, "Bu amal uchun sizda ruxsat yo'q. Administratorga murojaat qiling.")
                return redirect(request.META.get("HTTP_REFERER") or "dashboard")
            return fn(request, *a, **kw)
        return wrapper
    return deco


def admin_kerak(fn):
    @wraps(fn)
    def wrapper(request, *a, **kw):
        if not (request.user.is_superuser or request.user.groups.filter(name="Administrator").exists()):
            messages.error(request, "Bu bo'lim faqat administratorlar uchun.")
            return redirect("dashboard")
        return fn(request, *a, **kw)
    return wrapper
