from apps.core.throttling import UserRateThrottle


class DataExportRateThrottle(UserRateThrottle):
    """Demande d'export des données (POST seulement) : toute la boutique est relue."""

    scope = 'data_export'
