"""Tâches Celery des demandes RGPD (file `celery`)."""

from celery import shared_task

from apps.accounts.account_deletion_notices import send_account_notices

from . import data_requests, shop_deletion_owner, shop_deletion_run

# Durée maximale d'un export ou d'un passage de suppression : à 30 min, arrêt propre
# (`timeout`) ; à 32 min, le worker tue le processus et la demande est notée
# `interrupted` au passage suivant.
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


@shared_task(soft_time_limit=SOFT_TIME_LIMIT, time_limit=TIME_LIMIT)
def run_shop_deletions() -> int:
    """Toutes les 15 minutes : comptes et boutiques dont le délai de 7 jours est
    écoulé, fichiers restants, e-mails. Tuée en route, tout est repris au passage
    suivant."""
    return shop_deletion_run.run_deletions()


@shared_task(soft_time_limit=SOFT_TIME_LIMIT, time_limit=TIME_LIMIT)
def send_shop_deletion_notices() -> int:
    """Juste après une demande ou une annulation ; sinon, `run_shop_deletions`."""
    return shop_deletion_owner.send_owner_notices() + send_account_notices()
