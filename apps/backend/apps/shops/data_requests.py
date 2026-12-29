"""« Télécharger mes données » : demande d'export du propriétaire, préparée par
Celery (`tasks.run_data_exports`), archive dans le bucket privé pendant 48 h.

Accès : à chaque lecture, le demandeur doit être encore propriétaire de la
boutique. Son successeur ne voit pas l'archive : elle contient la zakat du
demandeur.

Un seul export à la fois, toutes boutiques confondues, par un verrou consultatif
PostgreSQL tenu par la connexion du worker. Un worker tué le libère aussitôt :
une demande encore `running` quand le verrou est libre a donc perdu sa tâche.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from uuid import UUID

from django.db import Error, IntegrityError, connection, transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.core.audit import log_action
from apps.core.storage import (
    MultipartUpload,
    abort_multipart_upload,
    delete_object,
    get_signed_url,
    is_storage_configured,
)

from .data_export import hit_time_limit, write_shop_export
from .data_export_notices import send_export_notice
from .models import DataRequest, ShopMember

logger = logging.getLogger(__name__)

Status = DataRequest.Status
ARCHIVE_LIFETIME = timedelta(hours=48)
# Le lien sert au clic : le téléchargement commencé continue après son échéance.
LINK_SECONDS = 300
RETENTION_YEARS = 5
# Clé du verrou « un export à la fois » : nombre arbitraire, propre à cet usage.
EXPORT_LOCK = 7_301_202_612


class StorageUnavailable(Exception):
    """Aucun bucket configuré : l'archive n'aurait nulle part où aller."""


class ExportInProgress(Exception):
    """Une demande d'export est déjà en cours pour cette boutique."""


class ArchiveNotFound(Exception):
    """Archive inconnue, expirée ou d'un autre : même réponse."""


# ── Demande et téléchargement ────────────────────────────────────────────────


def _owner(shop_id: UUID, user_id: UUID) -> User | None:
    """Le compte s'il est propriétaire de la boutique en ce moment."""
    member = (
        ShopMember.objects.filter(
            shop_id=shop_id, user_id=user_id, role=ShopMember.ROLE_OWNER
        )
        .select_related('user')
        .first()
    )
    return member.user if member else None


def request_export(shop_id: UUID, requester: User) -> DataRequest:
    """Enregistre la demande et lance la tâche. L'archive précédente de la
    boutique n'est plus proposée ; `expire_archives` la supprime du bucket."""
    from .tasks import run_data_exports

    if not is_storage_configured():
        raise StorageUnavailable()
    exports = DataRequest.objects.filter(kind=DataRequest.Kind.EXPORT, shop_id=shop_id)
    try:
        with transaction.atomic():
            request = DataRequest.objects.create(
                kind=DataRequest.Kind.EXPORT,
                shop_id=shop_id,
                requester_id=requester.pk,
            )
            exports.filter(status=Status.COMPLETED).update(status=Status.EXPIRED)
            _log(request, requester, 'data_export_requested')
            transaction.on_commit(run_data_exports.delay, robust=True)
    except IntegrityError as exc:
        raise ExportInProgress() from exc
    return request


def latest_export(shop_id: UUID, user: User) -> DataRequest | None:
    """Dernière demande d'export de ce propriétaire, jamais celle d'un autre."""
    if _owner(shop_id, user.pk) is None:
        return None
    return DataRequest.objects.filter(
        kind=DataRequest.Kind.EXPORT, shop_id=shop_id, requester_id=user.pk
    ).first()


def archive_url(shop_id: UUID, user: User, request_id: UUID) -> str:
    """Lien signé de l'archive, créé au clic ; jamais journalisé ni envoyé."""
    request = DataRequest.objects.filter(
        pk=request_id,
        kind=DataRequest.Kind.EXPORT,
        shop_id=shop_id,
        requester_id=user.pk,
        status=Status.COMPLETED,
        expires_at__gt=timezone.now(),
    ).first()
    if request is None or _owner(shop_id, user.pk) is None:
        raise ArchiveNotFound()
    _log(request, user, 'data_export_downloaded')
    name = f'mizan-export-{request.created_at:%Y-%m-%d}.zip'
    return get_signed_url(request.object_key, LINK_SECONDS, download_name=name)


def _log(request: DataRequest, user: User, action: str) -> None:
    log_action(
        shop_id=str(request.shop_id),
        user=user,
        action=action,
        model_name='DataRequest',
        obj_id=request.pk,
        obj_repr=request.get_kind_display(),
    )


# ── Préparation (tâche Celery) ───────────────────────────────────────────────


@contextmanager
def _export_lock() -> Iterator[bool]:
    """Verrou de session, sans attente ; vrai s'il est obtenu."""
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_try_advisory_lock(%s)', [EXPORT_LOCK])
        acquired = bool(cursor.fetchone()[0])
    try:
        yield acquired
    finally:
        if acquired:
            try:
                with connection.cursor() as cursor:
                    cursor.execute('SELECT pg_advisory_unlock(%s)', [EXPORT_LOCK])
            except Error:
                # Connexion perdue : fermée, elle ne tient plus aucun verrou.
                connection.close()


def run_next_export() -> bool:
    """Prépare la plus ancienne demande en attente ; faux si un autre worker en
    prépare déjà une, ou s'il n'y a rien à faire."""
    exports = DataRequest.objects.filter(kind=DataRequest.Kind.EXPORT)
    with _export_lock() as acquired:
        if not acquired:
            return False
        for lost in exports.filter(status=Status.RUNNING):
            _fail(lost, 'interrupted')
        request = exports.filter(status=Status.PENDING).order_by('created_at').first()
        if request is None:
            return False
        request.status, request.started_at = Status.RUNNING, timezone.now()
        request.save(update_fields=['status', 'started_at'])
        _prepare(request)
    return True


def has_active_exports() -> bool:
    return DataRequest.objects.filter(
        kind=DataRequest.Kind.EXPORT, status__in=DataRequest.ACTIVE
    ).exists()


def _prepare(request: DataRequest) -> None:
    try:
        done = _upload_archive(request)
    except Exception as exc:
        timeout = hit_time_limit(exc)
        if not timeout:
            logger.exception('Export %s : échec', request.pk)
        _fail(request, 'timeout' if timeout else 'export_error')
    else:
        if done:
            _notify(request)
        else:
            _fail(request, 'not_owner')


def _upload_archive(request: DataRequest) -> bool:
    """Écrit l'archive dans le bucket ; faux si le demandeur n'est pas, ou n'est
    plus à la fin, propriétaire (boutique supprimée entre-temps comprise)."""
    requester = _owner(request.shop_id, request.requester_id)
    if requester is None:
        return False
    # Clé puis identifiant d'envoi enregistrés avant d'écrire : de quoi tout
    # supprimer si le worker est tué.
    request.object_key = f'exports/{request.shop_id}/{request.pk}.zip'
    request.save(update_fields=['object_key'])
    upload = MultipartUpload(request.object_key, 'application/zip')
    request.upload_id = upload.upload_id
    request.save(update_fields=['upload_id'])
    summary = write_shop_export(request.shop_id, requester, upload)
    upload.complete()
    if _owner(request.shop_id, request.requester_id) is None:
        return False
    now = timezone.now()
    request.status, request.finished_at = Status.COMPLETED, now
    request.expires_at = now + ARCHIVE_LIFETIME
    request.upload_id = ''
    request.row_count = sum(summary.rows.values())
    request.file_count = summary.files
    request.missing_files = summary.missing_files
    request.size_bytes = upload.size
    request.save()
    return True


def _fail(request: DataRequest, code: str) -> None:
    logger.warning('Export %s interrompu : %s', request.pk, code)
    request.status, request.error_code = Status.FAILED, code
    request.finished_at = timezone.now()
    request.save(update_fields=['status', 'error_code', 'finished_at'])
    _clear_storage(request)
    _notify(request)


def _notify(request: DataRequest) -> None:
    """E-mail au demandeur, s'il est encore propriétaire."""
    owner = _owner(request.shop_id, request.requester_id)
    if owner is not None:
        send_export_notice(request, owner)


# ── Nettoyage ────────────────────────────────────────────────────────────────


def _clear_storage(request: DataRequest) -> bool:
    """Supprime l'archive et les parties envoyées ; en échec, la clé est gardée et
    le prochain passage réessaie."""
    if request.upload_id and abort_multipart_upload(
        request.object_key, request.upload_id
    ):
        request.upload_id = ''
    if not request.upload_id and delete_object(request.object_key):
        request.object_key = ''
    request.save(update_fields=['object_key', 'upload_id'])
    return not request.object_key


def expire_archives(now: datetime | None = None) -> int:
    """Archives de plus de 48 h, remplacées ou restes d'un échec : supprimées du
    bucket."""
    exports = DataRequest.objects.filter(kind=DataRequest.Kind.EXPORT)
    exports.filter(
        status=Status.COMPLETED, expires_at__lte=now or timezone.now()
    ).update(status=Status.EXPIRED)
    leftovers = exports.filter(status__in=(Status.EXPIRED, Status.FAILED)).exclude(
        object_key=''
    )
    return sum(_clear_storage(request) for request in leftovers)


def purge(now: datetime | None = None) -> int:
    """Supprime les demandes de plus de 5 ans, tous types confondus ; jamais une
    demande en cours, ni dont un fichier reste à supprimer."""
    now = now or timezone.now()
    try:
        limit = now.replace(year=now.year - RETENTION_YEARS)
    except ValueError:  # 29 février
        limit = now.replace(year=now.year - RETENTION_YEARS, day=28)
    deleted, _ = (
        DataRequest.objects.filter(created_at__lt=limit, object_key='')
        .exclude(status__in=DataRequest.ACTIVE)
        .delete()
    )
    return deleted
