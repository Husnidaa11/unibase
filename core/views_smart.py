"""UniBase 2.0 modullari: Smart Data Control, UniBase AI (2.0), Database Visualizer, Security Center,
O'zgarishlar tarixi, Smart Import, talabaning raqamli profili, PWA."""
import io
import json
import re
import time
from collections import Counter
from datetime import date, datetime, timedelta

from django.apps import apps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.core.paginator import Paginator
from django.db import connection, transaction
from django.core.management import call_command
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import ai, audit, sifat
from . import reports as R
from . import services as S
from .models import (AiSorov, AuditLog, Buyruq, Davomat, DarsJadvali, Fakultet, Guruh, MalumotMuammo, OquvYili,
                     SifatTekshiruvi, Talaba, TalabaHarakati, Tuman, Viloyat)
from .roles import admin_kerak, foydalanuvchi_roli
from .views import _page, _ruxsat_yoq

__all__ = ["smart_data", "sifat_tekshir", "sifat_tuzat", "muammo_holat", "muammolar_korib", "sifat_tarixi",
           "ai_sahifa", "ai_sorov", "ai_tozalash", "ai_baho", "ai_hisobot",
           "db_visualizer", "sql_bajar", "xavfsizlik", "zaxira_tiklash", "sessiyalarni_tugat", "ozgarishlar", "zaxira_fayl",
           "smart_import", "import_shablon", "import_tasdiqla", "talaba_detail", "malumotnoma", "manifest", "service_worker"]

M = MalumotMuammo


# ---------------------------------------------------------------------------
# Smart Data Control
# ---------------------------------------------------------------------------
@login_required
def smart_data(request):
    oxirgi = SifatTekshiruvi.objects.first()
    if oxirgi is None:
        oxirgi = sifat.ishga_tushir(request.user)
    kecha = (SifatTekshiruvi.objects.filter(vaqt__lt=oxirgi.vaqt - timedelta(hours=12)).first())
    hafta = list(SifatTekshiruvi.objects.filter(vaqt__gte=timezone.now() - timedelta(days=7)).order_by("vaqt"))
    kunlik = {}
    for t in hafta:  # har kun uchun oxirgi tekshiruv
        kunlik[timezone.localtime(t.vaqt).date()] = t
    OY = ["yan", "fev", "mar", "apr", "may", "iyun", "iyul", "avg", "sen", "okt", "noy", "dek"]

    qs = M.objects.select_related("talaba__guruh__yonalish__kafedra__fakultet").exclude(holat=M.Holat.TASDIQLANGAN)
    turlar = dict(qs.values_list("turi").annotate(n=Count("id")))
    g = request.GET
    if v := g.get("turi"):
        qs = qs.filter(turi=v)
    if v := g.get("fakultet"):
        qs = qs.filter(talaba__guruh__yonalish__kafedra__fakultet_id=v)
    if v := g.get("holat"):
        qs = qs.filter(holat=v)
    if v := g.get("q", "").strip():
        qs = qs.filter(Q(talaba__familiya__icontains=v) | Q(talaba__talaba_id__icontains=v))
    kun = g.get("kun", "")
    if kun in ("1", "7", "30"):
        qs = qs.filter(aniqlangan__gte=timezone.now() - timedelta(days=int(kun)))
    if g.get("eksport"):
        from .views import _excel
        rows = [(i, m.talaba.talaba_id, m.talaba.fish, m.talaba.guruh.yonalish.kafedra.fakultet.qisqa_nomi,
                 m.get_turi_display(), m.tavsif, timezone.localtime(m.aniqlangan).strftime("%d.%m.%Y %H:%M"), m.get_holat_display())
                for i, m in enumerate(qs.order_by("turi", "talaba__talaba_id"), 1)]
        audit.yoz("eksport", obyekt_turi="Hisobot", obyekt="Ma'lumot muammolari")
        return _excel("malumot_muammolari.xlsx", "Muammolar", ["№", "Talaba ID", "F.I.Sh.", "Fakultet", "Muammo turi",
                                                                "Tafsilot", "Aniqlangan", "Holat"], rows,
                      f"Smart Data Control — aniqlangan muammolar ({timezone.localtime():%d.%m.%Y})")

    def karta(turi, nom, ikonka, rang, maydon):
        hozir = turlar.get(turi, 0)
        oldin = getattr(kecha, maydon) if kecha else None
        return {"turi": turi, "nom": nom, "ikonka": ikonka, "rang": rang, "n": hozir, "oldin": oldin,
                "farq": hozir - oldin if oldin is not None else None}

    jami_muammo = sum(turlar.values())
    oldingi_t = SifatTekshiruvi.objects.filter(vaqt__lt=oxirgi.vaqt).first()
    mx = max(turlar.values() or [1])
    ctx = {
        "ai": sifat.ai_tahlil() if g.get("ai") else None,
        "jami_osish": (oxirgi.jami - oldingi_t.jami) * 100 / oldingi_t.jami if oldingi_t and oldingi_t.jami else None,
        "muammo_f": oxirgi.muammoli * 100 / oxirgi.jami if oxirgi.jami else 0,
        "barlar": [(k, v, ik, rang, turlar.get(k, 0), turlar.get(k, 0) * 100 / mx) for k, v, ik, rang in
                   [("dublikat", "Takrorlangan ma'lumotlar", "users", "red"), ("toldirilmagan", "To'ldirilmagan maydonlar", "file", "orange"),
                    ("boglanish", "Noto'g'ri bog'lanishlar (FK)", "link", "violet"), ("format", "Formatdagi xatoliklar", "code", "yellow")]],
        "t": oxirgi, "togri": oxirgi.jami - oxirgi.muammoli,
        "kartalar": [karta(M.Turi.DUBLIKAT, "Takrorlangan talabalar", "users", "red", "dublikat"),
                     karta(M.Turi.TOLDIRILMAGAN, "To'ldirilmagan ma'lumotlar", "file", "orange", "toldirilmagan"),
                     karta(M.Turi.BOGLANISH, "Noto'g'ri bog'lanishlar", "link", "pink", "boglanish"),
                     karta(M.Turi.FORMAT, "Formatdagi xatoliklar", "alert", "yellow", "format")],
        "tablar": [("", f"Barchasi", jami_muammo)] + [(k, v, turlar.get(k, 0)) for k, v in M.Turi.choices],
        "page": _page(request, qs.order_by("talaba__familiya", "talaba__ism", "id"), 5),
        "fakultetlar": Fakultet.objects.all(), "holatlar": M.Holat.choices,
        "ch": json.dumps({"labels": [f"{d.day}-{OY[d.month - 1]}" for d in kunlik],
                          "data": [round(t.sifat, 1) for t in kunlik.values()]}),
        "tasdiqlangan": M.objects.filter(holat=M.Holat.TASDIQLANGAN).count(),
    }
    return render(request, "core/smart_data.html", ctx)


@require_POST
@login_required
def sifat_tekshir(request):
    t = sifat.ishga_tushir(request.user)
    messages.success(request, f"Tekshiruv yakunlandi ({t.davomiylik_ms} ms): {t.jami} yozuvdan {t.muammoli} tasida muammo, "
                              f"sifat darajasi {t.sifat:.1f}%.".replace(".", ",", 1))
    return redirect("smart_data")


@require_POST
@login_required
def sifat_tuzat(request):
    if r := _ruxsat_yoq(request, "core.change_talaba"):
        return r
    n = sifat.avtomatik_tuzat()
    t = sifat.ishga_tushir(request.user)
    messages.success(request, f"{n} ta yozuv avtomatik tuzatildi (telefon formati, bosh harflar). "
                              f"Yangi sifat darajasi: {t.sifat:.1f}%.".replace(".", ","))
    return redirect("smart_data")


@require_POST
@login_required
def muammo_holat(request, pk):
    m = get_object_or_404(M, pk=pk)
    h = request.POST.get("holat")
    if h in dict(M.Holat.choices):
        m.holat = h
        m.save(update_fields=["holat"])
        audit.yoz("ozgartirish", obyekt_turi="Ma'lumot muammosi", ozgarishlar={"holat": [None, h]})
    return redirect(request.META.get("HTTP_REFERER") or "smart_data")


@require_POST
@login_required
def muammolar_korib(request):
    n = M.objects.filter(holat=M.Holat.YANGI).update(holat=M.Holat.KORILMOQDA)
    messages.success(request, f"{n} ta muammo «Ko'rib chiqilmoqda» holatiga o'tkazildi.")
    return redirect("smart_data")


@login_required
def sifat_tarixi(request):
    return render(request, "core/sifat_tarixi.html",
                  {"page": _page(request, SifatTekshiruvi.objects.select_related("bajardi"), 25)})


# ---------------------------------------------------------------------------
# UniBase AI (2.0)
# ---------------------------------------------------------------------------
def _boyit(j):
    """Javobga kontekst (mini kartalar, kurslar kesimi) va manba ma'lumotini qo'shadi."""
    fak = Fakultet.objects.filter(pk=j.get("fakultet")).first()
    k = ai.kontekst(fak)
    j["k"] = k
    if not j.get("chart") and j.get("sarlavha") not in ("Yordam",) and not j.get("havola"):
        j["chart"] = {"type": "bar", "labels": k["labels"], "data": [a + b for a, b in zip(k["g"], k["k"])]}
    oxirgi = AuditLog.objects.filter(amal__in=["yaratish", "ozgartirish", "ochirish", "import"]).first()
    j["yangilanish"] = timezone.localtime(oxirgi.vaqt if oxirgi else timezone.now()).strftime("%d.%m.%Y %H:%M")
    return j


@login_required
def ai_sahifa(request):
    tarix = list(AiSorov.objects.filter(foydalanuvchi=request.user).order_by("-vaqt")[:12])[::-1]
    ulashilgan = None
    if sid := request.GET.get("s"):
        ulashilgan = AiSorov.objects.filter(pk=sid).first()
    p = request.user
    ruxsatlar = [("Talabalar ma'lumotlari", p.has_perm("core.view_talaba")),
                 ("Statistika va hisobotlar", p.has_perm("core.add_hisobot")),
                 ("Fakultet va yo'nalishlar", p.has_perm("core.view_fakultet")),
                 ("Kontingent tahlili", p.has_perm("core.view_talabaharakati"))]
    xabarlar = [{"id": s.pk, "savol": s.savol, "javob": s.javob, "soat": timezone.localtime(s.vaqt).strftime("%H:%M"),
                 "baho": s.baho, "saqlangan": s.saqlangan} for s in ([ulashilgan] if ulashilgan else tarix)]
    oxirgi = AuditLog.objects.filter(amal__in=["yaratish", "ozgartirish", "ochirish", "import"]).first()
    return render(request, "core/ai.html", {
        "xabarlar": xabarlar, "ruxsatlar": ruxsatlar, "toliq": all(x for _, x in ruxsatlar),
        "namuna": ["Har bir fakultetdagi talabalar soni nechta?", "Grant va kontrakt ulushini taqqoslab bering.",
                   "Joriy yilda qabul qilingan talabalar statistikasi?", "Oxirgi yillarda talabalar kontingenti qanday o'zgargan?"],
        "qoshimcha": ai.QOSHIMCHA,
        "chiplar": [("message", "Ma'lumot so'rash", "Axborot texnologiyalari fakultetida nechta grant asosida o'qiydigan talaba bor?"),
                    ("bars", "Statistik tahlil", "Fakultetlar bo'yicha statistika"),
                    ("grid", "Hisobot tayyorlash", "Kurslar kesimida talabalar"),
                    ("swap", "Taqqoslash", "O'tgan yillar bilan taqqoslash"),
                    ("file", "Tavsiyalar", "Tavsiyalar bering")],
        "saqlanganlar": AiSorov.objects.filter(foydalanuvchi=request.user, saqlangan=True)[:5],
        "songgi": AiSorov.objects.filter(foydalanuvchi=request.user)[:5],
        "yangilanish": timezone.localtime(oxirgi.vaqt) if oxirgi else timezone.localtime(),
        "ulashilgan": ulashilgan,
    })


@require_POST
@login_required
def ai_sorov(request):
    try:
        savol = json.loads(request.body).get("savol", "").strip()[:500]
    except (ValueError, AttributeError):
        savol = ""
    if not savol:
        return JsonResponse({"xato": "Savol bo'sh"}, status=400)
    t0 = time.perf_counter()
    j = _boyit(ai.javob(savol))
    ms = round((time.perf_counter() - t0) * 1000)
    j["vaqt_ms"] = ms
    s = AiSorov.objects.create(foydalanuvchi=request.user, savol=savol, javob=j, davomiylik_ms=ms)
    return JsonResponse({"id": s.pk, "javob": j, "soat": timezone.localtime(s.vaqt).strftime("%H:%M")})


@require_POST
@login_required
def ai_baho(request, pk):
    s = get_object_or_404(AiSorov, pk=pk, foydalanuvchi=request.user)
    amal = request.POST.get("amal")
    if amal in ("1", "-1"):
        s.baho = None if s.baho == int(amal) else int(amal)
    elif amal == "saqla":
        s.saqlangan = not s.saqlangan
    s.save(update_fields=["baho", "saqlangan"])
    return JsonResponse({"baho": s.baho, "saqlangan": s.saqlangan})


@require_POST
@login_required
def ai_tozalash(request):
    AiSorov.objects.filter(foydalanuvchi=request.user, saqlangan=False).delete()
    return redirect("ai")


@login_required
def ai_hisobot(request, pk):
    """AI javobi konteksti (fakultet) bo'yicha PDF hisobot."""
    s = get_object_or_404(AiSorov, pk=pk)
    h = R.yarat("kontingent", "pdf", {"fakultet": s.javob.get("fakultet") or ""}, request.user)
    audit.yoz("eksport", obyekt_turi="Hisobot", ozgarishlar={"AI so'rovi": s.savol})
    return FileResponse(h.fayl.open("rb"), as_attachment=True, filename=h.fayl.name.split("/")[-1])


# ---------------------------------------------------------------------------
# Database Visualizer
# ---------------------------------------------------------------------------
# ER-diagramma guruhlari: (rang, [jadvallar]) — har bir guruh alohida ustunda joylashadi
ER_GURUH = {
    "tuzilma": ("blue", ["fakultet", "kafedra", "yonalish", "xodim"]),
    "talaba": ("violet", ["guruh", "talaba", "talaba_harakati", "buyruq", "oquv_yili"]),
    "oquv": ("green", ["fan", "dars_jadvali", "davomat", "baho"]),
    "manzil": ("cyan", ["viloyat", "tuman", "qarindosh", "talaba_hujjat", "izoh"]),
    "tizim": ("orange", ["auth_user", "auth_group", "audit_log", "malumot_muammo", "sifat_tekshiruvi", "ai_sorov",
                         "hisobot", "reja_hisobot", "kontingent_arxivi", "tizim_sozlamalari"]),
}
ASOSIY = {"fakultet", "kafedra", "yonalish", "guruh", "talaba", "talaba_harakati", "buyruq", "oquv_yili", "tuman", "viloyat",
          "xodim", "fan", "baho", "davomat", "dars_jadvali"}
JOYLASHUV = {
    "fakultet": (30, 30), "kafedra": (30, 300), "yonalish": (30, 520), "xodim": (330, 30),
    "guruh": (630, 30), "talaba": (930, 30), "talaba_harakati": (1230, 30), "buyruq": (1230, 330), "oquv_yili": (1230, 520),
    "viloyat": (630, 640), "tuman": (630, 480), "fan": (330, 380), "dars_jadvali": (330, 560), "davomat": (930, 600),
    "baho": (630, 320),
}
NORMAL = {
    "talaba": "3NF: fakultet, kafedra va yo'nalish saqlanmaydi — guruh orqali aniqlanadi.",
    "tuman": "Manzil ma'lumotnomasi: viloyat nomi takrorlanmasligi uchun alohida jadval.",
    "davomat": "Faqat qoldirilgan darslar saqlanadi; qatnashish hisoblanadi.",
    "talaba_harakati": "Holat/guruh o'zgarishlari tarixi — buyruq asosida.",
    "kontingent_arxivi": "Yil yakunidagi agregat ko'rsatkichlar (tarixiy hisobotlar uchun).",
}


def _sxema():
    modellar = [m for m in apps.get_app_config("core").get_models()] + [apps.get_model("auth", "User"),
                                                                        apps.get_model("auth", "Group")]
    jadvallar, boglar = [], []
    for m in modellar:
        t = m._meta.db_table
        cols = []
        for f in m._meta.concrete_fields:
            if t == "auth_user" and f.name not in ("id", "username", "first_name", "last_name", "email", "is_active",
                                                   "is_superuser", "last_login"):
                continue
            fk = f.related_model._meta.db_table if f.is_relation and f.related_model else None
            cols.append({"nom": f.column, "tur": (f.db_type(connection) or "").split("(")[0].replace("character varying", "varchar"),
                         "pk": f.primary_key, "fk": fk, "null": f.null, "unique": f.unique and not f.primary_key})
            if fk:
                boglar.append({"dan": t, "ustun": f.column, "ga": fk, "tur": "1:1" if f.one_to_one else "N:1"})
        for f in m._meta.local_many_to_many:
            boglar.append({"dan": t, "ustun": f.name, "ga": f.related_model._meta.db_table, "tur": "N:M"})
        guruh = next((k for k, (_, ts) in ER_GURUH.items() if t in ts), "tizim")
        jadvallar.append({"nom": t, "model": m.__name__, "izoh": str(m._meta.verbose_name_plural), "ustunlar": cols,
                          "soni": m.objects.count(), "xy": JOYLASHUV.get(t), "normal": NORMAL.get(t, ""),
                          "guruh": guruh, "rang": ER_GURUH[guruh][0], "asosiy": t in ASOSIY})
    return jadvallar, boglar


SQL_NAMUNA = [
    ("Talabaning fakultetini JOIN orqali aniqlash (3NF)",
     "SELECT t.talaba_id, t.familiya, t.ism, g.nomi AS guruh, y.nomi AS yonalish, f.nomi AS fakultet\n"
     "FROM talaba t\nJOIN guruh g ON g.id = t.guruh_id\nJOIN yonalish y ON y.id = g.yonalish_id\n"
     "JOIN kafedra k ON k.id = y.kafedra_id\nJOIN fakultet f ON f.id = k.fakultet_id\nORDER BY t.talaba_id\nLIMIT 20"),
    ("Fakultetlar kesimida kontingent (GROUP BY)",
     "SELECT f.nomi AS fakultet, COUNT(*) AS talabalar,\n       SUM(CASE WHEN t.tolov_turi = 'grant' THEN 1 ELSE 0 END) AS grant\n"
     "FROM talaba t\nJOIN guruh g ON g.id = t.guruh_id\nJOIN yonalish y ON y.id = g.yonalish_id\n"
     "JOIN kafedra k ON k.id = y.kafedra_id\nJOIN fakultet f ON f.id = k.fakultet_id\n"
     "WHERE t.holati IN ('faol', 'tatilda')\nGROUP BY f.nomi\nORDER BY talabalar DESC"),
    ("Eng ko'p dars qoldirgan talabalar",
     "SELECT t.talaba_id, t.familiya, t.ism, COUNT(d.id) AS qoldirilgan\nFROM davomat d\n"
     "JOIN talaba t ON t.id = d.talaba_id\nGROUP BY t.talaba_id, t.familiya, t.ism\nORDER BY qoldirilgan DESC\nLIMIT 10"),
    ("Buyruq turlari bo'yicha harakatlar",
     "SELECT b.turi, COUNT(h.id) AS harakatlar\nFROM talaba_harakati h\nJOIN buyruq b ON b.id = h.buyruq_id\n"
     "GROUP BY b.turi\nORDER BY harakatlar DESC"),
]
TAQIQ = re.compile(r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy|vacuum|attach|pragma|"
                   r"reindex|comment|lock|set|reset|call|do|execute|prepare|listen|notify)\b", re.I)


def sql_tekshir(sql):
    s = (sql or "").strip().rstrip(";").strip()
    if not s:
        return None, "So'rov bo'sh."
    if ";" in s:
        return None, "Faqat bitta so'rov bajarish mumkin."
    if not re.match(r"^(select|with)\b", s, re.I):
        return None, "Faqat SELECT (o'qish) so'rovlariga ruxsat beriladi."
    if TAQIQ.search(re.sub(r"'[^']*'", "''", s)):
        return None, "So'rovda ma'lumotni o'zgartiruvchi buyruq bor — ruxsat etilmaydi."
    return s, None


@login_required
def db_visualizer(request):
    jadvallar, boglar = _sxema()
    return render(request, "core/db_visualizer.html", {
        "tab": request.GET.get("tab", "er"), "jadvallar": jadvallar,
        "jami_qator": sum(j["soni"] for j in jadvallar), "fk_soni": len(boglar),
        "sxema": json.dumps({"jadvallar": jadvallar, "boglar": boglar}),
        "namunalar": SQL_NAMUNA, "sql_ruxsat": request.user.is_superuser or request.user.groups.filter(name="Administrator").exists(),
        "db_turi": connection.vendor, "db_versiya": _db_versiya(), "yaxlitlik": _yaxlitlik(),
        "stat": _db_stat(jadvallar) if request.GET.get("tab") == "statistika" else None,
    })


def _db_versiya():
    try:
        with connection.cursor() as c:
            if connection.vendor == "postgresql":
                c.execute("SHOW server_version")
                return "PostgreSQL " + c.fetchone()[0].split()[0]
            c.execute("select sqlite_version()")
            return "SQLite " + c.fetchone()[0]
    except Exception:  # noqa: BLE001
        return connection.vendor


def _yaxlitlik():
    t = SifatTekshiruvi.objects.first()
    return round(t.sifat, 1) if t else None


def _db_stat(jadvallar):
    """Jadvallar hajmi (PostgreSQL) va yozuvlar soni."""
    hajm = {}
    if connection.vendor == "postgresql":
        with connection.cursor() as c:
            c.execute("SELECT relname, pg_total_relation_size(relid) FROM pg_catalog.pg_statio_user_tables")
            hajm = dict(c.fetchall())
    from .views_extra import _hajm
    out = [{"nom": j["nom"], "soni": j["soni"], "hajm": _hajm(hajm[j["nom"]]) if j["nom"] in hajm else "—",
            "bayt": hajm.get(j["nom"], 0), "rang": j["rang"]} for j in jadvallar]
    return sorted(out, key=lambda x: -x["bayt"] or -x["soni"])


@require_POST
@login_required
@admin_kerak
def sql_bajar(request):
    s, xato = sql_tekshir(request.POST.get("sql"))
    if xato:
        return JsonResponse({"xato": xato}, status=400)
    t0 = time.perf_counter()
    try:
        with transaction.atomic(), connection.cursor() as c:
            if connection.vendor == "postgresql":
                c.execute("SET TRANSACTION READ ONLY")
                c.execute("SET LOCAL statement_timeout = 5000")
            else:
                c.execute("PRAGMA query_only = ON")
            try:
                c.execute(s)
                ustunlar = [d[0] for d in c.description or []]
                qatorlar = c.fetchmany(500)
                kopmi = c.fetchone() is not None
            finally:
                if connection.vendor != "postgresql":
                    c.execute("PRAGMA query_only = OFF")
    except Exception as e:  # noqa: BLE001 — foydalanuvchiga xato matni ko'rsatiladi
        return JsonResponse({"xato": str(e).split("\n")[0]}, status=400)
    audit.yoz("sql", obyekt_turi="SQL so'rov", ozgarishlar={"sql": s[:1000]})
    return JsonResponse({"ustunlar": ustunlar, "qatorlar": [[_json(v) for v in r] for r in qatorlar],
                         "ms": round((time.perf_counter() - t0) * 1000, 1), "kesildi": kopmi})


def _json(v):
    if isinstance(v, (date, datetime)):
        return v.strftime("%d.%m.%Y %H:%M") if isinstance(v, datetime) else v.strftime("%d.%m.%Y")
    if isinstance(v, (int, float, str)) or v is None:
        return v
    return str(v)


# ---------------------------------------------------------------------------
# Security Center va O'zgarishlar tarixi
# ---------------------------------------------------------------------------
def _sessiyalar():
    natija = []
    users = {}
    for s in Session.objects.filter(expire_date__gt=timezone.now()):
        uid = s.get_decoded().get("_auth_user_id")
        if uid:
            users.setdefault(uid, User.objects.filter(pk=uid).first())
            natija.append((s, users[uid]))
    return natija


def xavfsizlik_ogohlantirishlari():
    """Audit jurnali asosida avtomatik aniqlanadigan xavfsizlik ogohlantirishlari."""
    from .forms import BLOK_URINISH
    from .views_extra import _zaxiralar
    hozir = timezone.now()
    a = AuditLog.objects
    ogoh = []
    for x in (a.filter(amal="xato_kirish", vaqt__gte=hozir - timedelta(hours=24)).values("login")
              .annotate(n=Count("id")).filter(n__gte=3).order_by("-n")):
        ogoh.append({"daraja": "red" if x["n"] >= BLOK_URINISH else "orange", "nom": "Ko'p marotaba noto'g'ri parol",
                     "izoh": f"{x['login'] or 'nomaʼlum'} hisobi ({x['n']} marta)", "vaqt": None})
    taniqli = set(a.filter(amal="kirish").exclude(ip=None).values_list("ip", flat=True))
    begona = list(a.filter(amal="xato_kirish", vaqt__gte=hozir - timedelta(days=7)).exclude(ip__in=taniqli).exclude(ip=None)[:200])
    if begona:
        ogoh.append({"daraja": "red", "nom": "Shubhali kirish urinishi",
                     "izoh": f"Notanish {len({b.ip for b in begona})} ta IP manzildan {len(begona)} ta urinish (7 kun)",
                     "vaqt": begona[0].vaqt})
    sql = a.filter(amal="sql", vaqt__gte=hozir - timedelta(days=7)).count()
    if sql:
        ogoh.append({"daraja": "blue", "nom": "Ma'lumotlar bazasiga to'g'ridan-to'g'ri so'rov",
                     "izoh": f"SQL konsolda {sql} ta so'rov bajarildi (7 kun)", "vaqt": a.filter(amal="sql").first().vaqt})
    zx = _zaxiralar()
    if not zx or (time.time() - zx[0].stat().st_mtime) > 7 * 86400:
        ogoh.append({"daraja": "orange", "nom": "Zaxira nusxa eskirgan", "izoh": "So'nggi 7 kunda zaxira nusxa yaratilmagan",
                     "vaqt": None})
    rolsiz = User.objects.filter(is_active=True, is_superuser=False, groups=None).count()
    if rolsiz:
        ogoh.append({"daraja": "orange", "nom": "Rolsiz foydalanuvchilar", "izoh": f"{rolsiz} ta faol foydalanuvchiga rol berilmagan",
                     "vaqt": None})
    return ogoh


def tizim_sogligi():
    import shutil
    from django.conf import settings
    t0 = time.perf_counter()
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
        db = True
    except Exception:  # noqa: BLE001
        db = False
    ping = (time.perf_counter() - t0) * 1000
    try:
        api = bool(ai.javob("Jami talabalar soni nechta?").get("matn"))
    except Exception:  # noqa: BLE001
        api = False
    d = shutil.disk_usage(settings.BASE_DIR)
    disk_bosh = d.free * 100 / d.total
    xizmat = [("Server", True), ("Ma'lumotlar bazasi", db), ("AI / API", api), ("Saqlash", disk_bosh > 10)]
    return {"xizmat": xizmat, "foiz": round(sum(1 for _, v in xizmat if v) * 100 / len(xizmat)), "ping": ping,
            "disk": disk_bosh}


@login_required
@admin_kerak
def xavfsizlik(request):
    from django.contrib.auth.models import Group, Permission
    from .views_extra import _hajm, _zaxiralar
    hozir = timezone.now()
    kun = hozir - timedelta(hours=24)
    a = AuditLog.objects.select_related("foydalanuvchi")
    davr = 30 if request.GET.get("davr") == "30" else 7
    bosh = timezone.localdate() - timedelta(days=davr - 1)
    kunlik = dict(a.filter(amal="kirish", vaqt__date__gte=bosh).annotate(k=TruncDate("vaqt")).values_list("k").annotate(n=Count("id")))
    kunlar = [bosh + timedelta(days=i) for i in range(davr)]
    OY = ["yan", "fev", "mar", "apr", "may", "iyun", "iyul", "avg", "sen", "okt", "noy", "dek"]
    manba = dict(a.filter(amal="kirish", vaqt__date__gte=bosh).exclude(qurilma="").values_list("qurilma").annotate(n=Count("id")))
    faol7 = a.filter(amal="kirish", vaqt__gte=hozir - timedelta(days=7)).values("login").distinct().count()
    faol14 = a.filter(amal="kirish", vaqt__gte=hozir - timedelta(days=14), vaqt__lt=hozir - timedelta(days=7)).values("login").distinct().count()
    zx = [{"nom": p.name, "hajm": _hajm(p.stat().st_size),
           "vaqt": datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.get_current_timezone())} for p in _zaxiralar()]
    ogoh = xavfsizlik_ogohlantirishlari()
    rollar = {u.pk: foydalanuvchi_roli(u) for u in User.objects.prefetch_related("groups")}
    songgi = list(a.filter(amal__in=["kirish", "xato_kirish"])[:6])
    for x in songgi:
        x.rol = rollar.get(x.foydalanuvchi_id, "—")
    s = getattr(request, "sozlamalar", None)
    tekshiruv = [("Kuchli parol siyosati", s and s.kuchli_parol), ("Sessiya muddati cheklangan", s and s.sessiya_cheklov),
                 ("IP bo'yicha cheklov", s and s.ip_cheklov), ("Xato kirishlarni bloklash (5 urinish)", True),
                 ("Audit jurnali yoqilgan", True), ("Zaxira nusxa (7 kun ichida)", bool(zx) and (hozir - zx[0]["vaqt"]).days < 7)]
    ctx = {
        "ball": round(sum(1 for _, v in tekshiruv if v) * 100 / len(tekshiruv)), "tekshiruv": tekshiruv,
        "faol": faol7, "faol_osish": (faol7 - faol14) * 100 / faol14 if faol14 else None,
        "ogoh": ogoh, "ogoh_jiddiy": sum(1 for o in ogoh if o["daraja"] == "red"),
        "zaxiralar": zx[:6], "zaxira": zx[0] if zx else None,
        "kirishlar_24": a.filter(amal="kirish", vaqt__gte=kun).count(),
        "songgi": songgi,
        "audit": a.filter(amal__in=["yaratish", "ozgartirish", "ochirish", "import"])[:4],
        "rollar_soni": Group.objects.count(), "ruxsatlar_soni": Permission.objects.filter(group__isnull=False).distinct().count(),
        "sessiyalar": _sessiyalar(), "joriy_sessiya": request.session.session_key,
        "sog": tizim_sogligi(), "davr": davr,
        "ch": json.dumps({"labels": [f"{d.day}-{OY[d.month - 1]}" for d in kunlar], "data": [kunlik.get(d, 0) for d in kunlar],
                          "manba": [manba.get(k, 0) for k in ("Kompyuter", "Telefon", "Planshet", "Boshqa")]}),
        "manba": [(k, manba.get(k, 0), manba.get(k, 0) * 100 / (sum(manba.values()) or 1), ik) for k, ik in
                  (("Kompyuter", "monitor"), ("Telefon", "phone-o"), ("Planshet", "tablet"), ("Boshqa", "globe"))],
        "manba_jami": sum(manba.values()),
    }
    return render(request, "core/xavfsizlik.html", ctx)


@require_POST
@login_required
@admin_kerak
def zaxira_tiklash(request):
    """Tanlangan zaxira nusxadan bazani tiklash: barcha jadvallar tozalanadi va nusxa yuklanadi."""
    from .views_extra import _zaxiralar
    nom = request.POST.get("nom")
    fayl = next((p for p in _zaxiralar() if p.name == nom), None)
    if not fayl or request.POST.get("tasdiq", "").strip().upper() != "TIKLASH":
        messages.error(request, "Tiklash uchun nusxani tanlang va «TIKLASH» so'zini kiriting.")
        return redirect("xavfsizlik")
    login = request.user.username
    audit.ochir(True)
    try:
        # Bitta tranzaksiya: yuklashda xato bo'lsa, tozalash ham bekor qilinadi (baza bo'sh qolmaydi)
        with transaction.atomic():
            call_command("flush", interactive=False, verbosity=0)
            call_command("loaddata", str(fayl), verbosity=0)
    except Exception as e:  # noqa: BLE001
        audit.ochir(False)
        messages.error(request, f"Tiklash amalga oshmadi, ma'lumotlar o'zgarmadi: {str(e)[:200]}")
        return redirect("xavfsizlik")
    finally:
        audit.ochir(False)
    # Tiklangan bazada joriy foydalanuvchi bo'lmasligi mumkin — yozuv faqat login bilan qayd etiladi
    audit._local.user = None
    audit.yoz("zaxira", login=login, obyekt_turi="Zaxira nusxa", obyekt=f"Tiklandi: {fayl.name}")
    from django.contrib.auth import logout
    logout(request)
    return redirect("login")


@require_POST
@login_required
@admin_kerak
def sessiyalarni_tugat(request):
    n = 0
    for s, _ in _sessiyalar():
        if s.session_key != request.session.session_key:
            s.delete()
            n += 1
    audit.yoz("chiqish", obyekt_turi="Sessiya", ozgarishlar={"tugatilgan sessiyalar": n})
    messages.success(request, f"{n} ta boshqa sessiya tugatildi.")
    return redirect("xavfsizlik")


@login_required
@admin_kerak
def ozgarishlar(request):
    qs = AuditLog.objects.select_related("foydalanuvchi")
    g = request.GET
    if v := g.get("amal"):
        qs = qs.filter(amal=v)
    if v := g.get("foydalanuvchi"):
        qs = qs.filter(login=v)
    if v := g.get("obyekt"):
        qs = qs.filter(obyekt_turi=v)
    if v := g.get("dan"):
        qs = qs.filter(vaqt__date__gte=v)
    if v := g.get("gacha"):
        qs = qs.filter(vaqt__date__lte=v)
    if v := g.get("q", "").strip():
        qs = qs.filter(Q(obyekt__icontains=v) | Q(login__icontains=v) | Q(ip__icontains=v))
    page = _page(request, qs, 25)
    for a in page:
        a.farq = [(k, v[0], v[1], True) if isinstance(v, list) and len(v) == 2 else (k, None, v, False)
                  for k, v in (a.ozgarishlar or {}).items()]
    return render(request, "core/ozgarishlar.html", {
        "page": page, "amallar": AuditLog.Amal.choices,
        "loginlar": AuditLog.objects.exclude(login="").values_list("login", flat=True).distinct().order_by("login"),
        "turlar": AuditLog.objects.exclude(obyekt_turi="").values_list("obyekt_turi", flat=True).distinct().order_by("obyekt_turi"),
    })


@login_required
@admin_kerak
def zaxira_fayl(request, nom):
    from .views_extra import _zaxiralar
    for p in _zaxiralar():
        if p.name == nom:
            return FileResponse(open(p, "rb"), as_attachment=True, filename=p.name)
    raise Http404


# ---------------------------------------------------------------------------
# Smart Import
# ---------------------------------------------------------------------------
USTUNLAR = ["Familiya", "Ism", "Otasining ismi", "Jins (E/A)", "Tug'ilgan sana", "JShShIR", "Pasport", "Telefon",
            "Viloyat", "Tuman", "Manzil", "Guruh", "To'lov turi"]


def _sana(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    for f in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(str(v).strip(), f).date()
        except (ValueError, TypeError):
            pass
    return None


def import_tekshir(rows):
    """Har bir qator: {"n", "qiymat": {...}, "xatolar": [], "ogoh": []}."""
    guruhlar = {g.nomi.upper(): g for g in Guruh.objects.select_related("yonalish")}
    tumanlar = {(t.viloyat.nomi.lower(), t.nomi.lower()): t for t in Tuman.objects.select_related("viloyat")}
    bor_j = set(Talaba.objects.values_list("jshshir", flat=True))
    bor_p = set(Talaba.objects.values_list("pasport", flat=True))
    bor_fish = set(Talaba.objects.values_list("familiya", "ism", "tugilgan_sana"))
    fayl_j, fayl_p = Counter(), Counter()
    for r in rows:
        fayl_j[str(r.get("JShShIR") or "").strip()] += 1
        fayl_p[str(r.get("Pasport") or "").strip().upper()] += 1
    natija = []
    for i, r in enumerate(rows, 2):
        x, o = [], []
        g = lambda k: str(r.get(k) if r.get(k) is not None else "").strip()  # noqa: E731
        fam, ism, ota = g("Familiya"), g("Ism"), g("Otasining ismi")
        if not fam or not ism:
            x.append("Familiya va ism majburiy")
        jins = g("Jins (E/A)").upper()[:1]
        if jins not in ("E", "A"):
            x.append("Jins E yoki A bo'lishi kerak")
        tug = _sana(r.get("Tug'ilgan sana"))
        if not tug:
            x.append("Tug'ilgan sana noto'g'ri")
        j = g("JShShIR").split(".")[0]
        if not re.fullmatch(r"\d{14}", j):
            x.append("JShShIR 14 ta raqam bo'lishi kerak")
        elif j in bor_j:
            x.append("Bu JShShIR bazada mavjud")
        elif fayl_j[j] > 1:
            x.append("JShShIR faylda takrorlangan")
        elif tug and j[1:7] != tug.strftime("%d%m%y"):
            o.append("JShShIR tug'ilgan sanaga mos emas")
        p = g("Pasport").upper().replace(" ", "")
        if not re.fullmatch(r"[A-Z]{2}\d{7}", p):
            x.append("Pasport formati AB1234567")
        elif p in bor_p:
            x.append("Bu pasport bazada mavjud")
        gr = guruhlar.get(g("Guruh").upper())
        if not gr:
            x.append(f"«{g('Guruh')}» guruhi topilmadi")
        tolov = g("To'lov turi").lower()
        if tolov not in ("grant", "kontrakt"):
            x.append("To'lov turi grant yoki kontrakt")
        elif gr and tolov == "grant" and not gr.yonalish.grant_mavjud:
            x.append("Bu yo'nalishda grant mavjud emas")
        tm = tumanlar.get((g("Viloyat").lower(), g("Tuman").lower()))
        if not tm:
            x.append("Viloyat/tuman topilmadi")
        tel = g("Telefon")
        if tel and not sifat.TEL_RE.match(tel):
            norm = sifat.telefon_normallash(tel)
            if norm:
                o.append(f"Telefon {norm} ko'rinishiga keltiriladi")
                tel = norm
            else:
                o.append("Telefon formati noto'g'ri")
        if not tel:
            o.append("Telefon kiritilmagan")
        if tug and (fam, ism, tug) in bor_fish:
            o.append("Shu F.I.Sh. va tug'ilgan sana bilan talaba mavjud (dublikat bo'lishi mumkin)")
        natija.append({"n": i, "xatolar": x, "ogoh": o, "fish": f"{fam} {ism} {ota}".strip(), "guruh": g("Guruh"),
                       "qiymat": {"familiya": fam, "ism": ism, "otasining_ismi": ota, "jins": jins,
                                  "tugilgan_sana": tug.isoformat() if tug else None, "jshshir": j, "pasport": p,
                                  "telefon": tel, "tuman": tm.pk if tm else None, "manzil": g("Manzil"),
                                  "guruh": gr.pk if gr else None, "tolov_turi": tolov}})
    return natija


@login_required
def smart_import(request):
    natija = request.session.get("import_natija")
    if request.method == "POST" and request.FILES.get("fayl"):
        if r := _ruxsat_yoq(request, "core.add_talaba"):
            return r
        f = request.FILES["fayl"]
        if not f.name.lower().endswith(".xlsx"):
            messages.error(request, "Faqat .xlsx formatdagi Excel fayl qabul qilinadi.")
            return redirect("smart_import")
        from openpyxl import load_workbook
        try:
            ws = load_workbook(f, read_only=True, data_only=True).active
            qatorlar = list(ws.iter_rows(values_only=True))
        except Exception:  # noqa: BLE001
            messages.error(request, "Faylni o'qib bo'lmadi. Namuna fayldan foydalaning.")
            return redirect("smart_import")
        sarlavha = [str(c or "").strip() for c in qatorlar[0]] if qatorlar else []
        yetishmaydi = [u for u in USTUNLAR if u not in sarlavha]
        if yetishmaydi:
            messages.error(request, "Faylda ustunlar yetishmaydi: " + ", ".join(yetishmaydi))
            return redirect("smart_import")
        rows = [dict(zip(sarlavha, q)) for q in qatorlar[1:5001] if any(c not in (None, "") for c in q)]
        natija = {"fayl": f.name, "hajm": f.size, "qatorlar": import_tekshir(rows)}
        request.session["import_natija"] = natija
        return redirect("smart_import")
    qadam = 1
    stat = {}
    if natija:
        q = natija["qatorlar"]
        stat = {"jami": len(q), "togri": sum(1 for r in q if not r["xatolar"] and not r["ogoh"]),
                "ogoh": sum(1 for r in q if not r["xatolar"] and r["ogoh"]), "xato": sum(1 for r in q if r["xatolar"])}
        qadam = 2
    if request.GET.get("yakun"):
        qadam = 4
    korinish = request.GET.get("korish", "hammasi")
    qatorlar = natija["qatorlar"] if natija else []
    if korinish == "xato":
        qatorlar = [r for r in qatorlar if r["xatolar"]]
    elif korinish == "ogoh":
        qatorlar = [r for r in qatorlar if r["ogoh"] and not r["xatolar"]]
    return render(request, "core/smart_import.html", {
        "natija": natija, "stat": stat, "qadam": qadam, "korinish": korinish,
        "page": Paginator(qatorlar, 15).get_page(request.GET.get("page")),
        "yakun": request.session.get("import_yakun") if qadam == 4 else None,
        "oxirgi_importlar": AuditLog.objects.filter(amal="import")[:5]})


@require_POST
@login_required
def import_tasdiqla(request):
    if r := _ruxsat_yoq(request, "core.add_talaba"):
        return r
    natija = request.session.get("import_natija")
    if request.POST.get("bekor") or not natija:
        request.session.pop("import_natija", None)
        return redirect("smart_import")
    ogoh_bilan = request.POST.get("ogoh") == "1"
    tanlangan = [r for r in natija["qatorlar"] if not r["xatolar"] and (ogoh_bilan or not r["ogoh"])]
    # Fayl yuklangandan keyin bazada o'zgarish bo'lgan bo'lishi mumkin — qayta tekshiramiz
    yil = OquvYili.objects.filter(joriy=True).first()
    yaratildi = 0
    with transaction.atomic():
        b = Buyruq.objects.create(raqam=f"IMP-{timezone.localtime():%Y%m%d-%H%M%S}", sana=timezone.localdate(),
                                  turi="qabul", oquv_yili=yil, izoh=f"Smart Import: {natija['fayl']}")
        for r in tanlangan:
            v = dict(r["qiymat"])
            if Talaba.objects.filter(Q(jshshir=v["jshshir"]) | Q(pasport=v["pasport"])).exists():
                continue
            g = Guruh.objects.select_related("yonalish__kafedra").get(pk=v.pop("guruh"))
            t = Talaba(guruh=g, tuman_id=v.pop("tuman"), tugilgan_sana=date.fromisoformat(v.pop("tugilgan_sana")),
                       royxatga_olingan=timezone.localdate(), holati="faol", **v)
            t.talaba_id = S.keyingi_talaba_id(g)
            t.save()
            TalabaHarakati.objects.create(talaba=t, buyruq=b, yangi_guruh=g, yangi_holat="faol", yangi_tolov=t.tolov_turi)
            yaratildi += 1
    audit.yoz("import", obyekt_turi="Talaba", obyekt=natija["fayl"], ozgarishlar={"import qilindi": yaratildi, "buyruq": b.raqam})
    request.session["import_yakun"] = {"soni": yaratildi, "buyruq": b.raqam, "fayl": natija["fayl"],
                                       "otkazildi": len(natija["qatorlar"]) - yaratildi}
    request.session.pop("import_natija", None)
    return redirect("/import/?yakun=1")


@login_required
def import_shablon(request):
    """Bo'sh shablon yoki ?namuna=1 — tekshiruvni ko'rsatish uchun ataylab xatolari bor namuna fayl."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Talabalar"
    ws.append(USTUNLAR)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1D66E0")
    if request.GET.get("namuna"):
        import random
        rnd = random.Random(7)
        gr = list(Guruh.objects.filter(kurs=1, yonalish__grant_mavjud=True).values_list("nomi", flat=True)[:5])
        tm = list(Tuman.objects.select_related("viloyat")[:10])
        ismlar = [("Aliyev", "Sardor", "Botir o'g'li", "E"), ("Karimova", "Madina", "Anvar qizi", "A"),
                  ("Toshmatov", "Bekzod", "Ilhom o'g'li", "E"), ("Nazarova", "Shahnoza", "Erkin qizi", "A")]
        for i in range(24):
            fam, ism, ota, jins = ismlar[i % 4]
            tug = date(2007, rnd.randint(1, 12), rnd.randint(1, 28))
            j = f"{'5' if jins == 'E' else '6'}{tug:%d%m%y}{rnd.randint(1000000, 9999999)}"
            t = tm[i % len(tm)]
            row = [fam, ism, ota, jins, tug.strftime("%d.%m.%Y"), j, f"AD{rnd.randint(1000000, 9999999)}",
                   f"+998 9{rnd.randint(0, 9)} {rnd.randint(100, 999)} {rnd.randint(10, 99)} {rnd.randint(10, 99)}",
                   t.viloyat.nomi, t.nomi, "Navoiy ko'chasi, 12-uy", gr[i % len(gr)], rnd.choice(["grant", "kontrakt"])]
            if i == 3:
                row[5] = "12345"                       # xato: JShShIR
            if i == 7:
                row[11] = "XX-99-99"                   # xato: guruh yo'q
            if i == 11:
                row[7] = "901234567"                   # ogohlantirish: telefon formati
            if i == 15:
                row[5] = Talaba.objects.first().jshshir  # xato: bazada mavjud
            if i == 19:
                row[7] = ""                            # ogohlantirish: telefon yo'q
            ws.append(row)
    for col in "ABCDEFGHIJKLM":
        ws.column_dimensions[col].width = 18
    buf = io.BytesIO()
    wb.save(buf)
    nom = "talabalar_namuna.xlsx" if request.GET.get("namuna") else "talabalar_shablon.xlsx"
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{nom}"'
    return resp


# ---------------------------------------------------------------------------
# Talabaning raqamli profili
# ---------------------------------------------------------------------------
@login_required
def talaba_detail(request, pk):
    t = get_object_or_404(Talaba.objects.select_related("guruh__yonalish__kafedra__fakultet", "guruh__kurator",
                                                        "tuman__viloyat"), pk=pk)
    tab = request.GET.get("tab", "umumiy")
    yil = OquvYili.objects.filter(joriy=True).first()
    # Davomat: fan bo'yicha o'tilgan va qoldirilgan darslar
    bosh, oxir = yil.boshlanish, min(timezone.localdate(), yil.tugash)
    kunlar = Counter(date.fromordinal(bosh.toordinal() + i).isoweekday() for i in range(max(0, (oxir - bosh).days + 1)))
    fanlar = {}
    for d in DarsJadvali.objects.filter(guruh=t.guruh).select_related("fan", "oqituvchi"):
        f = fanlar.setdefault(d.fan_id, {"fan": d.fan, "oqituvchi": d.oqituvchi, "otildi": 0, "qoldirdi": 0, "sababli": 0})
        f["otildi"] += kunlar[d.hafta_kuni]
    qoldirilgan = Davomat.objects.filter(talaba=t, sana__range=(bosh, oxir)).select_related("dars__fan")
    for q in qoldirilgan:
        if q.dars.fan_id in fanlar:
            fanlar[q.dars.fan_id]["qoldirdi"] += 1
            fanlar[q.dars.fan_id]["sababli"] += q.sababli
    for f in fanlar.values():
        f["foiz"] = (f["otildi"] - f["qoldirdi"]) * 100 / f["otildi"] if f["otildi"] else 100
    jami = sum(f["otildi"] for f in fanlar.values())
    qold = sum(f["qoldirdi"] for f in fanlar.values())
    harakatlar = t.harakatlar.select_related("buyruq", "eski_guruh", "yangi_guruh").order_by("-buyruq__sana", "-id")
    ozgarishlar = AuditLog.objects.filter(obyekt_turi="Talaba", obyekt_id=str(t.pk))[:20]
    tengdosh = Talaba.objects.filter(guruh=t.guruh, holati__in=S.KONTINGENT).count()
    return render(request, "core/talaba_detail.html", {
        "t": t, "tab": tab, "harakatlar": harakatlar, "ozgarishlar": ozgarishlar,
        "fanlar": sorted(fanlar.values(), key=lambda f: f["foiz"]), "davomat_f": (jami - qold) * 100 / jami if jami else 100,
        "jami_dars": jami, "qoldirgan": qold, "sababli": sum(f["sababli"] for f in fanlar.values()),
        "songgi_qoldirish": qoldirilgan.order_by("-sana")[:10], "tengdosh": tengdosh,
        "muammolar": t.muammolar.exclude(holat=M.Holat.TASDIQLANGAN),
        "yosh": (timezone.localdate() - t.tugilgan_sana).days // 365,
    })


@login_required
def malumotnoma(request, pk):
    """O'qish joyidan ma'lumotnoma (PDF)."""
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    t = get_object_or_404(Talaba.objects.select_related("guruh__yonalish__kafedra__fakultet__dekan"), pk=pk)
    if "DejaVu" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("DejaVu", str(R.FONTS / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(R.FONTS / "DejaVuSans-Bold.ttf")))

    buf = io.BytesIO()
    margin = 22 * mm
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=20 * mm, bottomMargin=20 * mm,
        title="Ma'lumotnoma", author="UniBase",
    )
    # SimpleDocTemplate's standard frame has 6 points of padding on either side.
    width = doc.width - 12
    ink = colors.HexColor("#142947")
    muted = colors.HexColor("#4F5E72")
    line = colors.HexColor("#D6DEE8")
    tint = colors.HexColor("#F1F4F8")
    body = ParagraphStyle("CertificateBody", fontName="DejaVu", fontSize=10, leading=15, textColor=ink)
    label = ParagraphStyle("CertificateLabel", parent=body, fontName="DejaVu-Bold", fontSize=9, leading=13)
    value = ParagraphStyle("CertificateValue", parent=body, fontSize=9.5, leading=13)
    centered = ParagraphStyle("CertificateCenter", parent=label, alignment=TA_CENTER)
    title = ParagraphStyle("CertificateTitle", parent=centered, fontSize=21, leading=28)
    meta = ParagraphStyle("CertificateMeta", parent=value, textColor=muted)
    meta_right = ParagraphStyle("CertificateMetaRight", parent=meta, alignment=TA_RIGHT)

    settings = getattr(request, "sozlamalar", None)
    heading = settings.tizim_nomi if settings else "UniBase"
    y = t.guruh.yonalish
    faculty = y.kafedra.fakultet
    today = timezone.localdate()
    raqam = f"M-{today:%Y%m%d}-{t.pk}"
    rows = [
        ("F.I.Sh.", t.fish),
        ("Talaba ID", t.talaba_id),
        ("Tug'ilgan sana", f"{t.tugilgan_sana:%d.%m.%Y}"),
        ("Fakultet", faculty.nomi),
        ("Yo'nalish", f"{y.kod} — {y.nomi}"),
        ("Ta'lim darajasi / shakli", f"{y.get_daraja_display()}, {t.guruh.get_talim_shakli_display().lower()}"),
        ("Kurs / guruh", f"{t.guruh.kurs}-kurs, {t.guruh.nomi}"),
        ("To'lov turi", t.get_tolov_turi_display()),
        ("Holati", t.get_holati_display()),
        ("Ro'yxatga olingan", f"{t.royxatga_olingan:%d.%m.%Y}"),
    ]
    tbl = Table(
        [(Paragraph(escape(key), label), Paragraph(escape(str(val)), value)) for key, val in rows],
        colWidths=[width * .34, width * .66],
    )
    tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), .4, line),
        ("BACKGROUND", (0, 0), (0, -1), tint),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    details = Table([[
        Paragraph(f"Hujjat raqami: {raqam}", meta),
        Paragraph(f"Berilgan sana: {today:%d.%m.%Y}", meta_right),
    ]], colWidths=[width / 2, width / 2])
    details.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), .7, line),
        ("LEFTPADDING", (0, 0), (-1, 0), 0),
        ("RIGHTPADDING", (0, 0), (-1, 0), 0),
        ("TOPPADDING", (0, 0), (-1, 0), 7),
    ]))
    signature = Table([[
        Paragraph("Dekan", label), "", Paragraph(escape(str(faculty.dekan or "")), value),
    ]], colWidths=[width * .17, width * .28, width * .55])
    signature.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("LEFTPADDING", (0, 0), (0, 0), 0),
        ("LINEBELOW", (1, 0), (1, 0), .7, ink),
    ]))

    doc.build([
        Paragraph(escape(heading), centered),
        Spacer(1, 2 * mm),
        Paragraph("Universitet talabalar boshqaruv tizimi", ParagraphStyle(
            "CertificateSubtitle", parent=meta, alignment=TA_CENTER)),
        Spacer(1, 9 * mm),
        Paragraph("MA'LUMOTNOMA", title),
        Spacer(1, 4 * mm),
        details,
        Spacer(1, 7 * mm),
        Paragraph(
            f"Ushbu ma'lumotnoma <font name='DejaVu-Bold'>{escape(t.fish)}</font>ning universitetning "
            f"{escape(faculty.nomi)}da {t.guruh.kurs}-kurs talabasi sifatida tahsil olayotganini tasdiqlaydi.",
            body,
        ),
        Spacer(1, 5 * mm),
        tbl,
        Spacer(1, 7 * mm),
        Paragraph("Ma'lumotnoma talab qilingan joyga taqdim etish uchun berildi.", body),
        KeepTogether([Spacer(1, 11 * mm), signature, Spacer(1, 5 * mm), Paragraph("M.O'.", meta)]),
    ])
    audit.yoz("eksport", t, ozgarishlar={"hujjat": "Ma'lumotnoma", "raqam": raqam})
    resp = HttpResponse(buf.getvalue(), content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="malumotnoma_{t.talaba_id}.pdf"'
    return resp


# ---------------------------------------------------------------------------
# PWA (Mobile First)
# ---------------------------------------------------------------------------
def manifest(request):
    nom = getattr(getattr(request, "sozlamalar", None), "tizim_nomi", "UniBase")
    return JsonResponse({
        "name": f"{nom} — Universitet boshqaruv tizimi", "short_name": nom, "start_url": "/", "display": "standalone",
        "background_color": "#0d2752", "theme_color": "#1d66e0", "lang": "uz",
        "icons": [{"src": "/static/img/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}],
    })


def service_worker(request):
    js = """const C = "unibase-v1";
const SHELL = ["/static/css/app.css", "/static/js/app.js", "/static/vendor/chart.umd.min.js", "/static/img/icon.svg"];
self.addEventListener("install", e => e.waitUntil(caches.open(C).then(c => c.addAll(SHELL))));
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== C).map(k => caches.delete(k))))));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  if (u.pathname.startsWith("/static/")) {
    e.respondWith(caches.match(e.request).then(r => r || fetch(e.request).then(res => { const cp = res.clone(); caches.open(C).then(c => c.put(e.request, cp)); return res; })));
  } else {
    e.respondWith(fetch(e.request).catch(() => new Response("<h2 style='font-family:sans-serif;padding:24px'>Internet aloqasi yo'q. Qayta urinib ko'ring.</h2>", {headers: {"Content-Type": "text/html; charset=utf-8"}})));
  }
});"""
    return HttpResponse(js, content_type="application/javascript")
