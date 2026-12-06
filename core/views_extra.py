"""Ikkinchi bosqich sahifalari: Guruhlar, Kontingent, Hisobotlar, UniBase AI, Admin va sozlamalar."""
import gzip
import tempfile
import json
import time
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group, Permission, User
from django.contrib.sessions.models import Session
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection
from django.db.models import Count, Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import ai
from . import reports as R
from . import services as S
from .apps import ISHGA_TUSHGAN
from .forms import FoydalanuvchiForm, SozlamalarForm
from .middleware import _ip
from .models import (DarsJadvali, Fakultet, Guruh, Hisobot, KontingentArxivi, OquvYili, Talaba, TalabaHarakati,
                     TizimSozlamalari, Yonalish)
from .roles import ROLLAR, admin_kerak, foydalanuvchi_roli
from .views import _oldingi_yil, _page, _ruxsat_yoq, _tanlangan_yil

__all__ = ["guruhlar", "kontingent", "hisobotlar", "hisobot_yarat", "hisobot_korish", "hisobot_yuklash",
           "hisobotlar_barchasi", "admin_panel", "foydalanuvchi_form",
           "foydalanuvchi_holat", "foydalanuvchi_delete", "sozlamalar_saqlash", "zaxira_yarat", "zaxira_yuklash"]

FAN_RANG = ["blue", "green", "violet", "orange", "cyan", "pink"]
OYLAR = ["Yan", "Fev", "Mar", "Apr", "May", "Iyun", "Iyul", "Avg", "Sen", "Okt", "Noy", "Dek"]
def zaxira_dir():
    """Har safar sozlamalardan olinadi (testlarda MEDIA_ROOT almashtirilganda ham to'g'ri ishlaydi)."""
    return Path(settings.UNIBASE_BACKUP_DIR) if settings.UNIBASE_BACKUP_DIR else Path(settings.MEDIA_ROOT) / "zaxira"


def _foiz(a, b):
    return (a - b) * 100 / b if b else None


# ---------------------------------------------------------------------------
# Guruhlar
# ---------------------------------------------------------------------------
@login_required
def guruhlar(request):
    g = request.GET
    qs = Guruh.objects.select_related("yonalish__kafedra__fakultet", "kurator").annotate(
        talabalar_soni=Count("talabalar", filter=Q(talabalar__holati__in=S.KONTINGENT))).order_by("nomi")
    if v := g.get("fakultet"):
        qs = qs.filter(yonalish__kafedra__fakultet_id=v)
    if v := g.get("kurs"):
        qs = qs.filter(kurs=v)
    if v := g.get("q", "").strip():
        qs = qs.filter(Q(nomi__icontains=v) | Q(yonalish__nomi__icontains=v))
    hammasi = Guruh.objects.annotate(n=Count("talabalar", filter=Q(talabalar__holati__in=S.KONTINGENT)))
    jami = hammasi.count()
    faol = hammasi.filter(n__gt=0).count()
    page = _page(request, qs)

    # Tanlangan guruhning haftalik dars jadvali
    tanlangan = Guruh.objects.filter(pk=g.get("g")).first() or (page.object_list[0] if page.object_list else None)
    jadval = []
    if tanlangan:
        darslar = {(d.hafta_kuni, d.para): d for d in
                   DarsJadvali.objects.filter(guruh=tanlangan).select_related("fan", "oqituvchi")}
        for para, vaqt in DarsJadvali.PARA_VAQTI.items():
            jadval.append((vaqt, [(darslar.get((k, para)), FAN_RANG[darslar[(k, para)].fan_id % len(FAN_RANG)]
                                   if (k, para) in darslar else "") for k in range(1, 7)]))
    dv_jami, dv_qold = R.davomat_statistikasi(qs.model.objects.filter(pk__in=qs.values("pk")))
    ctx = {
        "page": page, "topildi": page.paginator.count,
        "jami": jami, "faol": faol, "faol_f": faol * 100 / jami if jami else 0,
        "ortacha": S.kontingent_qs().count() / faol if faol else 0,
        "kuratorlar": Guruh.objects.exclude(kurator=None).values("kurator").distinct().count(),
        "fakultetlar": Fakultet.objects.all(), "kurslar": range(1, 6),
        "tanlangan": tanlangan, "jadval": jadval, "kunlar": DarsJadvali.Kun.labels,
        "guruh_royxati": Guruh.objects.order_by("nomi").values_list("pk", "nomi"),
        "dv_qatnashgan": dv_jami - dv_qold, "dv_qoldirilgan": dv_qold,
        "dv_f": (dv_jami - dv_qold) * 100 / dv_jami if dv_jami else 0,
        "dv_q_f": dv_qold * 100 / dv_jami if dv_jami else 0,
    }
    return render(request, "core/guruhlar.html", ctx)


# ---------------------------------------------------------------------------
# Kontingent (tahliliy sahifa)
# ---------------------------------------------------------------------------
def _korsatkich(yil, fakultet=None, shakl=None):
    """O'quv yili bo'yicha asosiy ko'rsatkichlar: joriy yil — jonli, o'tgan yillar — arxivdan."""
    if yil is None:
        return None
    if yil.joriy:
        tq = S.kontingent_qs()
        hq = TalabaHarakati.objects.filter(buyruq__oquv_yili=yil)
        if fakultet:
            tq = tq.filter(guruh__yonalish__kafedra__fakultet=fakultet)
            hq = hq.filter(talaba__guruh__yonalish__kafedra__fakultet=fakultet)
        if shakl:
            tq = tq.filter(guruh__talim_shakli=shakl)
            hq = hq.filter(talaba__guruh__talim_shakli=shakl)
        t = dict(hq.values_list("buyruq__turi").annotate(n=Count("id")))
        return {"jami": tq.count(), "qabul": t.get("qabul", 0), "bitirgan": t.get("bitirish", 0),
                "tatil": t.get("tatil", 0), "kochirilgan": t.get("guruh", 0) + t.get("otkazish", 0),
                "chetlatilgan": t.get("chetlatish", 0)}
    a = KontingentArxivi.objects.filter(oquv_yili=yil)
    if fakultet:
        a = a.filter(fakultet=fakultet)
    s = lambda f: sum(a.values_list(f, flat=True))  # noqa: E731
    return {"jami": s("talabalar_soni"), "qabul": s("qabul_soni"), "bitirgan": s("bitirgan_soni"),
            "tatil": s("tatil_soni"), "kochirilgan": s("kochirilgan_soni"), "chetlatilgan": s("chetlatilgan_soni")}


def _oylik_dinamika(yil):
    """Joriy o'quv yilidagi har oy oxiridagi kontingent: K(t) = K(hozir) − kirganlar(t..hozir) + chiqqanlar(t..hozir)."""
    bugun = timezone.localdate()
    hozir = S.kontingent_qs().count()
    hq = TalabaHarakati.objects.filter(buyruq__oquv_yili=yil)
    kirish = list(hq.filter(buyruq__turi__in=["qabul", "tiklash"]).values_list("buyruq__sana", flat=True))
    chiqish = list(hq.filter(buyruq__turi__in=["chetlatish", "bitirish"]).values_list("buyruq__sana", flat=True))
    lab, dat = [], []
    oy = date(yil.boshlanish.year, yil.boshlanish.month, 1)
    while oy <= min(bugun, yil.tugash):
        keyingi = date(oy.year + (oy.month == 12), oy.month % 12 + 1, 1)
        t = min(keyingi - timedelta(days=1), bugun)
        k = hozir - sum(1 for d in kirish if d > t) + sum(1 for d in chiqish if d > t)
        lab.append(OYLAR[oy.month - 1])
        dat.append(k)
        oy = keyingi
    return lab, dat


@login_required
def kontingent(request):
    yil = _tanlangan_yil(request)
    oldingi = _oldingi_yil(yil)
    k, ok = _korsatkich(yil), _korsatkich(oldingi)
    kartalar = []
    for key, nom, ikonka, rang, art in [
            ("jami", "Jami talabalar", "users", "blue", "cap"), ("qabul", "Yangi qabul", "user-plus", "green", "user-plus"),
            ("bitirgan", "Bitirganlar", "cap", "orange", "cap"), ("tatil", "Akademik ta'til", "briefcase", "violet", "calendar"),
            ("kochirilgan", "Ko'chirilganlar", "swap", "cyan", "swap"),
            ("chetlatilgan", "O'qishdan chetlashtirilgan", "x-circle", "red", "shield")]:
        # Joriy yil hali tugamagan: yil davomidagi oqimlarni (ta'til, ko'chirish...) to'liq yil bilan
        # solishtirish noto'g'ri bo'ladi, shuning uchun ular uchun foiz ko'rsatilmaydi.
        toliq = not yil.joriy or key in ("jami", "qabul")
        kartalar.append({"nom": nom, "qiymat": k[key], "osish": _foiz(k[key], ok[key]) if ok and toliq else None,
                         "izoh": "" if toliq else ("o'quv yili yakunida" if key == "bitirgan" else "joriy yil davomida"),
                         "ikonka": ikonka, "rang": rang, "art": art})

    # Dinamika: oylik (joriy yil) yoki yillik
    din = request.GET.get("din") or ("oylik" if yil.joriy else "yillik")
    if din == "oylik" and yil.joriy:
        d_lab, d_dat = _oylik_dinamika(yil)
    else:
        din = "yillik"
        yillar = OquvYili.objects.filter(boshlanish__lte=yil.boshlanish).order_by("boshlanish")
        d_lab = [y.nomi for y in yillar]
        d_dat = [_korsatkich(y)["jami"] for y in yillar]

    # Ta'lim shakli bo'yicha (oxirgi 5 yil)
    shakl_yil = list(OquvYili.objects.filter(boshlanish__lte=yil.boshlanish).order_by("-boshlanish")[:5])[::-1]
    sh = {"labels": [], "kunduzgi": [], "sirtqi": [], "kechki": []}
    for y in shakl_yil:
        if y.joriy:
            c = dict(S.kontingent_qs().values_list("guruh__talim_shakli").annotate(n=Count("id")))
            ku, si, ke = c.get("kunduzgi", 0), c.get("sirtqi", 0), c.get("kechki", 0)
        else:
            a = KontingentArxivi.objects.filter(oquv_yili=y)
            si, ke = sum(a.values_list("sirtqi_soni", flat=True)), sum(a.values_list("kechki_soni", flat=True))
            ku = sum(a.values_list("talabalar_soni", flat=True)) - si - ke
        sh["labels"].append(y.nomi)
        sh["kunduzgi"].append(ku)
        sh["sirtqi"].append(si)
        sh["kechki"].append(ke)

    # Taqsimot donut: joriy yil — yo'nalishlar (top 6 + boshqa), o'tgan yillar — fakultetlar
    if yil.joriy:
        taqs = list(S.kontingent_qs().values_list("guruh__yonalish__kafedra__fakultet__qisqa_nomi").annotate(n=Count("id"))
                    .order_by("guruh__yonalish__kafedra__fakultet_id"))
        taqs_sarlavha = "Fakultetlar kesimida taqsimot"
    else:
        taqs = [(a.fakultet.qisqa_nomi, a.talabalar_soni) for a in
                KontingentArxivi.objects.filter(oquv_yili=yil).select_related("fakultet").order_by("fakultet_id")]
        taqs_sarlavha = "Fakultetlar kesimida taqsimot"
    taqs_jami = sum(n for _, n in taqs) or 1

    # Fakultet va yo'nalishlar jadvali
    shakl = request.GET.get("shakl", "")
    shakl = shakl if shakl in ("kunduzgi", "sirtqi", "kechki") else ""
    jadval = []
    if yil.joriy:
        tq = S.kontingent_qs()
        hq = TalabaHarakati.objects.filter(buyruq__oquv_yili=yil)
        if shakl:
            tq, hq = tq.filter(guruh__talim_shakli=shakl), hq.filter(talaba__guruh__talim_shakli=shakl)
        jami_y = dict(tq.values_list("guruh__yonalish_id").annotate(n=Count("id")))
        har = {}
        for yid, turi, n in hq.values_list("talaba__guruh__yonalish_id", "buyruq__turi").annotate(n=Count("id")):
            har.setdefault(yid, {})[turi] = n

        def qator(ids):
            r = {"jami": sum(jami_y.get(i, 0) for i in ids)}
            t = lambda *ks: sum(har.get(i, {}).get(x, 0) for i in ids for x in ks)  # noqa: E731
            r.update(qabul=t("qabul"), bitirgan=t("bitirish"), tatil=t("tatil"), kochirilgan=t("guruh", "otkazish"),
                     chetlatilgan=t("chetlatish"))
            boshi = r["jami"] - r["qabul"] + r["chetlatilgan"] + r["bitirgan"]
            r["osish"] = _foiz(r["jami"], boshi)
            return r

        yon = {}
        for y in Yonalish.objects.select_related("kafedra").order_by("id"):
            yon.setdefault(y.kafedra.fakultet_id, []).append(y)
        for i, f in enumerate(Fakultet.objects.order_by("id"), 1):
            ys = [y for y in yon.get(f.id, []) if jami_y.get(y.id)]
            ys.sort(key=lambda y: -jami_y.get(y.id, 0))
            jadval.append({"n": i, "nomi": f.nomi, "r": qator([y.id for y in yon.get(f.id, [])]),
                           "bolalar": [{"n": f"{i}.{j}", "nomi": y.nomi, "r": qator([y.id])} for j, y in enumerate(ys, 1)]})
        jami_qator = qator(list(jami_y.keys()) + [k for k in har if k not in jami_y])
    else:
        for i, f in enumerate(Fakultet.objects.order_by("id"), 1):
            r = _korsatkich(yil, f)
            o = _korsatkich(oldingi, f) if oldingi else None
            r["osish"] = _foiz(r["jami"], o["jami"]) if o else None
            jadval.append({"n": i, "nomi": f.nomi, "r": r, "bolalar": []})
        jami_qator = dict(k, osish=_foiz(k["jami"], ok["jami"]) if ok else None)

    # Asosiy kesimlar (joriy holat)
    kq = S.kontingent_qs()
    jins = dict(kq.values_list("jins").annotate(n=Count("id")))
    shakl_c = dict(kq.values_list("guruh__talim_shakli").annotate(n=Count("id")))
    status = dict(Talaba.objects.values_list("holati").annotate(n=Count("id")))
    ctx = {
        "kartalar": kartalar, "din": din, "shakl": shakl, "jadval": jadval, "jami_qator": jami_qator,
        "joriy": yil.joriy, "taqs": [(a, n, n * 100 / taqs_jami) for a, n in taqs], "taqs_jami": sum(n for _, n in taqs),
        "taqs_sarlavha": taqs_sarlavha,
        "kq_jami": kq.count(), "status_jami": sum(status.values()),
        "jins": [("Erkaklar", jins.get("E", 0)), ("Ayollar", jins.get("A", 0))],
        "shakllar": [("Kunduzgi", shakl_c.get("kunduzgi", 0)), ("Sirtqi", shakl_c.get("sirtqi", 0)),
                     ("Kechki", shakl_c.get("kechki", 0))],
        "statuslar": [(v, status.get(k, 0)) for k, v in Talaba.Holati.choices],
        "ch": json.dumps({
            "din": {"labels": d_lab, "data": d_dat}, "shakl": sh,
            "taqs": {"labels": [a for a, _ in taqs], "data": [n for _, n in taqs]},
            "jins": [jins.get("E", 0), jins.get("A", 0)],
            "shakllar": [shakl_c.get("kunduzgi", 0), shakl_c.get("sirtqi", 0), shakl_c.get("kechki", 0)],
            "status": [status.get(k, 0) for k, _ in Talaba.Holati.choices],
        }),
    }
    return render(request, "core/kontingent.html", ctx)


# ---------------------------------------------------------------------------
# Hisobotlar
# ---------------------------------------------------------------------------
@login_required
def hisobotlar(request):
    hq = Hisobot.objects.select_related("muallif")
    bugun = timezone.now()
    oxirgi30 = hq.filter(yaratilgan__gte=bugun - timedelta(days=30)).count()
    oldingi30 = hq.filter(yaratilgan__lt=bugun - timedelta(days=30), yaratilgan__gte=bugun - timedelta(days=60)).count()
    yil = _tanlangan_yil(request)
    ctx = {
        "shablonlar": len(Hisobot.Turi.choices), "yaratilgan": hq.count(),
        "osish": _foiz(oxirgi30, oldingi30),
        "bu_oy": hq.filter(yaratilgan__year=bugun.year, yaratilgan__month=bugun.month).count(),
        "oxirgi": hq.first(),
        "songgi": hq[:5],
        "yillar": OquvYili.objects.order_by("-boshlanish"), "tanlangan": yil,
        "fakultetlar": Fakultet.objects.all(), "guruhlar": Guruh.objects.order_by("nomi").values_list("pk", "nomi"),
        "statuslar": R.STATUSLAR, "turlar": Hisobot.Turi.choices,
        "turi": request.GET.get("turi", "kontingent"),
    }
    return render(request, "core/hisobotlar.html", ctx)


@require_POST
@login_required
def hisobot_yarat(request):
    if r := _ruxsat_yoq(request, "core.add_hisobot"):
        return r
    turi = request.POST.get("turi")
    fmt = request.POST.get("format")
    if turi not in dict(Hisobot.Turi.choices) or fmt not in ("pdf", "xlsx"):
        raise Http404
    h = R.yarat(turi, fmt, request.POST, request.user)
    return FileResponse(h.fayl.open("rb"), as_attachment=True, filename=Path(h.fayl.name).name)


@login_required
def hisobot_korish(request):
    """Oldindan ko'rish: ?json=1 — konstruktor uchun qisqa ma'lumot, aks holda to'liq HTML jadval."""
    p = R.parametrlar(request.GET)
    if request.GET.get("json"):
        if p["yil"].joriy:
            qs = R.talabalar_qs(dict(p, status=""))
            if p["status"] not in ("", "hammasi"):
                qs = R.talabalar_qs(p)
            fak = list(qs.values_list("guruh__yonalish__kafedra__fakultet__qisqa_nomi")
                       .annotate(n=Count("id")).order_by("guruh__yonalish__kafedra__fakultet_id"))
            base = R.talabalar_qs(dict(p, status="hammasi"))
            jami = base.filter(holati__in=S.KONTINGENT).count()
            faol = base.filter(holati="faol").count()
            tatil = base.filter(holati="tatilda").count()
        else:
            a = KontingentArxivi.objects.filter(oquv_yili=p["yil"]).select_related("fakultet").order_by("fakultet_id")
            if p["fakultet"]:
                a = a.filter(fakultet=p["fakultet"])
            fak = [(x.fakultet.qisqa_nomi, x.talabalar_soni) for x in a]
            jami = sum(n for _, n in fak)
            tatil = sum(x.tatil_soni for x in a)
            faol = jami - tatil
        return JsonResponse({"labels": [a for a, _ in fak], "data": [n for _, n in fak],
                             "jami": jami, "faol": faol, "tatil": tatil})
    turi = request.GET.get("turi", "kontingent")
    if turi not in dict(Hisobot.Turi.choices):
        turi = "kontingent"
    d = R.tayyorla(turi, p)
    limit = 500
    return render(request, "core/hisobot_korish.html", {
        "d": d, "rows": [[v.strftime("%d.%m.%Y") if isinstance(v, date) else v for v in r] for r in d["rows"][:limit]], "kesildi": max(0, len(d["rows"]) - limit),
        "meta": R.filtr_matni(p), "qs": request.GET.urlencode(), "turi": turi})


@login_required
def hisobot_yuklash(request, pk):
    h = get_object_or_404(Hisobot, pk=pk)
    if not h.fayl or not h.fayl.storage.exists(h.fayl.name):
        messages.error(request, "Hisobot fayli topilmadi.")
        return redirect("hisobotlar")
    return FileResponse(h.fayl.open("rb"), as_attachment=True, filename=Path(h.fayl.name).name)


@login_required
def hisobotlar_barchasi(request):
    return render(request, "core/hisobotlar_barchasi.html",
                  {"page": _page(request, Hisobot.objects.select_related("muallif"), 25)})


# ---------------------------------------------------------------------------
# UniBase AI
# ---------------------------------------------------------------------------
@login_required
def ai_sahifa(request):
    tarix = request.session.get("ai_tarix", [])
    fak_id = tarix[-1]["javob"].get("fakultet") if tarix else Fakultet.objects.filter(kod="IT").values_list("pk", flat=True).first()
    k = ai.kontekst(Fakultet.objects.filter(pk=fak_id).first())
    return render(request, "core/ai.html", {"tarix": tarix, "k": k, "k_json": json.dumps(k),
                                            "tezkor": ai.TEZKOR, "qoshimcha": ai.QOSHIMCHA,
                                            "joriy_yil": OquvYili.objects.filter(joriy=True).first()})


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
    j = ai.javob(savol)
    j["vaqt_ms"] = round((time.perf_counter() - t0) * 1000)
    fak = Fakultet.objects.filter(pk=j.get("fakultet")).first()
    k = ai.kontekst(fak) if fak or not request.session.get("ai_tarix") else None
    soat = timezone.localtime().strftime("%H:%M")
    tarix = request.session.get("ai_tarix", [])
    tarix.append({"savol": savol, "javob": j, "soat": soat})
    request.session["ai_tarix"] = tarix[-30:]
    return JsonResponse({"javob": j, "soat": soat, "kontekst": k})


@require_POST
@login_required
def ai_tozalash(request):
    request.session["ai_tarix"] = []
    return redirect("ai")


# ---------------------------------------------------------------------------
# Admin va sozlamalar
# ---------------------------------------------------------------------------
def _zaxiralar():
    if not zaxira_dir().exists():
        return []
    return sorted(zaxira_dir().glob("*.json.gz"), key=lambda p: p.stat().st_mtime, reverse=True)


def _hajm(n):
    for b in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {b}".replace(".", ",")
        n /= 1024
    return f"{n:.1f} TB"


@login_required
@admin_kerak
def admin_panel(request, form=None):
    users = User.objects.prefetch_related("groups").order_by("-is_superuser", "-last_login")
    rol = request.GET.get("rol")
    if rol == "Administrator":
        users = users.filter(Q(is_superuser=True) | Q(groups__name=rol)).distinct()
    elif rol:
        users = users.filter(groups__name=rol)
    hammasi = User.objects.count()
    yangi = User.objects.filter(date_joined__gte=timezone.now() - timedelta(days=30)).count()
    rollar = []
    for nom, r in ROLLAR.items():
        n = User.objects.filter(groups__name=nom).count() + (User.objects.filter(is_superuser=True).exclude(groups__name=nom).count()
                                                             if nom == "Administrator" else 0)
        rollar.append({"nomi": nom, "soni": n, **r})
    t0 = time.perf_counter()
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
        db_ok = True
    except Exception:
        db_ok = False
    ping = (time.perf_counter() - t0) * 1000
    ish = int(time.time() - ISHGA_TUSHGAN)
    zx = _zaxiralar()
    page = _page(request, users, 5)
    for u in page:
        u.rol = foydalanuvchi_roli(u)
    ctx = {
        "page": page, "rol": rol, "foydalanuvchilar": hammasi,
        "osish": _foiz(hammasi, hammasi - yangi) if hammasi - yangi else None,
        "rollar_soni": Group.objects.count(), "ruxsatlar": Permission.objects.count(),
        "sessiyalar": Session.objects.filter(expire_date__gt=timezone.now()).count(),
        "db_ok": db_ok, "ping": ping, "db_turi": connection.vendor.capitalize(),
        "ishlash": f"{ish // 86400} kun {ish % 86400 // 3600} soat {ish % 3600 // 60} daq" if ish >= 86400
        else f"{ish // 3600} soat {ish % 3600 // 60} daq",
        "zaxira_doimiy": bool(settings.UNIBASE_BACKUP_DIR),
        "zaxira": zx[0] if zx else None,
        "zaxira_vaqt": timezone.datetime.fromtimestamp(zx[0].stat().st_mtime, tz=timezone.get_current_timezone()) if zx else None,
        "zaxira_hajm": _hajm(zx[0].stat().st_size) if zx else None, "zaxira_soni": len(zx),
        "rollar": rollar, "sf": form if form is not None else SozlamalarForm(instance=TizimSozlamalari.ol()),
    }
    return render(request, "core/admin_panel.html", ctx)


@login_required
@admin_kerak
def foydalanuvchi_form(request, pk=None):
    obj = get_object_or_404(User, pk=pk) if pk else None
    form = FoydalanuvchiForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        try:
            u = form.save()
        except IntegrityError:
            form.add_error(None, "Saqlab bo‘lmadi: login yoki Talaba ID boshqa akkauntga band bo‘lishi mumkin.")
        else:
            messages.success(request, f"Foydalanuvchi «{u.username}» saqlandi.")
            return redirect("admin_panel")
    return render(request, "core/form.html", {"form": form, "obj": obj, "ikonka": "user-plus", "orqaga": "admin_panel",
                                              "sarlavha": "Foydalanuvchini tahrirlash" if obj else "Yangi foydalanuvchi"})


@require_POST
@login_required
@admin_kerak
def foydalanuvchi_holat(request, pk):
    u = get_object_or_404(User, pk=pk)
    if u == request.user:
        messages.error(request, "O'zingizni faolsizlantira olmaysiz.")
    else:
        u.is_active = not u.is_active
        u.save(update_fields=["is_active"])
        messages.success(request, f"«{u.username}» {'faollashtirildi' if u.is_active else 'faolsizlantirildi'}.")
    return redirect("admin_panel")


@require_POST
@login_required
@admin_kerak
def foydalanuvchi_delete(request, pk):
    u = get_object_or_404(User, pk=pk)
    if u == request.user or u.is_superuser:
        messages.error(request, "Bu foydalanuvchini o'chirib bo'lmaydi.")
    else:
        u.delete()
        messages.success(request, f"«{u.username}» o'chirildi.")
    return redirect("admin_panel")


@require_POST
@login_required
@admin_kerak
def sozlamalar_saqlash(request):
    form = SozlamalarForm(request.POST, instance=TizimSozlamalari.ol())
    if form.is_valid():
        if form.cleaned_data["ip_cheklov"]:
            allowed = set(form.cleaned_data["ruxsat_ip"].splitlines()) | {"127.0.0.1", "::1"}
            if _ip(request) not in allowed:
                form.add_error("ruxsat_ip", "Joriy IP manzilingizni ham ro‘yxatga qo‘shing.")
        if not form.errors:
            form.save()
            messages.success(request, "Sozlamalar saqlandi.")
            return redirect(reverse("admin_panel") + "#umumiy")
    return admin_panel(request, form=form)


@require_POST
@login_required
@admin_kerak
def zaxira_yarat(request):
    directory = zaxira_dir()
    filename = f"unibase_{timezone.localtime():%Y%m%d_%H%M%S_%f}.json.gz"
    target = directory / filename
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as staging:
            draft = Path(staging) / filename
            with gzip.open(draft, "wt", encoding="utf-8") as output:
                call_command("dumpdata", "core", "auth.user", "auth.group", natural_foreign=True, stdout=output)
            draft.replace(target)
    except (OSError, CommandError):
        messages.error(request, "Zaxira nusxasini yaratib bo‘lmadi.")
        return redirect(reverse("admin_panel") + "#zaxira")

    try:
        for old in _zaxiralar()[10:]:
            old.unlink(missing_ok=True)
    except OSError:
        messages.warning(request, "Zaxira yaratildi, eski nusxalarni tozalash yakunlanmadi.")
    messages.success(request, f"Zaxira nusxa yaratildi: {target.name} ({_hajm(target.stat().st_size)}).")
    return redirect(reverse("admin_panel") + "#zaxira")


@login_required
@admin_kerak
def zaxira_yuklash(request):
    zx = _zaxiralar()
    if not zx:
        raise Http404
    return FileResponse(open(zx[0], "rb"), as_attachment=True, filename=zx[0].name)
