from apps.core.throttling import UserRateThrottle


class DataExportRateThrottle(UserRateThrottle):
    """Demande d'export des données (POST seulement) : toute la boutique est relue."""

    scope = 'data_export'


class ShopDeletionRateThrottle(UserRateThrottle):
    """Demande de suppression (POST seulement) : mot de passe et appels Stripe."""

    scope = 'shop_deletion'
