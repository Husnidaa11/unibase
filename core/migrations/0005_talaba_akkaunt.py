from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0004_profil_baholar"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="talaba",
            name="akkaunt",
            field=models.OneToOneField(
                settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.SET_NULL,
                related_name="unibase_talaba", null=True, blank=True,
                verbose_name="Talaba akkaunti", limit_choices_to={"groups__name": "Talaba"},
            ),
        ),
    ]
