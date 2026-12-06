import time
from pathlib import Path

from django.conf import settings

from .models import OquvYili, TalabaHarakati
from .roles import TALABA, foydalanuvchi_roli


def _zaxira_ogohlantirish():
    d = Path(settings.MEDIA_ROOT) / "zaxira"
    fayllar = sorted(d.glob("*.json.gz"), key=lambda p: p.stat().st_mtime) if d.exists() else []
    if not fayllar:
        return "Ma'lumotlar bazasining zaxira nusxasi hali yaratilmagan."
    if time.time() - fayllar[-1].stat().st_mtime > 7 * 86400:
        return "Oxirgi zaxira nusxa 7 kundan oldin yaratilgan."
    return None


def umumiy(request):
    sozlamalar = getattr(request, "sozlamalar", None)
    if not request.user.is_authenticated:
        return {"sozlamalar": sozlamalar}
    if getattr(request, "cheklangan_rol", None):
        return {"sozlamalar": sozlamalar, "foydalanuvchi_roli": request.cheklangan_rol,
                "talaba_portali": request.cheklangan_rol == TALABA}
    yillar = list(OquvYili.objects.order_by("-boshlanish"))
    joriy = next((y for y in yillar if y.joriy), yillar[0] if yillar else None)
    tanlangan = joriy
    yil_id = request.session.get("oquv_yili")
    if yil_id:
        tanlangan = next((y for y in yillar if y.pk == yil_id), joriy)
    bildirishnomalar = (TalabaHarakati.objects
                        .select_related("talaba", "buyruq")
                        .order_by("-buyruq__sana", "-id")[:6])
    rol = foydalanuvchi_roli(request.user)
    from .models import SifatTekshiruvi
    sifat = SifatTekshiruvi.objects.only("jami", "muammoli").first()
    return {
        "sozlamalar": sozlamalar,
        "zaxira_ogohlantirish": _zaxira_ogohlantirish() if rol == "Administrator" else None,
        "foydalanuvchi_roli": rol,
        "sifat_foiz": sifat.sifat if sifat else None,
        "oquv_yillari": yillar,
        "joriy_yil": joriy,
        "tanlangan_yil": tanlangan,
        "bildirishnomalar": bildirishnomalar,
        "url_name": getattr(request.resolver_match, "url_name", ""),
    }
