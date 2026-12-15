"""Passage d'un article existant au stock commun (lot 5), tout ou rien.

Les formats choisis reçoivent leur contenu ; le stock commun est créé et reçoit
Σ stock × contenu (négatifs compris) par un ajustement « Reçu des formats » ;
chaque format est ramené à zéro par un ajustement « Transféré au stock
commun », puis puise dans le stock commun. L'historique des formats est gardé.
Aucune annulation : le retour au stock par format est manuel.

Ordre des verrous (tous les chemins, pour éviter un interblocage) : la ligne de
l'article d'abord, puis le stock commun, puis les formats par id croissant. Le
stock commun créé ici est invisible des autres transactions jusqu'au commit :
le verrouiller après les formats ne croise aucun autre chemin. La ligne de
l'article est verrouillée en `FOR NO KEY UPDATE` : l'insertion d'une ligne qui
la référence (format, ligne de commande) n'attend pas.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING

from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.core.audit import log_action
from apps.stock.errors import StockRuleError
from apps.stock.services import create_movement
from apps.stock.units import UNIT_FAMILIES, UnitConversionError, convert, exact_quantity

from .models import Product, ProductVariant
from .services import check_stock_pools, create_stock_pool, set_stock_source

if TYPE_CHECKING:
    from apps.accounts.models import User

__all__ = (
    'ConversionPlan',
    'ConversionStaleError',
    'FormatContent',
    'OpenOrders',
    'OpenOrdersError',
    'RECEIVED_REASON',
    'TRANSFERRED_REASON',
    'convert_to_common_stock',
    'preview_conversion',
)

# Motifs système, en français comme « Stock initial » (pas de traduction des
# motifs enregistrés).
RECEIVED_REASON = 'Reçu des formats'
TRANSFERRED_REASON = 'Transféré au stock commun'

# Commandes qui bloquent : leur réservation peut encore changer (quantités,
# lignes) ; une commande expédiée garde sa réservation, libérée sur le stock
# commun si elle est annulée après la conversion.
BLOCKING_STATUSES = ('to_prepare', 'prepared')
OPEN_ORDERS_LISTED = 5

_CENT = Decimal('0.01')
_ZERO = Decimal('0')


class ConversionStaleError(StockRuleError):
    """Stock ou valeurs changés depuis l'aperçu : rien n'est enregistré."""

    def __init__(self) -> None:
        super().__init__(
            'Le stock a changé pendant votre saisie : vérifiez les nouveaux chiffres.'
        )


class OpenOrdersError(StockRuleError):
    """Des commandes à préparer ou préparées réservent les formats choisis."""

    def __init__(self, numbers: Sequence[str], count: int) -> None:
        self.numbers = list(numbers)
        self.count = count
        super().__init__(
            'Des commandes à préparer ou préparées réservent ces formats : '
            "expédiez-les ou annulez-les d'abord."
        )


@dataclass(frozen=True)
class FormatContent:
    """Format choisi, son contenu saisi et, à la confirmation, son stock attendu."""

    variant_id: uuid.UUID
    unit: str
    base_quantity: Decimal
    expected_stock: Decimal | None = None


@dataclass(frozen=True)
class ConversionLine:
    variant: ProductVariant
    content: Decimal  # dans l'unité du stock commun
    quantity: Decimal  # stock × contenu, exact
    unit_selling_price: Decimal  # prix de vente par unité, information seulement


@dataclass(frozen=True)
class OpenOrders:
    """Commandes à préparer ou préparées qui réservent les formats choisis."""

    numbers: list[str]  # les plus anciennes, OPEN_ORDERS_LISTED au plus
    count: int


@dataclass(frozen=True)
class ConversionPlan:
    unit: str
    lines: list[ConversionLine]
    quantity: Decimal
    counted_quantity: Decimal
    purchase_value_before: Decimal
    sale_value_before: Decimal
    proposed_purchase_price: Decimal | None
    unpriced: list[ProductVariant]
    open_orders: OpenOrders

    def value_after(self, price: Decimal | None) -> Decimal:
        """Valeur du stock commun à ce prix par unité (0 sans prix)."""
        if price is None:
            return _ZERO.quantize(_CENT)
        return _round(self.counted_quantity * price)


def _round(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _family(unit: str) -> str | None:
    family = UNIT_FAMILIES.get(unit)
    return family[0] if family else None


def _content(variant: ProductVariant, item: FormatContent, unit: str) -> Decimal:
    """Contenu saisi, dans l'unité du stock commun. Un format vendu au poids,
    au volume ou à la longueur (vrac) garde son contenu."""
    name = variant.packaging_name
    if variant.unit != 'piece' and _family(variant.unit) != _family(unit):
        raise UnitConversionError(
            f'« {name} » se vend en {variant.unit} : il ne passe pas dans un '
            f'stock commun en {unit}.'
        )
    if _family(item.unit) != _family(unit):
        raise UnitConversionError(
            f'« {name} » : {item.unit} ne se convertit pas en {unit}.'
        )
    content = convert(item.base_quantity, item.unit, unit)
    if variant.unit != 'piece' and content != convert(
        variant.base_quantity, variant.unit, unit
    ):  # noqa: E501
        raise UnitConversionError(
            f'« {name} » se vend en {variant.unit} : son contenu ne change pas.'
        )
    return content


def _line(variant: ProductVariant, item: FormatContent, unit: str) -> ConversionLine:
    content = _content(variant, item, unit)
    try:
        quantity = exact_quantity(variant.stock_quantity * content)
    except UnitConversionError:
        raise UnitConversionError(
            f'« {variant.packaging_name} » : {variant.stock_quantity.normalize():f} × '
            f'{content.normalize():f} {unit} a plus de 3 décimales.'
        ) from None
    return ConversionLine(
        variant,
        content,
        quantity,
        _round(variant.selling_price / content),
    )


def _product_errors(product: Product, variants: Sequence[ProductVariant]) -> list[str]:
    if product.type != 'product':
        return ["Un service n'a pas de stock commun."]
    others = ProductVariant.objects.filter(shop_id=product.shop_id, product=product)
    if others.filter(is_stock_pool=True).exists():
        return ['Cet article a déjà un stock commun.']
    if others.count() < 2:
        return ['Un article à un seul format garde son stock par format.']
    if not variants:
        return ['Choisissez au moins un format.']
    if not any(v.is_active for v in variants):
        return ['Choisissez au moins un format en vente.']
    return []


def _chosen_variants(
    product: Product,
    items: Sequence[FormatContent],
    *,
    lock: bool,
) -> list[ProductVariant]:
    """Formats choisis, de l'article, triés par id (ordre des verrous)."""
    ids = [item.variant_id for item in items]
    if len(set(ids)) != len(ids):
        raise ValidationError({'formats': ['Un format est choisi deux fois.']})
    qs = ProductVariant.objects.filter(
        shop_id=product.shop_id,
        product=product,
        pk__in=ids,
    ).order_by('pk')
    variants = list(qs.select_for_update() if lock else qs)
    if len(variants) != len(ids):
        raise ValidationError(
            {'formats': ["Un format n'appartient pas à cet article."]}
        )  # noqa: E501
    return variants


def _lines(
    variants: Sequence[ProductVariant],
    items: Sequence[FormatContent],
    unit: str,
) -> list[ConversionLine]:
    """Une ligne par format, dans l'ordre de la demande ; erreurs par format."""
    by_pk = {v.pk: v for v in variants}
    lines: list[ConversionLine] = []
    errors: list[dict[str, list[str]]] = []
    for item in items:
        variant = by_pk[item.variant_id]
        try:
            lines.append(_line(variant, item, unit))
            errors.append({})
        except UnitConversionError as exc:
            errors.append({'base_quantity': [str(exc)]})
    if any(errors):
        raise ValidationError({'formats': errors})
    return lines


def _counted(variant: ProductVariant) -> bool:
    """Compté par la zakat et la valeur du stock : actif, article actif, stock > 0."""
    return (
        variant.is_active and variant.product.is_active and variant.stock_quantity > 0
    )


def _proposed_price(lines: Sequence[ConversionLine]) -> Decimal | None:
    """Prix d'achat moyen pondéré par unité : valeur de départ seulement (les
    entrées suivantes remplacent le prix, décision 6)."""
    priced = [
        line
        for line in lines
        if line.variant.stock_quantity > 0 and line.variant.purchase_price is not None
    ]
    content = sum((line.quantity for line in priced), _ZERO)
    if content == 0:
        return None
    value = sum(
        (line.variant.stock_quantity * line.variant.purchase_price for line in priced),
        _ZERO,
    )  # noqa: E501
    return _round(value / content)


def _plan(
    product: Product,
    unit: str,
    lines: list[ConversionLine],
    open_orders: OpenOrders,
) -> ConversionPlan:
    counted = [line.variant for line in lines if _counted(line.variant)]
    quantity = sum((line.quantity for line in lines), _ZERO)
    return ConversionPlan(
        unit=unit,
        lines=lines,
        quantity=quantity,
        counted_quantity=max(quantity, _ZERO) if product.is_active else _ZERO,
        purchase_value_before=_round(
            sum(
                (
                    v.stock_quantity * v.purchase_price
                    for v in counted
                    if v.purchase_price is not None
                ),  # noqa: E501
                _ZERO,
            )
        ),
        sale_value_before=_round(
            sum((v.stock_quantity * v.selling_price for v in counted), _ZERO)
        ),  # noqa: E501
        proposed_purchase_price=_proposed_price(lines),
        unpriced=[
            line.variant
            for line in lines
            if line.variant.stock_quantity > 0 and line.variant.purchase_price is None
        ],
        open_orders=open_orders,
    )


def _build_plan(
    product: Product,
    unit: str,
    items: Sequence[FormatContent],
    *,
    lock: bool,
) -> ConversionPlan:
    if unit not in UNIT_FAMILIES:
        raise ValidationError({'unit': ['Unité inconnue.']})
    variants = _chosen_variants(product, items, lock=lock)
    for variant in variants:
        variant.product = product
    errors = _product_errors(product, variants)
    if errors:
        raise ValidationError({'product': errors})
    lines = _lines(variants, items, unit)
    return _plan(product, unit, lines, _open_orders(product, variants))


def preview_conversion(
    product: Product,
    unit: str,
    items: Sequence[FormatContent],
) -> ConversionPlan:
    """Aperçu sans verrou ni écriture : quantités et valeurs avant la
    conversion, et commandes ouvertes signalées (refusées à la confirmation)."""
    return _build_plan(product, unit, items, lock=False)


def _open_orders(product: Product, variants: Sequence[ProductVariant]) -> OpenOrders:
    """Même requête pour l'aperçu (signalées) et la confirmation (refusées)."""
    from apps.orders.models import Order

    numbers = list(
        Order.objects.filter(
            shop_id=product.shop_id,
            status__in=BLOCKING_STATUSES,
            stock_reserved=True,
            items__variant__in=variants,
        )
        .distinct()
        .order_by('created_at')
        .values_list('order_number', flat=True)
    )
    return OpenOrders(numbers[:OPEN_ORDERS_LISTED], len(numbers))


def _check_open_orders(plan: ConversionPlan) -> None:
    if plan.open_orders.count:
        raise OpenOrdersError(plan.open_orders.numbers, plan.open_orders.count)


def _check_expected(
    plan: ConversionPlan,
    items: Sequence[FormatContent],
    values_before: tuple[Decimal, Decimal],
) -> None:
    """Le stock de chaque format et les valeurs « avant », relus sous verrou,
    sont ceux que le commerçant a vus ; sinon refus."""
    stocks = {line.variant.pk: line.variant.stock_quantity for line in plan.lines}
    if any(item.expected_stock != stocks[item.variant_id] for item in items):
        raise ConversionStaleError()
    if values_before != (plan.purchase_value_before, plan.sale_value_before):
        raise ConversionStaleError()


def _check_gap(
    plan: ConversionPlan,
    purchase_price: Decimal | None,
    selling_price: Decimal,
    acknowledged: bool,
) -> None:
    gap = (
        plan.value_after(purchase_price) != plan.purchase_value_before
        or plan.value_after(selling_price) != plan.sale_value_before
    )
    if gap and not acknowledged:
        raise ValidationError(
            {
                'gap_acknowledged': [
                    "Confirmez avoir pris connaissance de l'écart de valeur."
                ],  # noqa: E501
            }
        )


def _move_stock(plan: ConversionPlan, pool: ProductVariant, user: User) -> None:
    """Chaque format à zéro, puis la somme sur le stock commun (aucun mouvement
    nul). Les formats ne puisent pas encore : leurs ajustements sont acceptés."""
    shop = pool.shop
    for line in plan.lines:
        stock = line.variant.stock_quantity
        if stock != 0:
            create_movement(
                shop,
                line.variant,
                'adjustment',
                -stock,
                reason=TRANSFERRED_REASON,
                created_by=user,
            )
    if plan.quantity != 0:
        create_movement(
            shop,
            pool,
            'adjustment',
            plan.quantity,
            reason=RECEIVED_REASON,
            created_by=user,
        )


def _attach_formats(
    plan: ConversionPlan,
    items: Sequence[FormatContent],
    pool: ProductVariant,
    user: User,
) -> None:
    """Contenu saisi, puis rattachement ; le prix d'achat et le seuil d'un
    format qui puise sont ceux du stock commun."""
    units = {item.variant_id: item for item in items}
    for line in plan.lines:
        variant = line.variant
        variant.unit = units[variant.pk].unit
        variant.base_quantity = units[variant.pk].base_quantity
        variant.purchase_price = None
        variant.low_stock_threshold = None
        variant.save(
            update_fields=[
                'unit',
                'base_quantity',
                'purchase_price',
                'low_stock_threshold',
                'updated_at',
            ]
        )
        set_stock_source(variant, pool, user=user)


def _log(
    product: Product, pool: ProductVariant, user: User, items: Sequence[FormatContent]
) -> None:  # noqa: E501
    """Journal sans montant : unité et contenus seulement."""
    log_action(
        shop_id=product.shop_id,
        user=user,
        action='stock_pool_converted',
        model_name='Product',
        obj_id=product.pk,
        obj_repr=product.name[:200],
        changes={
            'product_id': str(product.pk),
            'stock_pool_id': str(pool.pk),
            'unit': pool.unit,
            'formats': [
                {
                    'id': str(item.variant_id),
                    'unit': item.unit,
                    'base_quantity': f'{item.base_quantity.normalize():f}',
                }
                for item in items
            ],
        },
    )


def convert_to_common_stock(
    product: Product,
    user: User,
    *,
    unit: str,
    items: Sequence[FormatContent],
    purchase_price: Decimal | None,
    selling_price: Decimal,
    values_before: tuple[Decimal, Decimal],
    gap_acknowledged: bool,
) -> ProductVariant:
    """Convertit les formats choisis en stock commun, tout ou rien.

    `values_before` : valeurs d'achat et de vente « avant » vues à l'aperçu ;
    avec le stock attendu de chaque format, relues sous verrou.
    """
    with transaction.atomic():
        locked = Product.objects.select_for_update(no_key=True).get(
            pk=product.pk,
            shop_id=product.shop_id,
        )
        plan = _build_plan(locked, unit, items, lock=True)
        # Commandes ouvertes d'abord : refus qui dure, à régler avant de revoir
        # les chiffres.
        _check_open_orders(plan)
        _check_expected(plan, items, values_before)
        _check_gap(plan, purchase_price, selling_price, gap_acknowledged)
        pool = create_stock_pool(
            locked,
            unit,
            selling_price,
            user=user,
            purchase_price=purchase_price,
        )
        _move_stock(plan, pool, user)
        _attach_formats(plan, items, pool, user)
        check_stock_pools(locked)
        _log(locked, pool, user, items)
    return pool
