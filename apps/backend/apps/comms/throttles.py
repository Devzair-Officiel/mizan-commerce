from apps.core.throttling import UserRateThrottle


class DocumentEmailRateThrottle(UserRateThrottle):
    """Envoi d'une facture ou d'un devis par e-mail (POST seulement)."""

    scope = 'document_email'
