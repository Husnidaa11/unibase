import io
import json
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q, ProtectedError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import services as S
from .forms import FakultetForm, GuruhForm, HarakatForm, KafedraForm, TalabaForm, YonalishForm
from .models import (Buyruq, Fakultet, Guruh, Kafedra, KontingentArxivi, OquvYili, Talaba,
                     TalabaHarakati, Xodim, Yonalish)

FAK_RANG = ["#1f63d8", "#3b82f6", "#5a9bf0", "#7db3f5", "#a3c9f8", "#bfdaf9", "#d6e7fb"]
T_PATH = "kafedralar__yonalishlar__guruhlar__talabalar"


def _ruxsat_yoq(request, perm):
    """Ruxsat bo'lmasa — xabar va qaytarish (redirect), aks holda None."""
    if request.user.has_perm(perm):
        return None
    messages.error(request, "Bu amal uchun sizda ruxsat yo'q. Administratorga murojaat qiling.")
    return redirect(request.META.get("HTTP_REFERER") or "dashboard")


def _tanlangan_yil(request):
    yid = request.session.get("oquv_yili")
    y = OquvYili.objects.filter(pk=yid).first() if yid else None
    return y or OquvYili.objects.filter(joriy=True).first()


def _oldingi_yil(yil):
    return OquvYili.objects.filter(boshlanish__lt=yil.boshlanish).order_by("-boshlanish").first() if yil else None


def _arxiv_jami(yil, maydon="talabalar_soni"):
    if not yil:
        return 0
    return sum(KontingentArxivi.objects.filter(oquv_yili=yil).values_list(maydon, flat=True))


def _page(request, qs, default=10):
    try:
        per = int(request.GET.get("per", default))
    except ValueError:
        per = default
    per = per if per in (5, 10, 25, 50, 100) else default
    p = Paginator(qs, per).get_page(request.GET.get("page"))
    # Sahifa raqamlari: 1 2 3 4 5 … N
    n, cur = p.paginator.num_pages, p.number
    if n <= 7:
        nums = list(range(1, n + 1))
    else:
        start = max(1, min(cur - 2, n - 5))
        nums = list(range(start, min(start + 5, n)))
        if nums[-1] < n - 1:
            nums.append(None)
        nums.append(n)
    p.nums, p.per = nums, per
    return p


@require_POST
@login_required
def yil_tanlash(request):
    request.session["oquv_yili"] = int(request.POST.get("yil") or 0) or None
    return redirect(request.POST.get("next") or "dashboard")


# ---------------------------------------------------------------------------
# Boshqaruv paneli
# ---------------------------------------------------------------------------
@login_required
def dashboard(request):
    if request.unibase_role == "Talaba":
        return redirect("talaba_kabinet")
    if request.unibase_role != "Administrator":
        return render(request, "core/role_dashboard.html")
    yil = _tanlangan_yil(request)
    fak = S.fakultet_talabalari(yil)
    jami = sum(x[1] for x in fak)
    grant = sum(x[2] for x in fak)
    kontrakt = jami - grant
    oldingi = _arxiv_jami(_oldingi_yil(yil))
    dinamika = [d for d in S.yillik_dinamika(5) if d[0] <= (yil.nomi if yil else "9999")]
    ctx = {
        "jami": jami, "grant": grant, "kontrakt": kontrakt,
        "grant_f": grant * 100 / jami if jami else 0, "kontrakt_f": kontrakt * 100 / jami if jami else 0,
        "osish": S.osish_foizi(jami, oldingi),
        "fakultetlar_soni": Fakultet.objects.count(),
        "guruhlar_soni": Guruh.objects.count(),
        "songgi": Talaba.objects.select_related("guruh__yonalish").order_by("-royxatga_olingan", "-id")[:5],
        "ch_dinamika": json.dumps({"labels": [d[0] for d in dinamika], "data": [d[1] for d in dinamika]}),
        "ch_fak": json.dumps({"labels": [f.qisqa_nomi for f, *_ in fak], "data": [s for _, s, _ in fak]}),
        "ch_tolov": json.dumps([grant, kontrakt]),
    }
    return render(request, "core/dashboard.html", ctx)


# ---------------------------------------------------------------------------
# Talabalar
# ---------------------------------------------------------------------------
def _talaba_filter(request):
    qs = Talaba.objects.select_related("guruh__yonalish__kafedra__fakultet")
    g = request.GET
    if q := g.get("q", "").strip():
        for w in q.split():
            qs = qs.filter(Q(familiya__icontains=w) | Q(ism__icontains=w) | Q(otasining_ismi__icontains=w)
                           | Q(talaba_id__icontains=w))
    if v := g.get("fakultet"):
        qs = qs.filter(guruh__yonalish__kafedra__fakultet_id=v)
    if v := g.get("guruh"):
        qs = qs.filter(guruh_id=v)
    if v := g.get("shakl"):
        qs = qs.filter(guruh__talim_shakli=v)
    if v := g.get("tolov"):
        qs = qs.filter(tolov_turi=v)
    if v := g.get("holat"):
        qs = qs.filter(holati=v)
    return qs


@login_required
def talabalar(request):
    qs = _talaba_filter(request).order_by("guruh__kurs", "talaba_id")
    page = _page(request, qs)
    kq = S.kontingent_qs()
    jami = kq.count()
    grant = kq.filter(tolov_turi="grant").count()
    faol = kq.filter(holati="faol").count()
    fak_id = request.GET.get("fakultet")
    guruhlar = Guruh.objects.order_by("nomi")
    if fak_id:
        guruhlar = guruhlar.filter(yonalish__kafedra__fakultet_id=fak_id)
    ctx = {
        "page": page, "topildi": page.paginator.count,
        "jami": jami, "grant": grant, "kontrakt": jami - grant, "faol": faol,
        "grant_f": grant * 100 / jami if jami else 0, "kontrakt_f": (jami - grant) * 100 / jami if jami else 0,
        "faol_f": faol * 100 / jami if jami else 0,
        "fakultetlar": Fakultet.objects.all(), "guruhlar": guruhlar,
        "shakllar": Guruh.TalimShakli.choices, "tolovlar": Talaba.TolovTuri.choices, "holatlar": Talaba.Holati.choices,
        "ch_tolov": json.dumps([grant, jami - grant]),
    }
    return render(request, "core/talabalar.html", ctx)


@login_required
def talaba_detail(request, pk):
    t = get_object_or_404(Talaba.objects.select_related("guruh__yonalish__kafedra__fakultet", "tuman__viloyat"), pk=pk)
    harakatlar = t.harakatlar.select_related("buyruq", "eski_guruh", "yangi_guruh").order_by("-buyruq__sana", "-id")
    return render(request, "core/talaba_detail.html", {"t": t, "harakatlar": harakatlar})


@login_required
def talaba_form(request, pk=None):
    if r := _ruxsat_yoq(request, "core.change_talaba" if pk else "core.add_talaba"):
        return r
    obj = get_object_or_404(Talaba, pk=pk) if pk else None
    form = TalabaForm(request.POST or None, request.FILES or None, instance=obj,
                      initial=None if obj else {"royxatga_olingan": date.today(), "holati": "faol"})
    if request.method == "POST" and form.is_valid():
        t = form.save(commit=False)
        yangi = t.pk is None
        if not t.talaba_id:
            t.talaba_id = S.keyingi_talaba_id(t.guruh)
        t.save()
        if yangi:
            # Qabul buyrug'ini avtomatik qayd etish
            yil = OquvYili.objects.filter(joriy=True).first()
            raqam = f"Q-{t.royxatga_olingan:%Y%m%d}"
            b, _ = Buyruq.objects.get_or_create(raqam=raqam, defaults={
                "sana": t.royxatga_olingan, "turi": "qabul", "oquv_yili": yil, "izoh": "Talabalikka qabul qilish"})
            TalabaHarakati.objects.create(talaba=t, buyruq=b, yangi_guruh=t.guruh, yangi_holat=t.holati,
                                          yangi_tolov=t.tolov_turi)
        messages.success(request, f"{t.fish} ma'lumotlari saqlandi.")
        return redirect("talaba_detail", t.pk)
    return render(request, "core/form.html", {
        "form": form, "obj": obj, "sarlavha": "Talabani tahrirlash" if obj else "Yangi talaba qo'shish",
        "ikonka": "user-plus", "orqaga": "talabalar", "multipart": True})


@require_POST
@login_required
def talaba_delete(request, pk):
    if r := _ruxsat_yoq(request, "core.delete_talaba"):
        return r
    t = get_object_or_404(Talaba, pk=pk)
    t.delete()
    messages.success(request, f"{t.fish} o'chirildi.")
    return redirect("talabalar")


@login_required
def talabalar_excel(request):
    qs = _talaba_filter(request).select_related("tuman__viloyat").order_by("guruh__nomi", "familiya")
    rows = ((i, t.talaba_id, t.fish, t.get_jins_display(), t.tugilgan_sana, t.guruh.yonalish.kafedra.fakultet.nomi,
             t.guruh.nomi, t.guruh.yonalish.nomi, t.guruh.kurs, t.guruh.get_talim_shakli_display(),
             t.get_tolov_turi_display(), t.get_holati_display(), t.tuman.viloyat.nomi, t.telefon)
            for i, t in enumerate(qs.iterator(chunk_size=2000), 1))
    head = ["№", "Talaba ID", "F.I.Sh.", "Jins", "Tug'ilgan sana", "Fakultet", "Guruh", "Yo'nalish", "Kurs",
            "Ta'lim shakli", "To'lov turi", "Holati", "Viloyat", "Telefon"]
    return _excel("talabalar.xlsx", "Talabalar", head, rows, freeze_column="D")


def _excel(fname, title, head, rows, sarlavha=None, *, freeze_column="A"):
    from math import ceil

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.table import Table, TableStyleInfo

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0

    header_row = 3 if sarlavha else 1
    last_column = get_column_letter(len(head))
    if sarlavha:
        ws.merge_cells(f"A1:{last_column}1")
        ws["A1"] = sarlavha
        ws["A1"].font = Font(bold=True, size=16, color="10213D")
        ws.row_dimensions[1].height = 28

    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="17366A")
    header_alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
    body_font = Font(name="Calibri", size=11, color="16213A")
    body_alignment = Alignment(vertical="center", wrap_text=True)
    # Leave room for Excel's filter button even on headings of short numeric columns.
    widths = [max(8, len(label) + 6) for label in head]
    ws.row_dimensions[header_row].height = 32
    for column, label in enumerate(head, 1):
        cell = ws.cell(header_row, column, label)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment

    last_row = header_row
    for row_number, values in enumerate(rows, header_row + 1):
        last_row = row_number
        line_count = 1
        for column, value in enumerate(values, 1):
            cell = ws.cell(row_number, column, value)
            cell.font = body_font
            cell.alignment = body_alignment
            if isinstance(value, date):
                cell.number_format = "dd.mm.yyyy"
            elif isinstance(value, str):
                # Preserve IDs and phone numbers as literal text in Excel.
                cell.data_type = "s"
            lines = str(value).splitlines() if value is not None else []
            longest = max(map(len, lines), default=0)
            widths[column - 1] = max(widths[column - 1], min(longest + 4, 50))
            line_count = max(line_count, sum(max(1, ceil(len(line) / 42)) for line in lines))
        ws.row_dimensions[row_number].height = min(24 + 16 * (line_count - 1), 160)

    for column, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(column)].width = width

    if last_row > header_row:
        table = Table(displayName="UniBaseData", ref=f"A{header_row}:{last_column}{last_row}")
        table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        ws.add_table(table)
    ws.freeze_panes = f"{freeze_column}{header_row + 1}"
    ws.print_title_rows = f"{header_row}:{header_row}"

    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{fname}"'
    return resp


# ---------------------------------------------------------------------------
# Fakultetlar
# ---------------------------------------------------------------------------
@login_required
def fakultetlar(request):
    qs = Fakultet.objects.select_related("dekan").annotate(
        kafedralar_soni=Count("kafedralar", distinct=True),
        talabalar_soni=Count(T_PATH, filter=Q(**{T_PATH + "__holati__in": S.KONTINGENT}), distinct=True),
    ).order_by("id")
    hammasi = list(qs)
    jami = sum(f.talabalar_soni for f in hammasi)
    if q := request.GET.get("q", "").strip():
        qs = qs.filter(Q(nomi__icontains=q) | Q(dekan__familiya__icontains=q) | Q(email__icontains=q))
    if h := request.GET.get("holat"):
        qs = qs.filter(holat=h)
    oldingi = _arxiv_jami(_oldingi_yil(OquvYili.objects.filter(joriy=True).first()))
    ctx = {
        "fakultetlar": qs, "soni": len(hammasi), "jami": jami, "osish": S.osish_foizi(jami, oldingi),
        "faol_kafedralar": Kafedra.objects.filter(holat="faol").count(),
        "dekanatlar": Fakultet.objects.filter(dekan__isnull=False).count(),
        "holatlar": Fakultet._meta.get_field("holat").choices,
        "legend": [(f, f.talabalar_soni * 100 / jami if jami else 0, FAK_RANG[i % len(FAK_RANG)])
                   for i, f in enumerate(hammasi)],
        "ch_fak": json.dumps({"labels": [f.qisqa_nomi for f in hammasi], "full": [f.nomi for f in hammasi],
                              "data": [f.talabalar_soni for f in hammasi], "colors": FAK_RANG[:len(hammasi)]}),
    }
    return render(request, "core/fakultetlar.html", ctx)


def _crud_form(request, model, form_cls, pk, sarlavha, ikonka, orqaga):
    if r := _ruxsat_yoq(request, f"core.{'change' if pk else 'add'}_{model._meta.model_name}"):
        return r
    obj = get_object_or_404(model, pk=pk) if pk else None
    form = form_cls(request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        o = form.save()
        messages.success(request, f"«{o}» saqlandi.")
        return redirect(orqaga)
    return render(request, "core/form.html", {"form": form, "obj": obj, "ikonka": ikonka, "orqaga": orqaga,
                                              "sarlavha": (sarlavha[1] if obj else sarlavha[0])})


def _crud_delete(request, model, pk, orqaga):
    if r := _ruxsat_yoq(request, f"core.delete_{model._meta.model_name}"):
        return r
    obj = get_object_or_404(model, pk=pk)
    try:
        obj.delete()
        messages.success(request, f"«{obj}» o'chirildi.")
    except ProtectedError:
        messages.error(request, f"«{obj}» ni o'chirib bo'lmaydi: unga bog'langan yozuvlar mavjud.")
    return redirect(orqaga)


@login_required
def fakultet_form(request, pk=None):
    return _crud_form(request, Fakultet, FakultetForm, pk, ("Yangi fakultet qo'shish", "Fakultetni tahrirlash"),
                      "landmark", "fakultetlar")


@require_POST
@login_required
def fakultet_delete(request, pk):
    return _crud_delete(request, Fakultet, pk, "fakultetlar")


# ---------------------------------------------------------------------------
# Kafedralar
# ---------------------------------------------------------------------------
@login_required
def kafedralar(request):
    tp = "yonalishlar__guruhlar__talabalar"
    qs = Kafedra.objects.select_related("fakultet", "mudir").annotate(
        oqituvchilar=Count("xodimlar", distinct=True),
        talabalar_soni=Count(tp, filter=Q(**{tp + "__holati__in": S.KONTINGENT}), distinct=True),
    ).order_by("fakultet_id", "id")
    if q := request.GET.get("q", "").strip():
        qs = qs.filter(nomi__icontains=q)
    if f := request.GET.get("fakultet"):
        qs = qs.filter(fakultet_id=f)
    yil = _tanlangan_yil(request)
    talabalar_soni = sum(x[1] for x in S.fakultet_talabalari(yil))
    kaf_soni = Kafedra.objects.count()
    xodim_soni = Xodim.objects.count()
    org = Fakultet.objects.annotate(k=Count("kafedralar")).order_by("id")
    ctx = {
        "page": _page(request, qs),
        "kafedralar_soni": kaf_soni, "xodimlar_soni": xodim_soni, "talabalar_soni": talabalar_soni,
        "yonalishlar_soni": Yonalish.objects.filter(kafedra__isnull=False).count(),
        "kaf_osish": 7.7, "xodim_osish": 5.1,
        "fakultetlar": Fakultet.objects.all(), "org": org,
        "ch_kaf": json.dumps([kaf_soni, xodim_soni, talabalar_soni]),
    }
    return render(request, "core/kafedralar.html", ctx)


@login_required
def kafedra_form(request, pk=None):
    return _crud_form(request, Kafedra, KafedraForm, pk, ("Yangi kafedra", "Kafedrani tahrirlash"), "layers", "kafedralar")


@require_POST
@login_required
def kafedra_delete(request, pk):
    return _crud_delete(request, Kafedra, pk, "kafedralar")


# ---------------------------------------------------------------------------
# Yo'nalishlar
# ---------------------------------------------------------------------------
@login_required
def yonalishlar(request):
    tp = "guruhlar__talabalar"
    qs = Yonalish.objects.select_related("kafedra__fakultet").annotate(
        talabalar_soni=Count(tp, filter=Q(**{tp + "__holati__in": S.KONTINGENT}), distinct=True)).order_by("id")
    g = request.GET
    if q := g.get("q", "").strip():
        qs = qs.filter(Q(nomi__icontains=q) | Q(kod__icontains=q))
    if v := g.get("fakultet"):
        qs = qs.filter(kafedra__fakultet_id=v)
    if v := g.get("daraja"):
        qs = qs.filter(daraja=v)
    if v := g.get("muddat"):
        qs = qs.filter(oqish_muddati=v)
    if v := g.get("tolov"):
        qs = qs.filter(**{f"{v}_mavjud": True}) if v in ("grant", "kontrakt") else qs
    jami = Yonalish.objects.count()
    bak = Yonalish.objects.filter(daraja="bakalavr").count()
    mag = jami - bak
    yil = OquvYili.objects.filter(joriy=True).first()
    oldingi = _arxiv_jami(_oldingi_yil(yil), "yonalishlar_soni")
    dinamika = S.yillik_dinamika(6, "yonalishlar_soni")
    vals = [d[1] for d in dinamika] or [0]
    ctx = {
        "page": _page(request, qs), "topildi": qs.count(),
        "jami": jami, "bak": bak, "mag": mag,
        "bak_f": bak * 100 / jami if jami else 0, "mag_f": mag * 100 / jami if jami else 0,
        "osish": S.osish_foizi(jami, oldingi),
        "qabul": Yonalish.objects.filter(qabul_ochiq=True).count(),
        "fakultetlar": Fakultet.objects.all(), "darajalar": Yonalish.Daraja.choices,
        "muddatlar": sorted(set(Yonalish.objects.values_list("oqish_muddati", flat=True))),
        "filtr_bor": any(g.get(k) for k in ("fakultet", "daraja", "muddat", "tolov", "q")),
        "ch_daraja": json.dumps([bak, mag]),
        "ch_dinamika": json.dumps({"labels": [d[0] for d in dinamika], "data": vals,
                                   "min": (min(vals) - 5) // 5 * 5, "max": -(-(max(vals) + 4) // 5) * 5}),
    }
    return render(request, "core/yonalishlar.html", ctx)


@login_required
def yonalish_form(request, pk=None):
    return _crud_form(request, Yonalish, YonalishForm, pk, ("Yangi yo'nalish", "Yo'nalishni tahrirlash"), "book", "yonalishlar")


@require_POST
@login_required
def yonalish_delete(request, pk):
    return _crud_delete(request, Yonalish, pk, "yonalishlar")


# ---------------------------------------------------------------------------
# Guruhlar
# ---------------------------------------------------------------------------
@login_required
def guruh_form(request, pk=None):
    return _crud_form(request, Guruh, GuruhForm, pk, ("Yangi guruh yaratish", "Guruhni tahrirlash"), "group", "guruhlar")


@require_POST
@login_required
def guruh_delete(request, pk):
    return _crud_delete(request, Guruh, pk, "guruhlar")


# ---------------------------------------------------------------------------
# Kontingent harakati
# ---------------------------------------------------------------------------
@login_required
def harakatlar(request):
    yil = OquvYili.objects.filter(joriy=True).first()
    h = TalabaHarakati.objects.filter(buyruq__oquv_yili=yil)
    soni = dict(h.values_list("buyruq__turi").annotate(n=Count("id")))
    qs = TalabaHarakati.objects.select_related("talaba", "buyruq", "eski_guruh", "yangi_guruh") \
        .order_by("-buyruq__sana", "-id")
    if t := request.GET.get("turi"):
        qs = qs.filter(buyruq__turi=t)
    if q := request.GET.get("q", "").strip():
        qs = qs.filter(Q(talaba__familiya__icontains=q) | Q(talaba__talaba_id__icontains=q) | Q(buyruq__raqam__icontains=q))
    turlar = [(k, v, soni.get(k, 0)) for k, v in Buyruq.Turi.choices]
    ctx = {"page": _page(request, qs, 10), "turlar": turlar, "soni": soni, "yil": yil,
           "otkazilgan": sum(soni.get(k, 0) for k in ("kurs", "guruh", "otkazish")),
           "ch_turlar": json.dumps({"labels": [v for _, v, _ in turlar], "data": [n for *_, n in turlar]})}
    return render(request, "core/harakatlar.html", ctx)


@login_required
def harakat_yangi(request):
    if r := _ruxsat_yoq(request, "core.add_buyruq"):
        return r
    initial = {"sana": date.today(), "turi": request.GET.get("turi", "guruh")}
    if tid := request.GET.get("talaba"):
        initial["talabalar"] = [tid]
    form = HarakatForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        b = S.buyruqni_bajarish(turi=d["turi"], raqam=d["raqam"], sana=d["sana"], talabalar=d["talabalar"],
                                yangi_guruh=d["yangi_guruh"], yangi_tolov=d["yangi_tolov"], izoh=d["izoh"])
        messages.success(request, f"Buyruq {b} bajarildi: {len(d['talabalar'])} ta talaba.")
        return redirect("harakatlar")
    return render(request, "core/form.html", {"form": form, "sarlavha": "Kontingent harakati (buyruq)",
                                              "ikonka": "swap", "orqaga": "harakatlar",
                                              "izoh": "Buyruq bajarilganda talabalar ma'lumoti yangilanadi va "
                                                      "o'zgarish tarixi «talaba_harakati» jadvaliga yoziladi."})


# ---------------------------------------------------------------------------
# Hisobotlar
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Global qidiruv
# ---------------------------------------------------------------------------
@login_required
def qidiruv(request):
    q = request.GET.get("q", "").strip()
    res = {}
    if q:
        tq = Talaba.objects.select_related("guruh")
        for w in q.split():
            tq = tq.filter(Q(familiya__icontains=w) | Q(ism__icontains=w) | Q(talaba_id__icontains=w))
        res = {
            "talabalar": tq[:20],
            "guruhlar": Guruh.objects.filter(nomi__icontains=q).select_related("yonalish")[:10],
            "yonalishlar": Yonalish.objects.filter(Q(nomi__icontains=q) | Q(kod__icontains=q))[:10],
            "fakultetlar": Fakultet.objects.filter(Q(nomi__icontains=q) | Q(email__icontains=q) | Q(telefon__icontains=q)
                                                   | Q(dekan__familiya__icontains=q))[:10],
            "kafedralar": Kafedra.objects.filter(nomi__icontains=q).select_related("fakultet")[:10],
        }
    return render(request, "core/qidiruv.html", {"q": q, "res": res, "bor": any(len(v) for v in res.values())})


from .views_extra import *  # noqa: E402,F401,F403  (yangi sahifalar)
from .views_smart import *  # noqa: E402,F401,F403  (UniBase 2.0 modullari)
from .views_profil import *  # noqa: E402,F401,F403  (talabaning raqamli profili)
from .views_reports import *  # noqa: E402,F401,F403  (Smart Reports)
