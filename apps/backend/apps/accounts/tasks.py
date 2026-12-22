"""Tâches Celery du compte."""

from celery import shared_task
from django.core.management import call_command

# Connexions enregistrées par django-axes (AccessLog : adresse IP, navigateur).
ACCESS_LOG_RETENTION_DAYS = 90


@shared_task
def flush_expired_tokens() -> None:
    """Supprime les jetons de rafraîchissement expirés et leur entrée de liste noire.

    Un jeton expiré est refusé par sa date : sa ligne ne sert plus à rien.
    """
    call_command('flushexpiredtokens')


@shared_task
def purge_access_logs() -> None:
    """Tâche quotidienne : supprime les connexions de plus de 90 jours.

    Commande d'axes : son journal ne donne que le nombre de lignes et l'âge.
    """
    call_command('axes_reset_logs', age=ACCESS_LOG_RETENTION_DAYS)
