"""
Dit pourquoi une suppression de boutique programmée s'exécutera ou non : lecture
seule, chez Stripe et dans le bucket compris. N'affiche que des ids, des codes et
des nombres. Procédure : docs/exploitation/rgpd.md, §5.

Usage :
    docker compose exec -T backend python manage.py check_shop_deletion <demande>
"""

from collections.abc import Callable
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from apps.shops.models import DataRequest
from apps.shops.shop_deletion import deletions
from apps.shops.shop_deletion_checks import (
    DeletionPostponed,
    DeletionRefused,
    check_accounts,
    check_archiving,
    check_bucket,
    check_file_keys,
    check_no_export,
    check_owner,
)
from apps.shops.shop_deletion_run import is_enabled
from apps.subscriptions.stripe_closure import (
    ClosureRefused,
    ClosureUnavailable,
    subscriptions_to_stop,
)


class Command(BaseCommand):
    help = "Contrôles d'une suppression de boutique programmée ; ne modifie rien."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument('request_id', type=UUID)

    def handle(self, *args: object, **options: object) -> None:
        request = deletions().filter(pk=options['request_id']).first()
        if request is None:
            raise CommandError('Aucune demande de suppression avec cet id.')
        due = request.due_at.isoformat() if request.due_at else '-'
        self.stdout.write(
            f'Boutique {request.shop_id} : {request.status}, échéance {due}, '
            f'code {request.error_code or "-"}'
        )
        self.stdout.write(f'Interrupteur : {"actif" if is_enabled() else "coupé"}')
        if request.status != DataRequest.Status.SCHEDULED:
            self.stdout.write('Demande non programmée : aucun contrôle à faire.')
            return
        for label, check in self._checks(request):
            self.stdout.write(f'{label} : {self._outcome(check)}')

    def _checks(self, request: DataRequest) -> list[tuple[str, Callable[[], str]]]:
        shop_id, now = request.shop_id, timezone.now()

        def owner() -> str:
            check_owner(shop_id, request.requester_id)
            return ''

        def export() -> str:
            check_no_export(shop_id)
            return ''

        def accounts() -> str:
            return f'{len(check_accounts(shop_id).user_ids)} compte(s) à supprimer'

        def files() -> str:
            count = check_bucket(shop_id, check_file_keys(shop_id).pages)
            return f'{count} fichier(s)'

        def subscription() -> str:
            stop = subscriptions_to_stop(shop_id, request.waived_until, now)
            return f'{len(stop)} abonnement(s) à arrêter'

        def archiving() -> str:
            check_archiving(request.wal_witness, request.wal_witness_at, now)
            return ''

        return [
            ('Propriétaire', owner),
            ('Export en cours', export),
            ('Comptes', accounts),
            ('Fichiers', files),
            ('Stripe', subscription),
            ('Archivage de la base', archiving),
        ]

    def _outcome(self, check: Callable[[], str]) -> str:
        try:
            detail = check()
        except (DeletionPostponed, ClosureUnavailable) as exc:
            return f'REPORT ({exc.code})'
        except (DeletionRefused, ClosureRefused) as exc:
            return f'REFUS ({exc.code})'
        return f'OK, {detail}' if detail else 'OK'
