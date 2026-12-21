from celery import shared_task

from . import document_link

from .document_email_delivery import (
    RETRY,
    RETRY_DELAYS,
    SOFT_TIME_LIMIT,
    TIME_LIMIT,
    deliver,
    fail_stalled,
    purge,
)


@shared_task(
    bind=True,
    max_retries=len(RETRY_DELAYS),
    acks_late=True,
    soft_time_limit=SOFT_TIME_LIMIT,
    time_limit=TIME_LIMIT,
)
def send_document_email(self, email_id: str) -> str:
    """Envoie une facture ou un devis par e-mail. Échec temporaire : réessai
    après 1 min, 5 min puis 30 min ; ensuite `failed`."""
    retries = self.request.retries
    outcome = deliver(email_id, last_attempt=retries >= self.max_retries)
    if outcome == RETRY:
        raise self.retry(countdown=RETRY_DELAYS[retries])
    return outcome


@shared_task
def fail_stalled_document_emails() -> int:
    """Envois dont la tâche s'est perdue (worker arrêté) : `failed`, `interrupted`."""
    return fail_stalled()


@shared_task
def purge_document_emails() -> int:
    """Tâche quotidienne : supprime les envois de plus de 12 mois."""
    return purge()


@shared_task
def purge_document_links() -> int:
    """Tâche quotidienne : supprime les liens de partage expirés ou désactivés
    depuis plus de 30 jours."""
    return document_link.purge()
