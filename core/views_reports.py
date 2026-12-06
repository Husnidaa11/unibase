"""Smart Reports: parametrli kontingent hisoboti, saqlangan / avtomatik hisobotlar va shablonlar."""
import json
from datetime import date, datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.core.files.base import ContentFile
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import audit
from . import reports as R
from . import services as S
from .models import Fakultet, Guruh, Hisobot, KontingentArxivi, OquvYili, RejaHisobot, Talaba, TalabaHarakati, Yonalish
from .views import _excel, _page, _ruxsat_yoq

__all__ = ["smart_reports", "reja_qosh", "reja_holat", "reja_ochir", "reja_bajar"]

OY = ["Yan", "Fev", "Mar", "Apr", "May", "Iyun", "Iyul", "Avg", "Sen", "Okt", "Noy", "Dek"]


def _sana(v, default):
    try:
        return date.fromisoformat(v)
    except (TypeError, ValueError):
        return default


def parametrlar(g):
    yil = OquvYili.objects.filter(joriy=True).first()
    today = timezone.localdate()
    start = yil.boshlanish - timedelta(days=15) if yil else today.replace(month=1, day=1)
    end = min(yil.tugash, today) if yil else today

    def pk(name):
        try:
            value = int(g.get(name) or 0)
        except (TypeError, ValueError):
            return 0
        return value if 0 < value <= 2**63 - 1 else 0

    faculty = Fakultet.objects.filter(pk=pk("fakultet")).first()
    directions = Yonalish.objects.all()
    if faculty:
        directions = directions.filter(kafedra__fakultet=faculty)
    dan = _sana(g.get("dan"), start)
    gacha = _sana(g.get("gacha"), end)
    return {
        "fakultet": faculty,
        "kurs": g.get("kurs", "") if g.get("kurs", "") in ("1", "2", "3", "4", "5", "mag") else "",
        "yonalish": directions.filter(pk=pk("yonalish")).first(),
        "shakl": g.get("shakl", "") if g.get("shakl", "") in ("kunduzgi", "sirtqi", "kechki") else "",
        "dan": min(dan, gacha),
        "gacha": max(dan, gacha),
    }


def _talaba_filtrlari(qs, p):
    if p["fakultet"]:
        qs = qs.filter(guruh__yonalish__kafedra__fakultet=p["fakultet"])
    if p["yonalish"]:
        qs = qs.filter(guruh__yonalish=p["yonalish"])
    if p["kurs"] == "mag":
        qs = qs.filter(guruh__yonalish__daraja="magistratura")
    elif p["kurs"]:
        qs = qs.filter(guruh__kurs=p["kurs"], guruh__yonalish__daraja="bakalavr")
    if p["shakl"]:
        qs = qs.filter(guruh__talim_shakli=p["shakl"])
    return qs


def talabalar(p, sana=None):
    return _talaba_filtrlari(Talaba.objects.filter(holati__in=S.KONTINGENT), p)


def kontingent_sanada(p, sana):
    """K(sana) = K(hozir) − (sana dan keyin kirganlar) + (sana dan keyin chiqqanlar), filtrlar hisobga olinadi."""
    hozir = talabalar(p).count()
    base = _talaba_filtrlari(Talaba.objects.all(), p)
    h = TalabaHarakati.objects.filter(talaba__in=base, buyruq__sana__gt=sana)
    kirdi = h.filter(buyruq__turi__in=["qabul", "tiklash"]).count()
    chiqdi = h.filter(buyruq__turi__in=["chetlatish", "bitirish"]).count()
    return max(0, hozir - kirdi + chiqdi)


def hisobot_jadvali(p, qs):
    """Fakultet × yo'nalish × kurs kesimida: guruhlar soni, talabalar, grant/kontrakt, erkak/ayol, ulush."""
    rows = (qs.values("guruh__yonalish__kafedra__fakultet__nomi", "guruh__yonalish__nomi", "guruh__yonalish__daraja", "guruh__kurs")
            .annotate(n=Count("id"), gsoni=Count("guruh", distinct=True), grant=Count("id", filter=Q(tolov_turi="grant")),
                      erkak=Count("id", filter=Q(jins="E")))
            .order_by("guruh__yonalish__kafedra__fakultet_id", "-n"))
    jami = sum(r["n"] for r in rows) or 1
    out = []
    for r in rows:
        kurs = "Magistratura" if r["guruh__yonalish__daraja"] == "magistratura" else f"{r['guruh__kurs']}-kurs"
        out.append({"fakultet": r["guruh__yonalish__kafedra__fakultet__nomi"], "yonalish": r["guruh__yonalish__nomi"], "kurs": kurs,
                    "guruh": r["gsoni"], "n": r["n"], "grant": r["grant"], "kontrakt": r["n"] - r["grant"], "erkak": r["erkak"],
                    "ayol": r["n"] - r["erkak"], "ulush": r["n"] * 100 / jami})
    return out


@login_required
def smart_reports(request):
    tab = request.GET.get("tab", "yarat")
    if tab not in ("yarat", "saqlangan", "avto", "shablon"):
        tab = "yarat"
    p = parametrlar(request.GET)
    qs = talabalar(p)
    jami = qs.count()
    grant = qs.filter(tolov_turi="grant").count()
    erkak = qs.filter(jins="E").count()
    bosh = kontingent_sanada(p, p["dan"])
    davr_h = TalabaHarakati.objects.filter(talaba__in=_talaba_filtrlari(Talaba.objects.all(), p), buyruq__sana__range=(p["dan"], p["gacha"]))
    qabul = davr_h.filter(buyruq__turi="qabul").count()
    jadval = hisobot_jadvali(p, qs)

    if request.GET.get("eksport") in ("xlsx", "pdf"):
        fmt = request.GET["eksport"]
        headers = ["№", "Fakultet", "Yo'nalish", "Kurs", "Guruhlar soni", "Talabalar soni",
                   "Grant", "Kontrakt", "Erkak", "Ayol", "Ulush, %"]
        rows = [(i, r["fakultet"], r["yonalish"], r["kurs"], r["guruh"], r["n"], r["grant"], r["kontrakt"], r["erkak"],
                 r["ayol"], round(r["ulush"], 1)) for i, r in enumerate(jadval, 1)]
        total = ("", "JAMI", "", "", sum(r["guruh"] for r in jadval), jami, grant, jami - grant,
                 erkak, jami - erkak, 100 if jami else 0)
        if fmt == "xlsx":
            audit.yoz("eksport", obyekt_turi="Hisobot", obyekt="Smart Reports (Excel)")
            return _excel("smart_report.xlsx", "Kontingent", headers, rows + [total], _sarlavha(p))
        report = {"sarlavha": "Talabalar kontingenti", "head": headers, "rows": rows, "jami": total,
                  "pdf_widths": (26, 94, 146, 54, 52, 62, 48, 55, 48, 48, 50)}
        content = R.pdf(report, _sarlavha(p))
        params = {"fakultet": p["fakultet"].pk if p["fakultet"] else None,
                  "yonalish": p["yonalish"].pk if p["yonalish"] else None, "kurs": p["kurs"], "shakl": p["shakl"],
                  "dan": p["dan"].isoformat(), "gacha": p["gacha"].isoformat()}
        saved = Hisobot(nomi=report["sarlavha"], turi="kontingent", format="pdf",
                        muallif=request.user, parametrlar=params)
        filename = f"smart_report_{timezone.localtime():%Y%m%d_%H%M%S}.pdf"
        saved.fayl.save(filename, ContentFile(content))
        audit.yoz("eksport", obyekt_turi="Hisobot", obyekt="Smart Reports (PDF)")
        return FileResponse(saved.fayl.open("rb"), as_attachment=True, filename=filename)

    # Ta'lim shakli bo'yicha
    shakl = dict(qs.values_list("guruh__talim_shakli").annotate(n=Count("id")))
    # Kurslar bo'yicha (bakalavr kurslari + magistratura)
    kurs = dict(qs.filter(guruh__yonalish__daraja="bakalavr").values_list("guruh__kurs").annotate(n=Count("id")))
    mag = qs.filter(guruh__yonalish__daraja="magistratura").count()
    kurs_l = [f"{k}-kurs" for k in sorted(kurs)] + (["Magistratura"] if mag else [])
    kurs_d = [kurs[k] for k in sorted(kurs)] + ([mag] if mag else [])
    # Oylik dinamika (davr ichida)
    oylar, din = [], []
    oy = date(p["dan"].year, p["dan"].month, 1)
    while oy <= p["gacha"] and len(oylar) < 24:
        keyingi = date(oy.year + (oy.month == 12), oy.month % 12 + 1, 1) if oy.year < 9999 or oy.month < 12 else None
        oylar.append(OY[oy.month - 1])
        sana = min(keyingi - timedelta(days=1), p["gacha"]) if keyingi else p["gacha"]
        din.append(kontingent_sanada(p, sana))
        if not keyingi:
            break
        oy = keyingi

    def foiz(a):
        return a * 100 / jami if jami else 0
    ctx = {
        "tab": tab, "p": p, "jami": jami, "grant": grant, "kontrakt": jami - grant, "erkak": erkak, "ayol": jami - erkak,
        "osish": (jami - bosh) * 100 / bosh if bosh else None, "qabul": qabul,
        "grant_f": foiz(grant), "kontrakt_f": foiz(jami - grant), "erkak_f": foiz(erkak), "ayol_f": foiz(jami - erkak),
        "page": _page(request, jadval, 10), "guruh_jami": sum(r["guruh"] for r in jadval),
        "shakllar": [(v, shakl.get(k, 0), foiz(shakl.get(k, 0))) for k, v in Guruh.TalimShakli.choices],
        "fakultetlar": Fakultet.objects.all(),
        "yonalishlar": Yonalish.objects.filter(kafedra__fakultet=p["fakultet"]) if p["fakultet"] else Yonalish.objects.all(),
        "ch": json.dumps({"shakl": [shakl.get(k, 0) for k, _ in Guruh.TalimShakli.choices], "kurs_l": kurs_l, "kurs_d": kurs_d,
                          "oylar": oylar, "din": din}),
        "saqlangan": Hisobot.objects.select_related("muallif")[:50] if tab == "saqlangan" else None,
        "rejalar": RejaHisobot.objects.select_related("muallif") if tab == "avto" else None,
        "turlar": Hisobot.Turi.choices, "davrlar": RejaHisobot.Davr.choices,
        "shablonlar": SHABLONLAR,
    }
    return render(request, "core/smart_reports.html", ctx)


SHABLONLAR = [
    ("kontingent", "Kontingent hisoboti", "Fakultet × kurs × to'lov turi kesimida talabalar soni", "bars"),
    ("fakultet", "Fakultetlar kesimida", "Kafedralar, yo'nalishlar, guruhlar va talabalar ulushi", "landmark"),
    ("status", "Statuslar bo'yicha", "Faol, ta'tilda, chetlatilgan va bitirgan talabalar", "activity2"),
    ("guruh", "Guruhlar to'ldirilishi", "Har bir guruhdagi talabalar va me'yorga nisbatan to'ldirilish", "group"),
    ("talaba", "Talabalar ro'yxati", "Filtrlangan talabalar ro'yxati (F.I.Sh., guruh, holat)", "users"),
    ("harakat", "Kontingent harakati", "Buyruqlar asosida qabul, ko'chirish, ta'til, chetlatish", "history"),
    ("davomat", "Davomat hisoboti", "Guruhlar bo'yicha o'tilgan va qoldirilgan darslar", "calendar"),
    ("hudud", "Hududlar bo'yicha", "Viloyatlar kesimida talabalar va grant ulushi", "globe"),
]


def _sarlavha(p):
    q = ["Kontingent hisoboti"]
    if p["fakultet"]:
        q.append(p["fakultet"].nomi)
    if p["yonalish"]:
        q.append(p["yonalish"].nomi)
    q.append(f"{p['dan']:%d.%m.%Y} — {p['gacha']:%d.%m.%Y}")
    return " · ".join(q)


def keyingi_vaqt(davr, dan):
    if davr == "kunlik":
        return dan + timedelta(days=1)
    if davr == "haftalik":
        return dan + timedelta(days=7)
    oy = dan.month % 12 + 1
    return dan.replace(year=dan.year + (dan.month == 12), month=oy, day=1)


@require_POST
@login_required
def reja_qosh(request):
    if r := _ruxsat_yoq(request, "core.add_hisobot"):
        return r
    turi, davr, fmt = request.POST.get("turi"), request.POST.get("davr"), request.POST.get("format")
    if turi not in dict(Hisobot.Turi.choices) or davr not in dict(RejaHisobot.Davr.choices) or fmt not in ("pdf", "xlsx"):
        messages.error(request, "Hisobot parametrlari noto'g'ri.")
        return redirect("/smart-reports/?tab=avto")
    soat = timezone.localtime().replace(hour=3, minute=0, second=0, microsecond=0)
    RejaHisobot.objects.create(nomi=request.POST.get("nomi") or dict(Hisobot.Turi.choices)[turi], turi=turi, format=fmt, davr=davr,
                               parametrlar={"fakultet": request.POST.get("fakultet") or ""},
                               keyingi=keyingi_vaqt(davr, soat), muallif=request.user)
    messages.success(request, "Avtomatik hisobot rejalashtirildi.")
    return redirect("/smart-reports/?tab=avto")


@require_POST
@login_required
def reja_holat(request, pk):
    r = get_object_or_404(RejaHisobot, pk=pk)
    r.faol = not r.faol
    r.save(update_fields=["faol"])
    return redirect("/smart-reports/?tab=avto")


@require_POST
@login_required
def reja_ochir(request, pk):
    get_object_or_404(RejaHisobot, pk=pk).delete()
    return redirect("/smart-reports/?tab=avto")


def reja_ishga_tushir(r, user=None):
    h = R.yarat(r.turi, r.format, r.parametrlar or {}, user or r.muallif)
    Hisobot.objects.filter(pk=h.pk).update(nomi=f"{r.nomi} ({timezone.localtime():%d.%m.%Y})")
    r.oxirgi = timezone.now()
    r.keyingi = keyingi_vaqt(r.davr, max(r.keyingi, timezone.now()))
    r.save(update_fields=["oxirgi", "keyingi"])
    return h


@require_POST
@login_required
def reja_bajar(request, pk):
    r = get_object_or_404(RejaHisobot, pk=pk)
    reja_ishga_tushir(r, request.user)
    messages.success(request, f"«{r.nomi}» hozir yaratildi — «Saqlangan hisobotlar»da.")
    return redirect("/smart-reports/?tab=avto")
