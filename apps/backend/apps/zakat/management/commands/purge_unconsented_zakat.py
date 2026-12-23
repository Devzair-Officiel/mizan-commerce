"""
Efface les données zakat restées sans accord (RGPD art. 9.2.a, lot 12e).

Profils créés avant l'écran d'accord (`consented_at` NULL) : la personne a eu
`PURGE_DELAY_DAYS` jours depuis la mise en production pour accepter ou effacer.
Passé ce délai, profil, fiches, suivi et lignes zakat du journal partent, comme
au retrait de l'accord. Les profils acceptés ne sont jamais touchés. Puis les
lignes zakat du journal restées sans profil (d'avant le lot 12e, voir
`orphan_zakat_logs`).

Simulation par défaut ; n'agit qu'avec `--execute`. `--deployed-on` : AAAA-MM-JJ,
pas dans le futur ; refus s'il date de moins de `PURGE_DELAY_DAYS` jours.
Sortie : ids et nombres seulement.
Procédure : docs/exploitation/rgpd.md.

Usage :
    docker compose exec -T backend python manage.py purge_unconsented_zakat \
        --deployed-on AAAA-MM-JJ [--execute]
"""

from argparse import ArgumentTypeError
from datetime import date, datetime, timedelta

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db.models import Count
from django.utils import timezone

from apps.zakat.services import (
    PURGE_DELAY_DAYS,
    orphan_zakat_logs,
    purge_orphan_zakat_logs,
    purge_unconsented_profile,
    unconsented_profiles,
    zakat_data_counts,
)


def _iso_date(value: str) -> date:
    """AAAA-MM-JJ strict (`date.fromisoformat` accepte aussi 20261223 ou 2026-W52-3)."""
    try:
        return datetime.strptime(value, '%Y-%m-%d').date()
    except ValueError:
        raise ArgumentTypeError(
            f'« {value} » : date attendue au format AAAA-MM-JJ (exemple : 2027-01-15).'
        ) from None


class Command(BaseCommand):
    help = 'Efface les données zakat restées sans accord ; simulation sans --execute.'

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            '--deployed-on',
            type=_iso_date,
            required=True,
            help="Date de mise en production de l'écran d'accord (AAAA-MM-JJ).",
        )
        parser.add_argument(
            '--execute',
            action='store_true',
            help='Efface pour de bon.',
        )

    def handle(self, *args: object, **options: object) -> None:
        deployed_on: date = options['deployed_on']
        if deployed_on > timezone.localdate():
            raise CommandError(
                f'Mise en production le {deployed_on.isoformat()} : '
                'date dans le futur. Indiquez le jour où l’écran d’accord '
                'a été mis en production.'
            )
        due = deployed_on + timedelta(days=PURGE_DELAY_DAYS)
        if timezone.localdate() < due:
            raise CommandError(
                f'Mise en production le {deployed_on.isoformat()} : purge possible '
                f'à partir du {due.isoformat()} ({PURGE_DELAY_DAYS} jours).'
            )
        execute = bool(options['execute'])
        self._purge_profiles(execute)
        self._purge_orphan_logs(execute)

    def _purge_profiles(self, execute: bool) -> None:
        profiles = list(unconsented_profiles().values_list('pk', 'shop_id', 'user_id'))
        purged = 0
        for profile_id, shop_id, user_id in profiles:
            counts = zakat_data_counts(shop_id, user_id)
            detail = ', '.join(f'{label}={n}' for label, n in sorted(counts.items()))
            line = (
                f'Boutique {shop_id}, compte {user_id}, profil {profile_id} : {detail}'
            )
            if execute and not purge_unconsented_profile(profile_id):
                line += ' (accepté ou effacé entre-temps : conservé)'
            elif execute:
                purged += 1
            self.stdout.write(line)
        if execute:
            self.stdout.write(
                self.style.SUCCESS(f'{purged} profil(s) sans accord effacé(s).')
            )
        else:
            self.stdout.write(
                f'{len(profiles)} profil(s) sans accord. Simulation : rien n’a été '
                'modifié. Relancez avec --execute pour effacer.'
            )

    def _purge_orphan_logs(self, execute: bool) -> None:
        groups = list(
            orphan_zakat_logs().values('shop_id', 'user_id')
            .annotate(n=Count('pk')).order_by('shop_id', 'user_id')
        )
        for group in groups:
            self.stdout.write(
                f"Journal sans profil : boutique {group['shop_id']}, compte "
                f"{group['user_id'] or 'supprimé'} : core.AuditLog (zakat)={group['n']}"
            )
        if execute:
            deleted = purge_orphan_zakat_logs()
            self.stdout.write(self.style.SUCCESS(
                f'{deleted} ligne(s) zakat du journal sans profil effacée(s).'
            ))
        else:
            total = sum(group['n'] for group in groups)
            self.stdout.write(f'{total} ligne(s) zakat du journal sans profil.')
