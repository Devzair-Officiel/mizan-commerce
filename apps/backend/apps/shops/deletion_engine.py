"""Suppressions différées : ce que partagent celle d'une boutique
(`shop_deletion_run`) et celle d'un compte (`accounts.account_deletion_run`).

Reprise d'un worker mort, demandes échues, preuve d'archivage, reports. Tout
s'exécute sous le verrou de session pris par `run_deletions` : une suppression à la
fois, quel que soit son type.
"""

from __future__ import annotations

import logging
import traceback
from collections.abc import Callable
from datetime import datetime, timedelta

from django.db import connection
from django.db.models import F, QuerySet, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.core.wal_archiving import archiver_state

from .data_export import hit_time_limit
from .models import DataRequest
from .shop_deletion import move
from .shop_deletion_checks import witness_expired

logger = logging.getLogger(__name__)

Status = DataRequest.Status
KINDS = (DataRequest.Kind.SHOP_DELETION, DataRequest.Kind.ACCOUNT_DELETION)
CONTACT_LIFETIME = timedelta(days=7)


class Superseded(Exception):
    """La demande n'est plus à ce worker (verrou perdu) : ne rien faire."""


def all_deletions() -> QuerySet[DataRequest]:
    """Suppressions de boutique et de compte."""
    return DataRequest.objects.filter(kind__in=KINDS)


def recover_lost(now: datetime) -> None:
    """Worker mort avant la validation : PostgreSQL a tout annulé, la demande
    redevient programmée et tout sera recontrôlé."""
    for request in all_deletions().filter(status=Status.RUNNING):
        postpone(request, 'interrupted', now)


def run_due(
    requests: QuerySet[DataRequest],
    attempt: Callable[[DataRequest, datetime], bool],
    now: datetime,
) -> int:
    """Demandes échues, la moins récemment essayée d'abord : une demande bloquée
    ne retient pas les autres. Renvoie le nombre de suppressions faites."""
    due = requests.filter(status=Status.SCHEDULED, due_at__lte=now).order_by(
        F('started_at').asc(nulls_first=True), 'due_at'
    )
    deleted = 0
    for request in list(due):
        try:
            deleted += attempt(request, now)
        except Exception as exc:
            log_failure(request, exc)
            timeout = hit_time_limit(exc)
            postpone(request, 'timeout' if timeout else 'unexpected_error', now)
            if timeout:
                break
    return deleted


def start(request: DataRequest) -> bool:
    """Prend la demande ; faux si elle a été annulée entre-temps."""
    return move(request, Status.SCHEDULED, Status.RUNNING, started_at=timezone.now())


def lock_request(request: DataRequest) -> None:
    held = (
        DataRequest.objects.select_for_update()
        .filter(
            pk=request.pk,
            kind=request.kind,
            status=Status.RUNNING,
            started_at=request.started_at,
        )
        .first()
    )
    if held is None:
        raise Superseded()


def note_witness(request: DataRequest, now: datetime) -> None:
    """Note le fichier WAL en cours s'il n'y en a pas de récent : vérifié à un
    passage suivant."""
    state = archiver_state()
    if witness_expired(state, request.wal_witness, request.wal_witness_at, now):
        request.wal_witness, request.wal_witness_at = state.current_wal, now
        request.save(update_fields=['wal_witness', 'wal_witness_at'])


def database_time() -> datetime:
    """Horloge de PostgreSQL, celle d'une restauration à un instant donné ; `now()`
    donnerait le début de la transaction."""
    with connection.cursor() as cursor:
        cursor.execute('SELECT clock_timestamp()')
        return cursor.fetchone()[0]


def postpone(request: DataRequest, code: str, now: datetime) -> None:
    if move(
        request,
        Status.RUNNING,
        Status.SCHEDULED,
        error_code=code,
        postponed_since=Coalesce('postponed_since', Value(now)),
    ):
        logger.warning('Suppression %s reportée : %s', request.pk, code)


def forget_contacts(now: datetime) -> None:
    """Adresse gardée 7 jours au plus, même si l'envoi n'a jamais abouti."""
    limit = now - CONTACT_LIFETIME
    all_deletions().exclude(contact_email='').alias(
        since=Coalesce('deleted_at', 'finished_at')
    ).filter(since__lte=limit).update(contact_email='', contact_language='')


def log_failure(request: DataRequest, exc: Exception) -> None:
    """Type et emplacement, jamais le message : une erreur PostgreSQL cite les
    valeurs des lignes."""
    logger.error(
        'Suppression %s : %s\n%s',
        request.pk,
        type(exc).__name__,
        ''.join(traceback.format_tb(exc.__traceback__)),
    )
