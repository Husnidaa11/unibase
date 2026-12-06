import zoneinfo
from ipaddress import ip_address

from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.utils import timezone

from .models import TizimSozlamalari
from .roles import TALABA, cheklangan_rol


def _ip(request):
    fwd = request.META.get("HTTP_X_FORWARDED_FOR")
    raw = (fwd.split(",")[0] if fwd else request.META.get("REMOTE_ADDR", "")).strip()
    try:
        return str(ip_address(raw))
    except ValueError:
        return raw


class SozlamalarMiddleware:
    """Tizim sozlamalarini har bir so'rovda qo'llaydi: vaqt zonasi, sessiya muddati, IP cheklovi."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            s = TizimSozlamalari.ol()
        except Exception:  # migratsiyadan oldin jadval bo'lmasligi mumkin
            return self.get_response(request)
        request.sozlamalar = s
        try:
            timezone.activate(zoneinfo.ZoneInfo(s.vaqt_zonasi))
        except Exception:
            timezone.deactivate()
        if s.ip_cheklov and s.ruxsat_ip.strip():
            ruxsat = {"127.0.0.1", "::1"}
            for value in s.ruxsat_ip.splitlines():
                try:
                    ruxsat.add(str(ip_address(value.strip())))
                except ValueError:
                    continue
            if _ip(request) not in ruxsat:
                return HttpResponseForbidden("Ushbu IP manzildan tizimga kirish taqiqlangan.")
        if s.sessiya_cheklov and request.user.is_authenticated:
            # Faolsizlik muddati: har bir so'rovda yangilanadi
            request.session.set_expiry(s.sessiya_daqiqa * 60)
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        request.cheklangan_rol = cheklangan_rol(request.user)
        if not request.cheklangan_rol:
            return None
        name = request.resolver_match.view_name
        if name in {"login", "logout", "manifest", "service_worker"}:
            return None
        if name == "talaba_kabinet_parol" and request.cheklangan_rol == TALABA:
            return None
        if request.method in {"GET", "HEAD"}:
            if name == "dashboard":
                return redirect("talaba_kabinet" if request.cheklangan_rol == TALABA else "rol_panel")
            if name == ("talaba_kabinet" if request.cheklangan_rol == TALABA else "rol_panel"):
                return None
        return HttpResponseForbidden("Ushbu bo‘lim sizning rolingiz uchun ochiq emas.")
