"""Har bir talabani alohida UniBase akkauntiga bog'lash."""
import csv
import os
from pathlib import Path
from secrets import token_urlsafe

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Talaba


class Command(BaseCommand):
    help = "Bog‘lanmagan talabalar uchun akkauntlarni bir martada yaratadi."

    def add_arguments(self, parser):
        parser.add_argument(
            "--credentials-file", type=Path,
            help="Yangi tayyorlangan akkauntlar uchun dastlabki parollar yoziladigan yangi, maxfiy CSV fayl.",
        )

    def handle(self, *args, **options):
        path = options["credentials_file"]
        if path is None:
            count = self.provision()
            self.stdout.write(self.style.SUCCESS(f"{count} ta yangi talaba akkaunti yaratildi."))
            return

        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except OSError as exc:
            raise CommandError(f"Maxfiy CSV faylini yaratib bo‘lmadi: {exc}") from exc
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(("Talaba ID", "Login", "Dastlabki parol"))
            with transaction.atomic():
                self.provision()
                count = self.activate(writer)
                file.flush()
                os.fsync(file.fileno())
        self.stdout.write(self.style.SUCCESS(f"{count} ta dastlabki parol maxfiy CSV fayliga yozildi."))

    @transaction.atomic
    def provision(self):
        User = get_user_model()
        role, _ = Group.objects.get_or_create(name="Talaba")
        # Lock the shared role row so overlapping runs cannot create parallel accounts.
        role = Group.objects.select_for_update().get(pk=role.pk)
        existing = set(User.objects.values_list("username", flat=True))
        students = list(Talaba.objects.filter(akkaunt__isnull=True).order_by("pk"))
        users = []
        for student in students:
            login = f"talaba-{student.talaba_id}"
            while login in existing:
                login = f"talaba-{student.talaba_id}-{token_urlsafe(6)}"
            existing.add(login)
            users.append(User(username=login, first_name=student.ism, last_name=student.familiya,
                              password=make_password(None)))
        User.objects.bulk_create(users, batch_size=500)
        user_ids = User.objects.in_bulk([u.username for u in users], field_name="username")
        memberships = []
        for student, user in zip(students, users):
            student.akkaunt_id = user_ids[user.username].pk
            memberships.append(User.groups.through(user_id=student.akkaunt_id, group_id=role.pk))
        User.groups.through.objects.bulk_create(memberships, batch_size=500)
        Talaba.objects.bulk_update(students, ["akkaunt"], batch_size=500)
        return len(students)

    def activate(self, writer):
        User = get_user_model()
        students = (
            Talaba.objects.filter(akkaunt__groups__name="Talaba", akkaunt__username__startswith="talaba-",
                                  akkaunt__is_staff=False, akkaunt__is_superuser=False)
            .select_related("akkaunt").order_by("pk")
        )
        count = 0
        for student in students.iterator(chunk_size=250):
            user = User.objects.select_for_update().get(pk=student.akkaunt_id)
            if user.has_usable_password() or not user.is_active:
                continue
            password = token_urlsafe(24)
            user.set_password(password)
            user.save(update_fields=["password"])
            writer.writerow((student.talaba_id, user.username, password))
            count += 1
        return count
