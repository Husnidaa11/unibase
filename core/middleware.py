import zoneinfo
from ipaddress import ip_address

from django.http import HttpResponseForbidden
from django.utils import timezone

from .models import TizimSozlamalari
from .roles import COMMON_ROUTES, ROLE_LINKS, ROLE_ROUTES, foydalanuvchi_roli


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
        if not request.user.is_authenticated:
            return None

        role = foydalanuvchi_roli(request.user)
        request.unibase_role = role
        request.unibase_role_links = ROLE_LINKS.get(role, ())
        if role == "Administrator":
            return None

        match = request.resolver_match
        allowed = COMMON_ROUTES | ROLE_ROUTES.get(role, set())
        if match and not match.namespace and match.url_name in allowed:
            return None
        return HttpResponseForbidden("Bu bo‘limga kirish uchun rolingizda ruxsat yo‘q.")
