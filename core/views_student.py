from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from .models import DarsJadvali, TalabaKirish
from .roles import TALABA, cheklangan_rol


class UniBaseLoginView(LoginView):
    def get_success_url(self):
        rol = cheklangan_rol(self.request.user)
        if rol:
            return reverse("talaba_kabinet" if rol == TALABA else "rol_panel")
        return super().get_success_url()


class TalabaParolView(PasswordChangeView):
    template_name = "core/talaba_parol.html"
    success_url = reverse_lazy("talaba_kabinet")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and getattr(request, "cheklangan_rol", None) != TALABA:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        from django.contrib import messages
        messages.success(self.request, "Parolingiz yangilandi.")
        return super().form_valid(form)


KUNLAR = ("Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba")


@login_required
@require_safe
@never_cache
def talaba_kabinet(request):
    if getattr(request, "cheklangan_rol", None) != TALABA:
        raise PermissionDenied
    link = TalabaKirish.objects.select_related(
        "talaba__guruh__yonalish__kafedra__fakultet"
    ).filter(foydalanuvchi=request.user).first()
    if not link:
        return render(request, "core/talaba_kabinet.html")

    t = link.talaba
    bugun = timezone.localdate()
    jadval = {i: [] for i in range(1, 8)}
    for dars in t.guruh.jadval.select_related("fan", "oqituvchi").order_by("hafta_kuni", "para"):
        if dars.hafta_kuni in jadval:
            dars.vaqt = DarsJadvali.PARA_VAQTI.get(dars.para, "—")
            jadval[dars.hafta_kuni].append(dars)
    davomat_qs = t.qoldirgan_darslar.select_related("dars__fan").order_by("-sana", "-pk")
    return render(request, "core/talaba_kabinet.html", {
        "talaba": t, "guruh": t.guruh, "yonalish": t.guruh.yonalish,
        "fakultet": t.guruh.yonalish.kafedra.fakultet, "bugun": bugun,
        "bugungi_darslar": jadval[bugun.isoweekday()],
        "haftalik_jadval": [(i, KUNLAR[i - 1], jadval[i]) for i in range(1, 7)],
        "baholar": t.baholar.select_related("fan").order_by("-semestr", "fan__nomi"),
        "davomat": davomat_qs[:20],
        "qoldirilgan": davomat_qs.count(),
        "sababsiz": davomat_qs.filter(sababli=False).count(),
    })
