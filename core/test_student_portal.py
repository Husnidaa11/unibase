from datetime import date
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (Baho, DarsJadvali, Davomat, Fakultet, Fan, Guruh, Kafedra, OquvYili,
                     Talaba, TalabaKirish, Tuman, Viloyat, Yonalish)
from .roles import TALABA


class StudentPortalTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.today = date(2026, 12, 7)
        year = OquvYili.objects.create(nomi="2026/2027", boshlanish=date(2026, 9, 1),
                                      tugash=date(2027, 6, 30), joriy=True)
        faculty = Fakultet.objects.create(nomi="Axborot texnologiyalari", qisqa_nomi="AT", kod="AT")
        department = Kafedra.objects.create(nomi="Dasturlash", fakultet=faculty)
        course = Yonalish.objects.create(nomi="Dasturiy injiniring", kod="DI01", kafedra=department)
        region = Viloyat.objects.create(nomi="Toshkent")
        district = Tuman.objects.create(viloyat=region, nomi="Toshkent")
        for index, family, subject in ((1, "Sinovchi", "Algoritmlar"), (2, "BoshqaTalaba", "BoshqaFan")):
            group = Guruh.objects.create(nomi=f"DI-2{index}", yonalish=course, kurs=2, qabul_yili=year)
            student = Talaba.objects.create(talaba_id=f"U2601000{index}", familiya=family, ism="Talaba",
                                           jins="E", tugilgan_sana=date(2007, 1, index), jshshir=f"1234567890123{index}",
                                           pasport=f"AA123456{index}", tuman=district, guruh=group,
                                           tolov_turi="kontrakt", royxatga_olingan=year.boshlanish)
            fan = Fan.objects.create(nomi=subject, kafedra=department)
            lesson = DarsJadvali.objects.create(guruh=group, hafta_kuni=1, para=1, fan=fan, xona="204")
            Baho.objects.create(talaba=student, fan=fan, ball=96 if index == 1 else 72, semestr=3, sana=cls.today)
            Davomat.objects.create(talaba=student, dars=lesson, sana=cls.today, sababli=(index == 1))
            setattr(cls, f"student{index}", student)
        cls.user = User.objects.create_user(username="learner", password="Talaba2026!")
        cls.user.groups.add(Group.objects.get(name=TALABA))
        TalabaKirish.objects.create(foydalanuvchi=cls.user, talaba=cls.student1)

    def test_login_shows_own_profile_and_schedule_grade_attendance_only(self):
        with patch("core.views_student.timezone.localdate", return_value=self.today):
            r = self.client.post(reverse("login") + f"?next={reverse('admin_panel')}",
                                 {"username": "learner", "password": "Talaba2026!"}, follow=True)
        self.assertEqual(r.redirect_chain[-1][0], reverse("talaba_kabinet"))
        for label in ("Sinovchi Talaba", "DI-21", "Bugungi darslar", "Haftalik jadval", "Algoritmlar",
                      "Xona 204", "96/100", "Sababli"):
            self.assertContains(r, label)
        for label in ("BoshqaTalaba", "BoshqaFan", "72/100", self.student1.jshshir, self.student1.pasport):
            self.assertNotContains(r, label)
        self.assertEqual(len(r.context["bugungi_darslar"]), 1)
        self.assertEqual(r.context["qoldirilgan"], 1)
        self.assertIn("no-store", r.headers["Cache-Control"])

    def test_cannot_switch_subject_or_access_staff_endpoints(self):
        self.client.force_login(self.user)
        r = self.client.get(reverse("talaba_kabinet"), {"talaba": self.student2.pk, "guruh": self.student2.guruh_id})
        self.assertContains(r, "Sinovchi Talaba")
        self.assertNotContains(r, "BoshqaTalaba")
        for name, args in (("talaba_detail", [self.student2.pk]), ("talabalar_excel", []), ("qidiruv", []),
                           ("guruhlar", []), ("admin_panel", []), ("rol_panel", [])):
            with self.subTest(url=name):
                self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 403)
        self.assertEqual(self.client.post(reverse("talaba_kabinet")).status_code, 403)

    def test_link_stays_restricted_if_membership_is_removed(self):
        self.user.groups.clear()
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("talaba_kabinet"))
        self.assertEqual(self.client.get(reverse("talabalar")).status_code, 403)

    def test_unlinked_student_sees_help_instead_of_records(self):
        TalabaKirish.objects.filter(foydalanuvchi=self.user).delete()
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("talaba_kabinet")), "profili biriktirilmagan")
        self.assertEqual(self.client.get(reverse("talabalar")).status_code, 403)

    def test_student_password_change_requires_old_password_and_keeps_session(self):
        self.client.force_login(self.user)
        url = reverse("talaba_kabinet_parol")
        r = self.client.post(url, {"old_password": "wrong", "new_password1": "Yangisi77!", "new_password2": "Yangisi77!"})
        self.assertIn("old_password", r.context["form"].errors)
        r = self.client.post(url, {"old_password": "Talaba2026!", "new_password1": "Yangisi77!", "new_password2": "Yangisi77!"})
        self.assertRedirects(r, reverse("talaba_kabinet"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Yangisi77!"))

    def test_admin_links_a_student_by_unique_id_and_cannot_reassign(self):
        admin = User.objects.create_superuser(username="boss", password="Admin2026!")
        self.client.force_login(admin)
        role_id = Group.objects.get(name=TALABA).pk
        data = {"username": "newlearner", "rol": role_id, "parol": "Talaba2026!", "is_active": "on"}
        create = reverse("foydalanuvchi_yangi")
        for kod in ("", "BADID", self.student1.talaba_id):
            self.assertIn("talaba_kodi", self.client.post(create, {**data, "talaba_kodi": kod}).context["form"].errors)
        r = self.client.post(create, {**data, "talaba_kodi": self.student2.talaba_id.lower()})
        self.assertRedirects(r, reverse("admin_panel"), fetch_redirect_response=False)
        created = User.objects.get(username="newlearner")
        self.assertEqual(created.talaba_kirish.talaba_id, self.student2.pk)
        self.assertFalse(created.is_staff)
        role = Group.objects.get(name="Administrator")
        r = self.client.post(reverse("foydalanuvchi_edit", args=[created.pk]),
                             {**data, "rol": role.pk, "talaba_kodi": self.student1.talaba_id})
        self.assertRedirects(r, reverse("admin_panel"), fetch_redirect_response=False)
        self.assertEqual(created.groups.get().name, TALABA)
        self.assertEqual(created.talaba_kirish.talaba_id, self.student2.pk)
