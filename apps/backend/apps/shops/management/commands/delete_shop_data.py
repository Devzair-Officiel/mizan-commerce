"""
Supprime toutes les données d'une boutique (RGPD) : `apps.shops.data_removal`.

Simulation par défaut : lignes par modèle et fichiers du bucket. N'agit qu'avec
`--execute` et `--confirm-name` (nom exact de la boutique) ; aucune saisie
interactive (pas de terminal avec `exec -T`). Refuse tant qu'un abonnement
Stripe n'est pas résilié. N'affiche jamais le nom de la boutique ni d'un client.
Une boutique déjà supprimée se reprend avec `--execute --already-deleted` (sans
nom) ; un id inconnu sans cette option est refusé. Procédure :
docs/exploitation/rgpd.md.

Usage :
    docker compose exec -T backend python manage.py delete_shop_data <shop_id>
    docker compose exec -T backend python manage.py delete_shop_data <shop_id> \\
        --execute --confirm-name "Nom exact de la boutique"
    docker compose exec -T backend python manage.py delete_shop_data <shop_id> \\
        --execute --already-deleted
"""

from uuid import UUID

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.shops.data_removal import (
    RemovalReport,
    ShopRemovalRefused,
    plan_shop_removal,
    remove_shop_data,
)

LISTING = {
    None: 'Stockage non configuré : aucun fichier traité.',
    False: (
        'Le bucket ne peut pas être listé (droit de lister absent ?) : seuls les '
        'fichiers connus de la base sont comptés, sans balayage des préfixes.'
    ),
    True: 'Préfixes du bucket balayés.',
}


class Command(BaseCommand):
    help = "Supprime les données d'une boutique (RGPD) ; simulation sans --execute."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument('shop_id', type=UUID)
        parser.add_argument(
            '--execute', action='store_true', help='Supprime pour de bon.'
        )
        parser.add_argument(
            '--confirm-name',
            default=None,
            help='Nom exact de la boutique, obligatoire avec --execute.',
        )
        parser.add_argument(
            '--already-deleted',
            action='store_true',
            help='Boutique déjà supprimée : reprend son journal et ses fichiers.',
        )

    def handle(self, *args: object, **options: object) -> None:
        shop_id = options['shop_id']
        execute = bool(options['execute'])
        confirm_name = options['confirm_name']
        already_deleted = bool(options['already_deleted'])
        if already_deleted and not execute:
            raise CommandError('--already-deleted ne sert qu’avec --execute.')
        if execute and not already_deleted and not confirm_name:
            raise CommandError(
                '--execute exige --confirm-name "<nom exact de la boutique>" '
                '(ou --already-deleted pour une boutique déjà supprimée).'
            )
        try:
            if not execute:
                report = plan_shop_removal(shop_id)
            else:
                report = remove_shop_data(
                    shop_id, confirm_name, already_deleted=already_deleted
                )
        except ShopRemovalRefused as exc:
            raise CommandError(str(exc)) from None
        self._report(report)

    def _report(self, report: RemovalReport) -> None:
        if not report.shop_found and report.executed:
            self.stdout.write(
                f'Boutique {report.shop_id} déjà supprimée : restes repris '
                '(journal, fichiers sous ses préfixes).'
            )
        elif not report.shop_found:
            self.stdout.write(
                f'Aucune boutique {report.shop_id} : seuls ses restes éventuels '
                '(journal, fichiers sous ses préfixes) sont comptés.'
            )
        verb = 'supprimées' if report.executed else 'à supprimer'
        self.stdout.write(f'Boutique {report.shop_id}, lignes {verb} :')
        for label, count in report.counts.items():
            if count:
                self.stdout.write(f'  {label}: {count}')
        self.stdout.write(LISTING[report.listing_ok])
        if report.public_pages:
            # Préfixes introuvables une fois les lignes supprimées : au registre.
            self.stdout.write(
                'Pages publiques traitées (ids à recopier dans le registre) : '
                + ', '.join(str(pk) for pk in report.public_pages)
            )
        if report.executed:
            self.stdout.write(
                f'Fichiers supprimés : {report.files_deleted}, '
                f'échecs : {report.files_failed}'
            )
            self.stdout.write(self.style.SUCCESS('Suppression terminée.'))
        else:
            self.stdout.write(f'Fichiers à supprimer : {report.file_keys}')
            option = (
                '--confirm-name "<nom exact>"'
                if report.shop_found
                else '--already-deleted (si elle a bien été supprimée)'
            )
            self.stdout.write(
                f'Simulation : rien n’a été modifié. Relancez avec --execute {option}.'
            )
