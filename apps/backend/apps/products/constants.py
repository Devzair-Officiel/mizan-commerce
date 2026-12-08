"""Constantes partagées du catalogue."""

DEFAULT_VARIANT_NAME = 'Par défaut'
"""Nom du format unique d'un article sans formats nommés.

Même valeur que `DEFAULT_VARIANT_NAME` côté frontend (`lib/products.ts`).
"""


def is_default_variant(name: str) -> bool:
    """Format par défaut : son nom ne s'affiche pas (cf. `isDefaultVariant`)."""
    return name == DEFAULT_VARIANT_NAME

STOCK_POOL_NAME = '~stock-commun'
"""Nom interne du stock commun d'un article, jamais affiché.

Le stock commun se reconnaît à `ProductVariant.is_stock_pool`, jamais à ce nom :
il ne sert qu'à respecter l'unicité des noms de formats d'un article.
"""
