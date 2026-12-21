from apps.core.throttling import AnonRateThrottle, UserRateThrottle


class DocumentEmailRateThrottle(UserRateThrottle):
    """Envoi d'une facture ou d'un devis par e-mail (POST seulement)."""

    scope = 'document_email'


class DocumentLinkRateThrottle(UserRateThrottle):
    """Création d'un lien de partage de document (POST seulement)."""

    scope = 'document_link'


class PublicDocumentRateThrottle(AnonRateThrottle):
    """Ouverture d'un lien de partage, par adresse IP (un rendu PDF chacune)."""

    scope = 'public_document'
