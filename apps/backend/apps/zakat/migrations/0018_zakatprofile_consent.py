"""Lot 12e : consentement explicite (RGPD art. 9.2.a) daté sur le profil.

`consented_at` NULL pour les profils existants : consentement inconnu, l'écran
d'accord le demande. Rappel par e-mail : plus activé par défaut (Django seul, aucun
SQL ; les valeurs enregistrées ne changent pas).
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('zakat', '0017_line_ids_and_scope'),
    ]

    operations = [
        migrations.AddField(
            model_name='zakatprofile',
            name='consented_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name='zakatprofile',
            name='reminder_email_enabled',
            field=models.BooleanField(default=False),
        ),
    ]
