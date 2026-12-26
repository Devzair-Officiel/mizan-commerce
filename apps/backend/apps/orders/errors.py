"""Refus métier d'une commande, à renvoyer en 400 (même principe que `stock.errors`)."""

__all__ = ['NEGATIVE_TOTAL_MESSAGE', 'OrderTotalError']

NEGATIVE_TOTAL_MESSAGE = (
    'La remise ne peut pas dépasser le montant des articles et de la livraison.'
)


class OrderTotalError(ValueError):
    """Opération qui rendrait le total négatif (message pour le commerçant)."""
