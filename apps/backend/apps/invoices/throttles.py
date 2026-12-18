from apps.core.throttling import UserRateThrottle


class DocumentPreviewRateThrottle(UserRateThrottle):
    """Aperçu d'un brouillon (facture, devis) : PDF puis images, rendu coûteux."""

    scope = 'document_preview'
