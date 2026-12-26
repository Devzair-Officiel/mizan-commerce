"""Statut de paiement d'une commande : une seule règle, évaluée par PostgreSQL."""

from decimal import Decimal

from django.db.models import Case, CharField, Exists, OuterRef, Value, When
from django.db.models.expressions import Combinable
from django.db.models.lookups import GreaterThan, GreaterThanOrEqual

from .models import OrderItem


def payment_status_expression(received: Combinable, total: Combinable) -> Case:
    """« payée » si le réglé couvre le total, « partielle » s'il est positif,
    sinon « non payée ». Sans aucune ligne, toujours « non payée ».

    Dans un `UPDATE`, un `F()` lit la valeur d'avant l'écriture : passer ici la
    nouvelle valeur de ce que la même écriture modifie (total ou réglé).
    """
    lines = OrderItem.objects.filter(
        order_id=OuterRef('pk'), shop_id=OuterRef('shop_id')
    )
    return Case(
        When(~Exists(lines), then=Value('unpaid')),
        When(GreaterThanOrEqual(received, total), then=Value('paid')),
        When(GreaterThan(received, Value(Decimal('0'))), then=Value('partial')),
        default=Value('unpaid'),
        output_field=CharField(),
    )
