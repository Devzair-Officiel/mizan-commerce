"""
Exporte les données d'une boutique dans une archive zip (RGPD) :
`apps.shops.data_export`.

Sur la sortie standard par défaut (le conteneur de production est en lecture
seule, /tmp limité) : seule l'archive y passe, tout message et tout journal va
sur la sortie d'erreur. Le demandeur est le propriétaire, ou `--requester-email` :
sa zakat seule est exportée.
Procédure : docs/exploitation/rgpd.md.

Usage :
    docker compose exec -T backend python manage.py export_shop_data \
        <shop_id> > export.zip
    docker compose exec -T backend python manage.py export_shop_data <shop_id> \\
        --requester-email membre@exemple.fr > export.zip
"""

import logging
import sys
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.shops.data_export import (
    RequesterNotMember,
    resolve_requester,
    write_shop_export,
)
from apps.shops.models import Shop


def _logs_to_stderr() -> None:
    """Journaux écrits sur la sortie standard (JSON en production) → sortie d'erreur."""
    loggers = [logging.getLogger()] + [
        logger
        for logger in logging.Logger.manager.loggerDict.values()
        if isinstance(logger, logging.Logger)
    ]
    for logger in loggers:
        for handler in logger.handlers:
            if isinstance(handler, logging.StreamHandler) and handler.stream in (
                sys.stdout,
                sys.__stdout__,
            ):
                handler.setStream(sys.stderr)


class Command(BaseCommand):
    help = "Exporte les données d'une boutique (zip, sortie standard par défaut)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument('shop_id', type=UUID)
        parser.add_argument('--requester-email', default=None)
        parser.add_argument(
            '--output',
            default=None,
            help='Fichier de sortie ; sortie standard par défaut.',
        )

    def handle(self, *args: object, **options: object) -> None:
        _logs_to_stderr()
        shop_id = options['shop_id']
        if not Shop.objects.filter(pk=shop_id).exists():
            raise CommandError(f'Aucune boutique {shop_id}.')
        try:
            requester = resolve_requester(shop_id, options['requester_email'])
        except RequesterNotMember:
            raise CommandError(
                'Le demandeur n’est pas membre de cette boutique.'
            ) from None
        output = options['output']
        if output:
            with open(output, 'wb') as out:
                summary = write_shop_export(shop_id, requester, out)
        else:
            summary = write_shop_export(shop_id, requester, sys.stdout.buffer)
            sys.stdout.buffer.flush()
        self.stderr.write(
            f'Export de la boutique {shop_id} : {sum(summary.rows.values())} lignes, '
            f'{summary.files} fichiers, {summary.missing_files} illisibles.'
        )
