from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from .models import Fakultet, Kafedra, Yonalish
from .roles import AKADEMIK, HISOBOTCHI


class RoleWorkspaceTest(TestCase):
    def setUp(self):
        faculty = Fakultet.objects.create(nomi="Sinov fakulteti", qisqa_nomi="Sinov", kod="SN")
        department = Kafedra.objects.create(fakultet=faculty, nomi="Sinov kafedrasi")
        Yonalish.objects.create(nomi="Sinov yoʻnalishi", kafedra=department, kod="SN1")

    def role_user(self, name):
        user = User.objects.create_user(username="kuzatuvchi", password="Sinov2026!")
        user.groups.add(Group.objects.get(name=name))
        return user

    def test_reports_login_and_aggregate_only(self):
        user = self.role_user(HISOBOTCHI)
        r = self.client.post(reverse("login"), {"username": user.username, "password": "Sinov2026!"}, follow=True)
        self.assertEqual(r.redirect_chain[-1][0], reverse("rol_panel"))
        self.assertContains(r, "Kontingent hisoboti")
        self.assertContains(r, "Sinov fakulteti")
        self.assertNotContains(r, "Sinov kafedrasi")
        self.assertNotContains(r, reverse("admin_panel"))
        self.assertNotContains(r, reverse("qidiruv"))
        self.assertIn("no-store", r.headers["Cache-Control"])

    def test_academic_role_can_read_structure_but_not_student_records_or_settings(self):
        user = self.role_user(AKADEMIK)
        self.client.force_login(user)
        r = self.client.get(reverse("rol_panel"))
        for label in ("Akademik tuzilma", "Sinov fakulteti", "Sinov kafedrasi", "Sinov yoʻnalishi"):
            self.assertContains(r, label)
        self.assertNotContains(r, "Kontingent hisoboti")
        for name in ("talabalar", "qidiruv", "admin_panel", "smart_reports", "admin:index", "zaxira_yuklash"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        for name in ("rol_panel", "sozlamalar_saqlash", "zaxira_yarat", "fakultet_yangi"):
            with self.subTest(name=name):
                self.assertEqual(self.client.post(reverse(name)).status_code, 403)
        self.client.post(reverse("logout"))
        self.assertRedirects(self.client.get(reverse("rol_panel")), reverse("login") + "?next=" + reverse("rol_panel"),
                             fetch_redirect_response=False)

    def test_admin_can_assign_new_roles_without_granting_staff_access(self):
        admin = User.objects.create_superuser(username="boss", password="Sinov2026!")
        self.client.force_login(admin)
        for index, name in enumerate((HISOBOTCHI, AKADEMIK)):
            self.assertContains(self.client.get(reverse("foydalanuvchi_yangi")), name)
            r = self.client.post(reverse("foydalanuvchi_yangi"), {
                "username": f"test{index}", "parol": "Sinov2026!", "rol": Group.objects.get(name=name).pk,
                "is_active": "on"
            })
            self.assertRedirects(r, reverse("admin_panel"), fetch_redirect_response=False)
            created = User.objects.get(username=f"test{index}")
            self.assertFalse(created.is_staff)
            self.assertFalse(created.is_superuser)
            self.assertEqual(created.groups.get().name, name)
        self.assertEqual(self.client.get(reverse("admin_panel")).status_code, 200)

    def test_restricted_role_does_not_gain_access_from_additional_operator_group(self):
        user = self.role_user(HISOBOTCHI)
        user.groups.add(Group.objects.get(name="Operator"))
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("talabalar")).status_code, 403)
        self.assertContains(self.client.get(reverse("rol_panel")), HISOBOTCHI)
