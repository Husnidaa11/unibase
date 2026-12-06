"""Hisobot konstruktori: hisobot ma'lumotlarini tayyorlash va PDF / Excel fayl yaratish."""
import io
from datetime import date
from pathlib import Path

from django.core.files.base import ContentFile
from django.db.models import Count, Q
from django.utils import timezone

from . import services as S
from .models import (Davomat, DarsJadvali, Fakultet, Guruh, Hisobot, KontingentArxivi, OquvYili, Talaba,
                     TalabaHarakati)

FONTS = Path(__file__).resolve().parent / "fonts"
GURUH_MEYOR = 40  # guruh to'ldirilishi uchun me'yoriy sig'im

STATUSLAR = [("", "Kontingent (faol + ta'til)"), ("faol", "Faol"), ("tatilda", "Akademik ta'til"),
             ("chetlatilgan", "Chetlatilgan"), ("bitirgan", "Bitirgan"), ("hammasi", "Barcha statuslar")]


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def parametrlar(data):
    yil = OquvYili.objects.filter(pk=_int(data.get("yil"))).first() or OquvYili.objects.filter(joriy=True).first()
    return {
        "yil": yil,
        "fakultet": Fakultet.objects.filter(pk=_int(data.get("fakultet"))).first(),
        "guruh": Guruh.objects.filter(pk=_int(data.get("guruh"))).first(),
        "status": data.get("status", "") if data.get("status", "") in dict(STATUSLAR) else "",
    }


def talabalar_qs(p):
    qs = Talaba.objects.all()
    st = p["status"]
    if st == "":
        qs = qs.filter(holati__in=S.KONTINGENT)
    elif st != "hammasi":
        qs = qs.filter(holati=st)
    if p["fakultet"]:
        qs = qs.filter(guruh__yonalish__kafedra__fakultet=p["fakultet"])
    if p["guruh"]:
        qs = qs.filter(guruh=p["guruh"])
    return qs


def filtr_matni(p):
    q = [f"O'quv yili: {p['yil']}"]
    q.append(f"Fakultet: {p['fakultet'] or 'barchasi'}")
    if p["guruh"]:
        q.append(f"Guruh: {p['guruh']}")
    q.append(f"Status: {dict(STATUSLAR)[p['status']]}")
    return " · ".join(q)


def davomat_guruhlar(guruhlar_qs, yil=None, gacha=None):
    """{guruh_id: (o'tilgan talaba-darslar, qoldirilgan)}.

    Davomat jadvalida faqat qoldirilgan darslar saqlanadi, shuning uchun o'tilgan darslar soni
    dars jadvali (hafta kuni) va semestr sanalari asosida hisoblanadi.
    """
    yil = yil or OquvYili.objects.filter(joriy=True).first()
    bosh = yil.boshlanish
    oxir = min(gacha or timezone.localdate(), yil.tugash)
    hajm = dict(guruhlar_qs.annotate(n=Count("talabalar", filter=Q(talabalar__holati__in=S.KONTINGENT)))
                .values_list("id", "n"))
    natija = {g: [0, 0] for g in hajm}
    if oxir < bosh:
        return natija
    kunlar = {k: 0 for k in range(1, 8)}
    for i in range((oxir - bosh).days + 1):
        kunlar[date.fromordinal(bosh.toordinal() + i).isoweekday()] += 1
    for gid, kun, n in (DarsJadvali.objects.filter(guruh_id__in=hajm.keys())
                        .values_list("guruh_id", "hafta_kuni").annotate(n=Count("id"))):
        natija[gid][0] += kunlar[kun] * n * hajm[gid]
    for gid, n in (Davomat.objects.filter(dars__guruh_id__in=hajm.keys(), sana__range=(bosh, oxir),
                                          talaba__holati__in=S.KONTINGENT)
                   .values_list("dars__guruh_id").annotate(n=Count("id"))):
        natija[gid][1] = n
    return natija


def davomat_statistikasi(guruhlar_qs, yil=None, gacha=None):
    """(o'tilgan talaba-darslar, qoldirilgan) — tanlangan guruhlar bo'yicha jami."""
    d = davomat_guruhlar(guruhlar_qs, yil, gacha).values()
    return sum(x[0] for x in d), sum(x[1] for x in d)


def tayyorla(turi, p):
    """Hisobot jadvalini qaytaradi: {sarlavha, head, rows, jami}."""
    yil = p["yil"]
    T = dict(Hisobot.Turi.choices)[turi]
    fq = Fakultet.objects.order_by("id")
    if p["fakultet"]:
        fq = fq.filter(pk=p["fakultet"].pk)
    out = {"sarlavha": f"{T} ({yil})", "head": [], "rows": [], "jami": None}

    if turi == "kontingent" and not yil.joriy:
        out["head"] = ["Fakultet", "Talabalar", "Grant", "Kontrakt", "Sirtqi", "Kechki", "Qabul", "Bitirgan"]
        for a in KontingentArxivi.objects.filter(oquv_yili=yil, fakultet__in=fq).select_related("fakultet"):
            out["rows"].append([a.fakultet.nomi, a.talabalar_soni, a.grant_soni, a.talabalar_soni - a.grant_soni,
                                a.sirtqi_soni, a.kechki_soni, a.qabul_soni, a.bitirgan_soni])
    elif turi == "kontingent":
        out["head"] = ["Fakultet", "1-kurs", "2-kurs", "3-kurs", "4-kurs", "5-kurs", "Grant", "Kontrakt", "Jami"]
        qs = talabalar_qs(p)
        for f in fq:
            fqs = qs.filter(guruh__yonalish__kafedra__fakultet=f)
            kurs = dict(fqs.values_list("guruh__kurs").annotate(n=Count("id")))
            g = fqs.filter(tolov_turi="grant").count()
            j = sum(kurs.values())
            out["rows"].append([f.nomi] + [kurs.get(k, 0) for k in range(1, 6)] + [g, j - g, j])
    elif turi == "fakultet":
        out["head"] = ["Fakultet", "Kafedralar", "Yo'nalishlar", "Guruhlar", "Talabalar", "Ulush, %"]
        qs = talabalar_qs(p)
        jami = qs.count() or 1
        for f in fq.annotate(k=Count("kafedralar", distinct=True), y=Count("kafedralar__yonalishlar", distinct=True),
                             g=Count("kafedralar__yonalishlar__guruhlar", distinct=True)):
            n = qs.filter(guruh__yonalish__kafedra__fakultet=f).count()
            out["rows"].append([f.nomi, f.k, f.y, f.g, n, round(n * 100 / jami, 1)])
    elif turi == "status":
        hol = Talaba.Holati.choices
        out["head"] = ["Fakultet"] + [v for _, v in hol] + ["Jami"]
        p2 = dict(p, status="hammasi")
        for f in fq:
            c = dict(talabalar_qs(p2).filter(guruh__yonalish__kafedra__fakultet=f)
                     .values_list("holati").annotate(n=Count("id")))
            out["rows"].append([f.nomi] + [c.get(k, 0) for k, _ in hol] + [sum(c.values())])
    elif turi == "guruh":
        out["head"] = ["Guruh", "Fakultet", "Yo'nalish", "Kurs", "Ta'lim shakli", "Talabalar", "Grant", "Kontrakt",
                       f"To'ldirilish (me'yor {GURUH_MEYOR}), %"]
        gq = Guruh.objects.select_related("yonalish__kafedra__fakultet").order_by("nomi")
        if p["fakultet"]:
            gq = gq.filter(yonalish__kafedra__fakultet=p["fakultet"])
        if p["guruh"]:
            gq = gq.filter(pk=p["guruh"].pk)
        gq = gq.annotate(n=Count("talabalar", filter=Q(talabalar__holati__in=S.KONTINGENT)),
                         gr=Count("talabalar", filter=Q(talabalar__holati__in=S.KONTINGENT, talabalar__tolov_turi="grant")))
        for g in gq:
            out["rows"].append([g.nomi, g.yonalish.kafedra.fakultet.qisqa_nomi, g.yonalish.nomi, g.kurs,
                                g.get_talim_shakli_display(), g.n, g.gr, g.n - g.gr, round(g.n * 100 / GURUH_MEYOR, 1)])
    elif turi == "talaba":
        out["head"] = ["Talaba ID", "F.I.Sh.", "Fakultet", "Guruh", "Kurs", "To'lov turi", "Holati"]
        for t in talabalar_qs(p).select_related("guruh__yonalish__kafedra__fakultet").order_by("guruh__nomi", "familiya"):
            out["rows"].append([t.talaba_id, t.fish, t.guruh.yonalish.kafedra.fakultet.qisqa_nomi, t.guruh.nomi,
                                t.guruh.kurs, t.get_tolov_turi_display(), t.get_holati_display()])
    elif turi == "harakat":
        out["head"] = ["Sana", "Buyruq", "Turi", "Talaba ID", "F.I.Sh.", "Eski guruh", "Yangi guruh", "Holat"]
        hq = TalabaHarakati.objects.filter(buyruq__oquv_yili=yil).exclude(buyruq__turi="kurs") \
            .select_related("talaba", "buyruq", "eski_guruh", "yangi_guruh").order_by("buyruq__sana")
        if p["fakultet"]:
            hq = hq.filter(talaba__guruh__yonalish__kafedra__fakultet=p["fakultet"])
        if p["guruh"]:
            hq = hq.filter(talaba__guruh=p["guruh"])
        for h in hq:
            out["rows"].append([h.buyruq.sana, h.buyruq.raqam, h.buyruq.get_turi_display(), h.talaba.talaba_id,
                                h.talaba.fish, str(h.eski_guruh or ""), str(h.yangi_guruh or ""),
                                h.get_yangi_holat_display() or ""])
    elif turi == "davomat":
        out["head"] = ["Guruh", "Fakultet", "Talabalar", "O'tilgan talaba-darslar", "Qoldirilgan", "Davomat, %"]
        gq = Guruh.objects.select_related("yonalish__kafedra__fakultet").order_by("nomi")
        if p["fakultet"]:
            gq = gq.filter(yonalish__kafedra__fakultet=p["fakultet"])
        if p["guruh"]:
            gq = gq.filter(pk=p["guruh"].pk)
        dv = davomat_guruhlar(gq, yil)
        for g in gq.annotate(n=Count("talabalar", filter=Q(talabalar__holati__in=S.KONTINGENT))):
            jami, q = dv[g.pk]
            out["rows"].append([g.nomi, g.yonalish.kafedra.fakultet.qisqa_nomi, g.n, jami, q,
                                round((jami - q) * 100 / jami, 1) if jami else 0])
    elif turi == "hudud":
        out["head"] = ["Viloyat", "Talabalar", "Grant", "Kontrakt", "Ulush, %"]
        qs = talabalar_qs(p)
        jami = qs.count() or 1
        for v, n, g in (qs.values_list("tuman__viloyat__nomi").annotate(n=Count("id"), g=Count("id", filter=Q(tolov_turi="grant")))
                        .order_by("-n")):
            out["rows"].append([v, n, g, n - g, round(n * 100 / jami, 1)])

    # Jami qatori (raqamli ustunlar bo'yicha)
    if out["rows"] and turi in ("kontingent", "fakultet", "status", "hudud"):
        jami = ["JAMI"]
        for i in range(1, len(out["head"])):
            col = [r[i] for r in out["rows"]]
            jami.append(round(sum(col), 1) if all(isinstance(c, (int, float)) for c in col) else "")
        if "Ulush, %" in out["head"]:
            jami[out["head"].index("Ulush, %")] = 100
        out["jami"] = jami
    return out


# ---------------------------------------------------------------------------
# Fayl formatlari
# ---------------------------------------------------------------------------
def xlsx(data, meta):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "Hisobot"
    ws.cell(1, 1, data["sarlavha"]).font = Font(bold=True, size=14)
    ws.cell(2, 1, meta).font = Font(italic=True, color="5D6B82")
    r0 = 4
    for c, h in enumerate(data["head"], 1):
        cell = ws.cell(r0, c, h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1D66E0")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    rows = data["rows"] + ([data["jami"]] if data["jami"] else [])
    for r, row in enumerate(rows, r0 + 1):
        for c, v in enumerate(row, 1):
            cell = ws.cell(r, c, v)
            if isinstance(v, date):
                cell.number_format = "DD.MM.YYYY"
        if data["jami"] and r == r0 + len(rows):
            for c in range(1, len(row) + 1):
                ws.cell(r, c).font = Font(bold=True)
    for c in range(1, len(data["head"]) + 1):
        w = max([len(str(data["head"][c - 1]))] + [len(str(x[c - 1])) for x in rows[:300]]) + 2
        ws.column_dimensions[get_column_letter(c)].width = min(max(w, 8), 45)
    ws.freeze_panes = ws.cell(r0 + 1, 1)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def pdf(data, meta):
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    if "DejaVu" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("DejaVu", str(FONTS / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONTS / "DejaVuSans-Bold.ttf")))
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm, title=data["sarlavha"])
    h1 = ParagraphStyle("h1", fontName="DejaVu-Bold", fontSize=15, leading=19, textColor=colors.HexColor("#16213a"))
    small = ParagraphStyle("s", fontName="DejaVu", fontSize=8.5, leading=11, textColor=colors.HexColor("#5d6b82"))
    cell = ParagraphStyle("c", fontName="DejaVu", fontSize=8, leading=10)

    def fmt(v):
        if isinstance(v, date):
            return v.strftime("%d.%m.%Y")
        if isinstance(v, float):
            return f"{v:.1f}".replace(".", ",")
        if isinstance(v, int):
            return f"{v:,}".replace(",", " ")
        return Paragraph(escape(str(v)), cell) if data.get("pdf_widths") or len(str(v)) > 28 else str(v)

    widths = data.get("pdf_widths")
    head_style = ParagraphStyle("ReportTableHead", parent=cell, fontName="DejaVu-Bold", textColor=colors.white)
    headers = [Paragraph(escape(h), head_style) for h in data["head"]] if widths else data["head"]
    rows = [headers] + [[fmt(v) for v in r] for r in data["rows"]]
    if data["jami"]:
        rows.append([fmt(v) for v in data["jami"]])
    if len(rows) == 1:
        rows.append(["Ma'lumot topilmadi"] + [""] * (len(data["head"]) - 1))
    t = LongTable(rows, colWidths=widths, repeatRows=1)
    st = [
        ("FONT", (0, 0), (-1, -1), "DejaVu", 8),
        ("FONT", (0, 0), (-1, 0), "DejaVu-Bold", 8),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1d66e0")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f6fb")]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d7deea")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if data["jami"]:
        st += [("FONT", (0, -1), (-1, -1), "DejaVu-Bold", 8), ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#e2eefc"))]
    t.setStyle(TableStyle(st))

    def footer(c, d):
        c.saveState()
        c.setFont("DejaVu", 7.5)
        c.setFillColor(colors.HexColor("#8a96aa"))
        c.drawString(14 * mm, 8 * mm, f"UniBase — {timezone.localtime():%d.%m.%Y %H:%M}")
        c.drawRightString(landscape(A4)[0] - 14 * mm, 8 * mm, f"{d.page}-bet")
        c.restoreState()

    doc.build([Paragraph(data["sarlavha"], h1), Spacer(1, 3 * mm), Paragraph(escape(meta), small), Spacer(1, 5 * mm), t],
              onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def yarat(turi, fmt, data, user=None):
    p = parametrlar(data)
    d = tayyorla(turi, p)
    meta = filtr_matni(p) + f" · Yaratildi: {timezone.localtime():%d.%m.%Y %H:%M}"
    content = pdf(d, meta) if fmt == "pdf" else xlsx(d, meta)
    nom = d["sarlavha"]
    if p["fakultet"]:
        nom += f" — {p['fakultet'].qisqa_nomi}"
    if p["guruh"]:
        nom += f" — {p['guruh']}"
    h = Hisobot(nomi=nom, turi=turi, format=fmt, muallif=user,
                parametrlar={"yil": p["yil"].pk, "fakultet": p["fakultet"].pk if p["fakultet"] else None,
                             "guruh": p["guruh"].pk if p["guruh"] else None, "status": p["status"]})
    h.fayl.save(f"{turi}_{timezone.localtime():%Y%m%d_%H%M%S}.{fmt}", ContentFile(content), save=False)
    h.save()
    return h
