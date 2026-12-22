"""
Efface un client à sa demande (RGPD) : `apps.customers.erasure`.

Simulation par défaut : nombre de lignes touchées, brouillons supprimés,
factures et commandes non payées à régler avant. N'agit qu'avec `--execute`.
N'affiche jamais le nom du client : ids, numéros de document et nombres.
Procédure : docs/exploitation/rgpd.md.

Usage :
    docker compose exec -T backend python manage.py erase_customer \
        <shop_id> <customer_id> [--execute]
"""

from uuid import UUID

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.customers.erasure import (
    CustomerNotFound,
    ErasurePlan,
    erase_customer,
    plan_customer_erasure,
)


class Command(BaseCommand):
    help = 'Efface un client (RGPD) ; simulation sans --execute.'

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument('shop_id', type=UUID)
        parser.add_argument('customer_id', type=UUID)
        parser.add_argument(
            '--execute',
            action='store_true',
            help='Efface pour de bon.',
        )

    def handle(self, *args: object, **options: object) -> None:
        shop_id, customer_id = options['shop_id'], options['customer_id']
        execute = bool(options['execute'])
        try:
            plan = (erase_customer if execute else plan_customer_erasure)(
                shop_id, customer_id
            )
        except CustomerNotFound:
            raise CommandError(
                f'Aucun client {customer_id} dans la boutique {shop_id}.'
            ) from None
        if plan.already_erased:
            self.stdout.write(f'Client {customer_id} déjà effacé : rien à faire.')
            return
        self._report(plan)
        if execute:
            self.stdout.write(self.style.SUCCESS(f'Client {customer_id} effacé.'))
        else:
            self.stdout.write(
                'Simulation : rien n’a été modifié. '
                'Relancez avec --execute pour effacer.'
            )

    def _report(self, plan: ErasurePlan) -> None:
        self.stdout.write(f'Boutique {plan.shop_id}, client {plan.customer_id}')
        for label, count in sorted(plan.counts.items()):
            self.stdout.write(f'  {label}: {count}')
        for draft_id in plan.draft_invoice_ids:
            self.stdout.write(f'  brouillon de facture supprimé : {draft_id}')
        if plan.unpaid_invoice_numbers:
            self.stdout.write(
                self.style.WARNING(
                    'Factures émises non payées (conservées) : '
                    + ', '.join(plan.unpaid_invoice_numbers)
                )
            )
        if plan.unpaid_order_numbers:
            self.stdout.write(
                self.style.WARNING(
                    'Commandes non soldées (conservées) : '
                    + ', '.join(plan.unpaid_order_numbers)
                )
            )
