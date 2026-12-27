"""Facture liée à une commande : paiement et annulation propagés (URS-110, URS-112)."""

import logging
from datetime import datetime
from decimal import Decimal

from django.db.models import Case, DecimalField, F, Q, QuerySet, Value, When
from django.db.models.functions import Least, Round
from django.db.models.lookups import GreaterThanOrEqual
from django.utils import timezone

from apps.orders.models import Order

from .models import FULLY_CREDITED, Invoice

logger = logging.getLogger(__name__)

# Net dû de la facture, dans l'unité des prix de la commande. La commande ne
# connaît pas la TVA que la facture ajoute (dette HT/TTC du plan) : comparer le
# réglé au TTC laisserait « émise » la facture d'une commande soldée. On compare
# donc à la base avant TVA, réduite dans la proportion des avoirs et arrondie au
# centime. Une fois la dette réglée : `F('total_ttc') - F('credited_total')`.
# TTC nul : rien n'est dû, et aucune division.
ORDER_BASE = F('subtotal_ht') - F('discount_amount') + F('shipping_amount')
NET_DUE_ON_ORDER = Case(
    When(total_ttc=0, then=Value(Decimal('0'))),
    default=Round(
        ORDER_BASE * (F('total_ttc') - F('credited_total')) / F('total_ttc'),
        precision=2,
    ),
    output_field=DecimalField(max_digits=12, decimal_places=2),
)
# Chaque avoir arrondit sa TVA : le net dû ramené à la base peut dépasser d'un
# centime le prix exact des articles gardés. Sans avoir, aucun écart possible.
CREDIT_ROUNDING = Decimal('0.01')


def sync_invoice_from_order(order: Order) -> None:
    """Aligne la facture liée sur la commande, en une seule écriture SQL.

    Règles, par priorité :
    1. Commande annulée → facture annulée, sauf facture créditée : l'avoir l'a
       déjà corrigée, elle reste telle quelle et le cas est journalisé. Jamais
       d'erreur : l'annulation de la commande doit aboutir.
    2. Facture entièrement créditée → émise (« Créditée »), quel que soit le réglé.
    3. Réglé de la commande ≥ net dû de la facture (`NET_DUE_ON_ORDER`, à un
       centime près si elle a un avoir) → payée, même si la commande est
       redevenue partielle par un article ajouté après l'émission.
    4. Sinon → émise.

    Lignes et montants facturés ne changent jamais.
    Le règlement est plafonné au net dû (TTC − avoirs), calculé par PostgreSQL
    sur la ligne verrouillée par l'écriture : un avoir émis en même temps est
    pris en compte. Une facture annulée (état terminal légal) ne change plus.
    Appelée depuis `orders.services` après tout changement de total, de paiement
    ou d'annulation, à l'émission de la facture et à celle d'un avoir
    (`credit_notes`), commande verrouillée.
    """
    invoices = Invoice.objects.filter(
        shop_id=order.shop_id,
        order=order,
        kind=Invoice.KIND_INVOICE,
        status__in=(Invoice.STATUS_ISSUED, Invoice.STATUS_PAID),
    )
    now = timezone.now()
    order_paid = Value(Decimal(str(order.amount_paid or 0)))
    received = Least(order_paid, F('total_ttc') - F('credited_total'))
    if order.status == 'cancelled':
        _cancel(invoices, order, received, now)
        return
    covered = _covered(Decimal(str(order.amount_paid or 0)))
    invoices.update(
        amount_paid=received,
        status=Case(
            When(covered, then=Value(Invoice.STATUS_PAID)),
            default=Value(Invoice.STATUS_ISSUED),
        ),
        # Valeurs d'avant l'écriture : une facture déjà payée garde sa date.
        paid_at=Case(
            When(covered & Q(status=Invoice.STATUS_PAID), then=F('paid_at')),
            When(covered, then=Value(now)),
            default=Value(None),
        ),
        updated_at=now,
    )


def _covered(paid: Decimal) -> Q:
    """Le réglé couvre-t-il le net dû ? Tolérance d'un centime avec un avoir."""
    settled = Q(GreaterThanOrEqual(Value(paid), NET_DUE_ON_ORDER))
    # Rien de réglé : la tolérance ne solde pas une facture où il reste 0,01 dû.
    if paid > 0:
        tolerant = GreaterThanOrEqual(Value(paid + CREDIT_ROUNDING), NET_DUE_ON_ORDER)
        settled |= Q(credited_total__gt=0) & Q(tolerant)
    return ~FULLY_CREDITED & settled


def _cancel(invoices: QuerySet, order: Order, received: Least, now: datetime) -> None:
    cancelled = invoices.filter(credited_total=0).update(
        status=Invoice.STATUS_CANCELLED,
        amount_paid=received,
        cancelled_at=now,
        updated_at=now,
    )
    if not cancelled and invoices.filter(credited_total__gt=0).exists():
        logger.warning(
            'Commande %s annulée : facture créditée laissée inchangée (boutique %s).',
            order.pk,
            order.shop_id,
        )
