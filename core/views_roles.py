from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from .models import Fakultet, Kafedra, OquvYili, Yonalish
from .roles import AKADEMIK, HISOBOTCHI
from .services import fakultet_talabalari


@login_required
@require_safe
@never_cache
def rol_panel(request):
    rol = getattr(request, "cheklangan_rol", None)
    if rol == HISOBOTCHI:
        joriy = OquvYili.objects.filter(joriy=True).first()
        rows = [(f.nomi, jami, grant, jami - grant) for f, jami, grant in fakultet_talabalari(joriy)]
        ctx = {"sarlavha": "Kontingent hisoboti", "izoh": "Fakultetlar boʻyicha jamlangan koʻrsatkichlar",
               "ustunlar": ("Fakultet", "Jami", "Grant", "Kontrakt"), "rows": rows}
    elif rol == AKADEMIK:
        rows = list(Yonalish.objects.order_by("kafedra__fakultet__nomi", "kafedra__nomi", "nomi")
                    .values_list("kafedra__fakultet__nomi", "kafedra__nomi", "kod", "nomi"))
        # Kafedra yoki yoʻnalish hali biriktirilmagan tuzilmalar ham roʻyxatda koʻrinadi.
        rows.extend((f, k, "—", "—") for f, k in Kafedra.objects.filter(yonalishlar__isnull=True)
                    .order_by("fakultet__nomi", "nomi").values_list("fakultet__nomi", "nomi"))
        rows.extend((f, "—", "—", "—") for f in Fakultet.objects.filter(kafedralar__isnull=True)
                    .order_by("nomi").values_list("nomi", flat=True))
        ctx = {"sarlavha": "Akademik tuzilma", "izoh": "Fakultetlar, kafedralar va taʼlim yoʻnalishlari",
               "ustunlar": ("Fakultet", "Kafedra", "Kod", "Yoʻnalish"), "rows": rows}
    else:
        return redirect("dashboard")
    return render(request, "core/rol_panel.html", ctx)
