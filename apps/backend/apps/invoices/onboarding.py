"""Carte de première facture (URS-110) : ce qui manque avant d'émettre.

Affichée tant que la boutique n'a émis aucune facture et qu'une information
légale du vendeur manque. Ces informations sont celles que la vérification
avant émission signale (`compliance.seller_issues`), sans liste à part : la
carte ne dit jamais qu'une facture sera conforme.
"""

from typing import TypedDict

from apps.shops.models import Shop
from apps.subscriptions.permissions import shop_has_feature

from .compliance import seller_issues
from .models import Invoice


class Onboarding(TypedDict):
    has_issued: bool
    missing: list[str]
    branding: bool


def invoice_onboarding(shop: Shop) -> Onboarding:
    """Facture déjà émise, informations du vendeur à compléter (boutique établie
    en France), logo et couleur disponibles sur le PDF (`invoice_branding`)."""
    issues = seller_issues(shop) if shop.country == 'FR' else []
    return {
        'has_issued': Invoice.objects.filter(shop=shop)
        .exclude(status=Invoice.STATUS_DRAFT)
        .exists(),
        'missing': [issue.code for issue in issues],
        'branding': shop_has_feature(shop, 'invoice_branding'),
    }
