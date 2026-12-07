"""Foydalanuvchi rollari (Django guruhlari) va ularning ruxsatlari."""
from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect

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

    "Talaba": {
        "tavsif": "O‘z profili, dars jadvali, baholari va davomatini ko‘rish",
        "ikonka": "cap", "rang": "blue", "ruxsatlar": [],
    },
}


def rollarni_yarat(**kwargs):
    from django.contrib.auth.models import Group, Permission
    legacy = Group.objects.filter(name="Operator").first()
    if legacy:
        legacy.permissions.clear()
        if not Group.objects.filter(name="Rol tayinlanmagan").exists():
            legacy.name = "Rol tayinlanmagan"
            legacy.save(update_fields=["name"])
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


def foydalanuvchi_roli(user):
    if user.is_superuser:
        return "Administrator"
    groups = set(user.groups.values_list("name", flat=True))
    return next((role for role in ROLLAR if role in groups), "Rol tayinlanmagan")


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

# Sidebar and home page use the same links enforced by the request middleware.
ROLE_LINKS = {
    "Talaba": (("talaba_kabinet", "Mening profilim", "user-round"),),
    "Dekan": (
        ("kontingent", "Talabalar kontingenti", "cap"),
        ("smart_reports", "Hisobotlar", "bars"),
        ("guruhlar", "Akademik guruhlar", "group"),
        ("fakultetlar", "Fakultetlar", "landmark"),
    ),
    "Registrator": (
        ("talabalar", "Talabalar", "users"),
        ("talaba_yangi", "Yangi talaba", "plus"),
        ("guruhlar", "Akademik guruhlar", "group"),
        ("harakat_yangi", "Talaba harakati", "swap"),
    ),
}
COMMON_ROUTES = {"dashboard", "logout", "login", "manifest", "service_worker", "talaba_tekshir"}
ROLE_ROUTES = {
    "Talaba": {"talaba_kabinet"},
    "Dekan": {
        "talabalar", "talaba_detail", "fakultetlar", "kafedralar", "yonalishlar", "guruhlar",
        "kontingent", "harakatlar", "smart_reports", "hisobotlar", "hisobot_korish",
        "hisobot_yuklash", "hisobotlar_barchasi", "hisobot_yarat", "yil_tanlash",
    },
    "Registrator": {
        "talabalar", "talaba_detail", "talaba_yangi", "talaba_edit", "talabalar_excel",
        "fakultetlar", "kafedralar", "yonalishlar", "guruhlar", "guruh_yangi", "guruh_edit",
        "harakat_yangi", "harakatlar", "kontingent", "malumotnoma", "talaba_rasm",
        "talaba_qr", "yil_tanlash",
    },
}
