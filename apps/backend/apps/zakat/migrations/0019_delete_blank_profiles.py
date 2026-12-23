"""Lot 12e : supprime les profils vierges, ouverts par une simple lecture (bandeau du
tableau de bord, visite de la zakat) sans aucune saisie.

Vierge : jour J, calendrier, choix d'avis et prix du gramme à NULL, part à 100 %,
rappel resté à sa valeur d'origine (activé) et aucune fiche de la personne dans la
boutique. Une seule donnée saisie suffit à garder le profil. Retour arrière sans
effet : un profil vierge ne contenait rien.
"""

from decimal import Decimal

from django.db import migrations
from django.db.models import Exists, OuterRef


def delete_blank_profiles(apps, schema_editor):
    Profile = apps.get_model('zakat', 'ZakatProfile')
    Calculation = apps.get_model('zakat', 'ZakatCalculation')
    calculations = Calculation.objects.filter(
        shop_id=OuterRef('shop_id'),
        user_id=OuterRef('user_id'),
    )
    Profile.objects.filter(
        ~Exists(calculations),
        hawl_date__isnull=True,
        calendar__isnull=True,
        nisab_method__isnull=True,
        nisab_unit_price__isnull=True,
        nisab_price_updated_at__isnull=True,
        stock_valuation__isnull=True,
        receivables_mode__isnull=True,
        debts_mode__isnull=True,
        ownership_share=Decimal('100'),
        reminder_email_enabled=True,
        consented_at__isnull=True,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ('zakat', '0018_zakatprofile_consent'),
    ]

    operations = [
        migrations.RunPython(delete_blank_profiles, migrations.RunPython.noop),
    ]
