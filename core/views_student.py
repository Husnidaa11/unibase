from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.views.decorators.http import require_safe

from .models import DarsJadvali, Talaba
from .roles import foydalanuvchi_roli


@login_required
@require_safe
def kabinet(request):
    if foydalanuvchi_roli(request.user) != "Talaba":
        return HttpResponseForbidden("Bu kabinet Talaba roli uchun.")
    student = Talaba.objects.select_related("guruh__yonalish__kafedra__fakultet").filter(akkaunt=request.user).first()
    if not student:
        return render(request, "core/student_portal.html")

    lessons = {day: [] for day in DarsJadvali.Kun.values}
    for lesson in student.guruh.jadval.select_related("fan", "oqituvchi").order_by("hafta_kuni", "para"):
        if lesson.hafta_kuni in lessons:
            lessons[lesson.hafta_kuni].append((DarsJadvali.PARA_VAQTI.get(lesson.para, "—"), lesson))
    return render(request, "core/student_portal.html", {
        "student": student,
        "schedule": [(label, lessons[day]) for day, label in DarsJadvali.Kun.choices],
        "grades": student.baholar.select_related("fan").order_by("-semestr", "fan__nomi"),
        "absences": student.qoldirgan_darslar.select_related("dars__fan").order_by("-sana")[:30],
    })
