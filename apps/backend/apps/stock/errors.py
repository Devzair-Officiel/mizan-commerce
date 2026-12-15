"""Refus métier du stock, à renvoyer en 400.

Une `StockRuleError` porte un message destiné au commerçant. Les vues
l'attrapent seule : toute autre `ValueError` reste une erreur de programmation
(500), jamais présentée comme un refus.
"""

__all__ = ['POOL_NOT_FOR_SALE_MESSAGE', 'StockRuleError']

POOL_NOT_FOR_SALE_MESSAGE = 'Le stock commun ne se vend pas : choisissez un format.'


class StockRuleError(ValueError):
    """Opération refusée par une règle du stock (message pour le commerçant)."""
