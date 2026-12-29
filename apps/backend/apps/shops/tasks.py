"""Tâches Celery des demandes RGPD (file `celery`)."""

from celery import shared_task

from . import data_requests

# Durée maximale d'un export : à 30 min, échec propre (`timeout`) ; à 32 min, le
# worker tue le processus et la demande passe `interrupted` au passage suivant.
SOFT_TIME_LIMIT = 30 * 60
TIME_LIMIT = SOFT_TIME_LIMIT + 120


@shared_task(soft_time_limit=SOFT_TIME_LIMIT, time_limit=TIME_LIMIT)
def run_data_exports() -> bool:
    """Prépare un export, puis se relance s'il en reste : les autres tâches de la
    file passent entre deux archives. Accusée dès sa réception : tuée en cours
    d'export, elle n'est pas rejouée."""
    ran = data_requests.run_next_export()
    if ran and data_requests.has_active_exports():
        run_data_exports.delay()
    return ran


@shared_task
def tend_data_exports() -> int:
    """Toutes les 5 minutes : supprime les archives expirées et reprend une
    demande dont la tâche s'est perdue."""
    cleared = data_requests.expire_archives()
    if data_requests.has_active_exports():
        run_data_exports.delay()
    return cleared


@shared_task
def purge_data_requests() -> int:
    """Tâche quotidienne : supprime les demandes de plus de 5 ans."""
    return data_requests.purge()
