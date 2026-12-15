"""Unités de contenu d'un format et conversions exactes (stock commun).

Facteurs `Decimal` exacts, jamais de `float`. Une conversion qui donnerait
plus de 3 décimales (précision de `StockMovement.quantity`) est refusée :
aucune quantité n'est arrondie en silence.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from .errors import StockRuleError

if TYPE_CHECKING:
    from apps.products.models import ProductVariant

__all__ = [
    'UNIT_FAMILIES', 'UnitConversionError', 'content_in_unit', 'convert',
    'exact_quantity',
]

QUANTITY_PLACES = 3
_QUANTUM = Decimal('0.001')

# Unité → (famille, valeur dans l'unité de référence de la famille).
UNIT_FAMILIES: dict[str, tuple[str, Decimal]] = {
    'g': ('mass', Decimal('0.001')),
    'kg': ('mass', Decimal('1')),
    'mL': ('volume', Decimal('0.001')),
    'L': ('volume', Decimal('1')),
    'piece': ('count', Decimal('1')),
    'm': ('length', Decimal('1')),
}


class UnitConversionError(StockRuleError):
    """Unités incompatibles, ou contenu impossible à exprimer exactement."""


def _family(unit: str) -> tuple[str, Decimal]:
    try:
        return UNIT_FAMILIES[unit]
    except KeyError:
        raise UnitConversionError(f'Unité inconnue : {unit!r}.') from None


def convert(quantity: Decimal, from_unit: str, to_unit: str) -> Decimal:
    """`quantity` exprimée en `from_unit`, convertie en `to_unit` (3 décimales).

    Refus si les unités n'ont pas la même famille (kg et L), ou si le résultat
    a plus de 3 décimales (0,5 g en kg = 0,0005 kg).
    """
    from_family, from_factor = _family(from_unit)
    to_family, to_factor = _family(to_unit)
    if from_family != to_family:
        raise UnitConversionError(
            f'Unités incompatibles : {from_unit} ne se convertit pas en {to_unit}.'
        )
    # Facteurs de 1 et 0,001 : multiplication et division exactes en Decimal.
    result = Decimal(quantity) * from_factor / to_factor
    if not _fits(result):
        raise UnitConversionError(
            f"{Decimal(quantity).normalize():f} {from_unit} ne s'exprime pas en "
            f'{to_unit} avec {QUANTITY_PLACES} décimales au plus.'
        )
    return result.quantize(_QUANTUM)


def _fits(value: Decimal) -> bool:
    return -value.normalize().as_tuple().exponent <= QUANTITY_PLACES


def exact_quantity(value: Decimal) -> Decimal:
    """`value` à 3 décimales, sans arrondi : refus si elle en a davantage."""
    if not _fits(value):
        raise UnitConversionError(
            f'{value.normalize():f} a plus de {QUANTITY_PLACES} décimales : '
            'la quantité ne peut pas être enregistrée exactement.'
        )
    return value.quantize(_QUANTUM)


def content_in_unit(variant: ProductVariant, unit: str) -> Decimal:
    """Contenu d'un format (`base_quantity` en `variant.unit`) exprimé en `unit`.

    Refus d'un contenu nul ou négatif, d'unités incompatibles ou d'un contenu
    à plus de 3 décimales une fois converti.
    """
    if variant.base_quantity is None or variant.base_quantity <= 0:
        raise UnitConversionError('Le contenu du format doit être strictement positif.')
    return convert(variant.base_quantity, variant.unit, unit)
