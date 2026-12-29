"""Suppression différée d'une boutique : exécution à l'échéance.

Lancée par la tâche Beat `run_shop_deletions` ; ne supprime que si
`SHOP_DELETION_ENABLED` vaut `true`. `running` veut toujours dire « boutique
intacte », `cleaning` « lignes supprimées, fichiers en cours » : le passage de
l'un à l'autre est dans la transaction qui supprime les lignes.

Une boutique à la fois, sous un verrou de session : une demande `running` quand il
est libre a perdu son worker. Contrôles : `shop_deletion_checks` ; e-mails :
`shop_deletion_notices`. Procédure : docs/exploitation/rgpd.md, §5.
"""

from __future__ import annotations

import logging
import traceback
from datetime import datetime, timedelta
from uuid import UUID

from django.conf import settings
from django.db import connection, transaction
from django.db.models import F, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.core.locks import session_lock
from apps.core.wal_archiving import archiver_state
from apps.subscriptions.models import Subscription
from apps.subscriptions.stripe_closure import (
    ClosureRefused,
    ClosureUnavailable,
    expire_checkouts,
    stop_subscriptions,
    subscriptions_to_stop,
)

from .data_export import hit_time_limit
from .data_removal import (
    RemovalReport,
    ShopFiles,
    ShopRemovalRefused,
    delete_files,
    delete_rows,
    file_prefixes,
    lock_shop,
)
from .models import DataRequest, Shop, ShopMember
from .shop_deletion import deletions, move
from .shop_deletion_checks import (
    DeletionPostponed,
    DeletionRefused,
    check_accounts,
    check_archiving,
    check_bucket,
    check_file_keys,
    check_no_export,
    check_owner,
    witness_expired,
)
from .shop_deletion_notices import (
    Recipient,
    notify_members,
    send_pending_notices,
    warn_support,
)

logger = logging.getLogger(__name__)

Status = DataRequest.Status
CONTACT_LIFETIME = timedelta(days=7)
# Un envoi de fichier commencé avant la suppression a fini depuis longtemps.
SETTLE_TIME = timedelta(minutes=10)
# Clé du verrou « une suppression à la fois » : nombre arbitraire, propre à cet
# usage.
DELETION_LOCK = 7_301_202_613


class _Superseded(Exception):
    """La demande n'est plus à ce worker (verrou perdu) : ne rien faire."""


def is_enabled() -> bool:
    return settings.SHOP_DELETION_ENABLED is True


def run_deletions(now: datetime | None = None) -> int:
    """Un passage : demandes échues, fichiers restants, puis e-mails. Renvoie le
    nombre de boutiques supprimées. Interrupteur coupé, rien n'est supprimé."""
    now = now or timezone.now()
    with session_lock(DELETION_LOCK) as acquired:
        if not acquired:
            return 0
        _recover_lost(now)
        deleted = 0
        if is_enabled():
            _resume_cleaning(now)
            deleted = _run_due(now)
        _forget_contacts(now)
        send_pending_notices()
        warn_support(now, enabled=is_enabled())
    return deleted


def _recover_lost(now: datetime) -> None:
    """Worker mort avant la validation : PostgreSQL a tout annulé, la demande
    redevient programmée et tout sera recontrôlé."""
    for request in deletions().filter(status=Status.RUNNING):
        _postpone(request, 'interrupted', now)


def _resume_cleaning(now: datetime) -> None:
    for request in deletions().filter(status=Status.CLEANING):
        try:
            _clean(request, now)
        except Exception as exc:
            _log_failure(request, exc)


def _run_due(now: datetime) -> int:
    """Demandes échues, la moins récemment essayée d'abord : une demande bloquée
    ne retient pas les autres."""
    due = (
        deletions()
        .filter(status=Status.SCHEDULED, due_at__lte=now)
        .order_by(F('started_at').asc(nulls_first=True), 'due_at')
    )
    deleted = 0
    for request in list(due):
        try:
            deleted += _attempt(request, now)
        except Exception as exc:
            _log_failure(request, exc)
            timeout = hit_time_limit(exc)
            _postpone(request, 'timeout' if timeout else 'unexpected_error', now)
            if timeout:
                break
    return deleted


def _attempt(request: DataRequest, now: datetime) -> bool:
    """Contrôles, arrêt chez Stripe, suppression, fichiers ; vrai si la boutique
    est supprimée."""
    if not move(request, Status.SCHEDULED, Status.RUNNING, started_at=timezone.now()):
        return False
    try:
        _check(request, now)
        _stop_subscription(request, now)
        members = _delete_shop(request)
    except (DeletionPostponed, ClosureUnavailable) as exc:
        _postpone(request, exc.code, now)
        return False
    except (DeletionRefused, ClosureRefused) as exc:
        _fail(request, exc.code)
        return False
    except _Superseded:
        return False
    # Adresses des membres en mémoire seulement : envoi tout de suite.
    notify_members(request, members)
    _clean(request, now)
    return True


def _check(request: DataRequest, now: datetime) -> None:
    """Contrôles sans effet sur la boutique, du moins coûteux au plus coûteux."""
    shop_id = request.shop_id
    check_owner(shop_id, request.requester_id)
    check_no_export(shop_id)
    check_accounts(shop_id)
    check_bucket(shop_id, check_file_keys(shop_id).pages)
    expire_checkouts(shop_id)
    subscriptions_to_stop(shop_id, request.waived_until, now)
    _note_witness(request, now)
    check_archiving(request.wal_witness, request.wal_witness_at, now)


def _note_witness(request: DataRequest, now: datetime) -> None:
    """Note le fichier WAL en cours s'il n'y en a pas de récent : vérifié à un
    passage suivant."""
    state = archiver_state()
    if witness_expired(state, request.wal_witness, request.wal_witness_at, now):
        request.wal_witness, request.wal_witness_at = state.current_wal, now
        request.save(update_fields=['wal_witness', 'wal_witness_at'])


def _stop_subscription(request: DataRequest, now: datetime) -> None:
    """Dernière étape avant la suppression : plus aucun prélèvement possible."""
    to_stop = subscriptions_to_stop(request.shop_id, request.waived_until, now)
    stop_subscriptions(request.shop_id, to_stop, f'mizan-deletion-{request.pk}')
    request.subscription_stopped_at = _stopped_at(request) or (
        timezone.now() if to_stop else None
    )
    request.save(update_fields=['subscription_stopped_at'])


def _delete_shop(request: DataRequest) -> list[Recipient]:
    """Lignes et passage en `cleaning` dans une seule transaction ; renvoie les
    membres à prévenir, sans le demandeur."""
    try:
        with transaction.atomic():
            members = _delete_locked(request)
    except Shop.DoesNotExist as exc:
        raise DeletionRefused('shop_missing') from exc
    except ShopRemovalRefused as exc:
        # Abonnement apparu depuis la relecture : Stripe tranchera au prochain
        # passage.
        if exc.code == 'subscription_active':
            raise DeletionPostponed('subscription_changed') from exc
        raise DeletionRefused(exc.code) from exc
    logger.info(
        'Boutique %s supprimée le %s (demande %s) : %s lignes',
        request.shop_id,
        request.deleted_at.isoformat(),
        request.pk,
        request.row_count,
    )
    return members


def _delete_locked(request: DataRequest) -> list[Recipient]:
    """Tout ce qui a pu changer depuis les contrôles est relu sous les verrous."""
    shop_id = request.shop_id
    _lock_request(request)
    lock_shop(shop_id)
    owner = check_owner(shop_id, request.requester_id)
    check_no_export(shop_id)
    files = check_file_keys(shop_id)
    scope = check_accounts(shop_id)
    if not is_enabled():
        raise DeletionPostponed('disabled')
    members = _members(request, scope.user_ids)
    moment = _database_time()
    report = RemovalReport(shop_id=shop_id, shop_found=True)
    delete_rows(shop_id, scope, report)
    if not move(
        request,
        Status.RUNNING,
        Status.CLEANING,
        deleted_at=moment,
        page_ids=[str(pk) for pk in files.pages],
        row_count=sum(report.counts.values()),
        contact_email=owner.email,
        contact_language=owner.language,
        error_code='',
        postponed_since=None,
    ):
        raise _Superseded()
    return members


def _lock_request(request: DataRequest) -> None:
    held = (
        deletions()
        .select_for_update()
        .filter(pk=request.pk, status=Status.RUNNING, started_at=request.started_at)
        .first()
    )
    if held is None:
        raise _Superseded()


def _database_time() -> datetime:
    """Horloge de PostgreSQL, celle d'une restauration à un instant donné ; `now()`
    donnerait le début de la transaction."""
    with connection.cursor() as cursor:
        cursor.execute('SELECT clock_timestamp()')
        return cursor.fetchone()[0]


def _members(request: DataRequest, deleted_ids: tuple[UUID, ...]) -> list[Recipient]:
    members = (
        ShopMember.objects.filter(shop_id=request.shop_id)
        .exclude(user_id=request.requester_id)
        .select_related('user')
    )
    return [
        Recipient(m.user.email, m.user.language, m.user_id in deleted_ids)
        for m in members
    ]


# ── Issues ───────────────────────────────────────────────────────────────────


def _clean(request: DataRequest, now: datetime) -> None:
    """Balaye les préfixes de la boutique. Terminé quand un passage, au moins 10
    minutes après la suppression, ne trouve plus rien : un fichier dont l'envoi
    était en cours est repris."""
    pages = [UUID(pk) for pk in request.page_ids]
    files = ShopFiles(
        keys=set(), prefixes=file_prefixes(request.shop_id, pages), pages=pages
    )
    report = RemovalReport(shop_id=request.shop_id, shop_found=False)
    delete_files(files, report)
    deletions().filter(pk=request.pk).update(
        file_count=F('file_count') + report.files_deleted
    )
    settled = request.deleted_at <= now - SETTLE_TIME
    if settled and report.listing_ok and report.file_keys == 0:
        move(
            request,
            Status.CLEANING,
            Status.COMPLETED,
            finished_at=timezone.now(),
            support_report_due=True,
        )


def _postpone(request: DataRequest, code: str, now: datetime) -> None:
    if move(
        request,
        Status.RUNNING,
        Status.SCHEDULED,
        error_code=code,
        postponed_since=Coalesce('postponed_since', Value(now)),
    ):
        logger.warning('Suppression %s reportée : %s', request.pk, code)


def _fail(request: DataRequest, code: str) -> None:
    """Refus définitif : boutique intacte, propriétaire actuel et support prévenus."""
    owner = (
        ShopMember.objects.filter(shop_id=request.shop_id, role=ShopMember.ROLE_OWNER)
        .select_related('user')
        .first()
    )
    if move(
        request,
        Status.RUNNING,
        Status.FAILED,
        error_code=code,
        finished_at=timezone.now(),
        postponed_since=None,
        subscription_stopped_at=_stopped_at(request),
        contact_email=owner.user.email if owner else '',
        contact_language=owner.user.language if owner else '',
        support_report_due=True,
    ):
        logger.warning('Suppression %s refusée : %s', request.pk, code)


def _stopped_at(request: DataRequest) -> datetime | None:
    """Arrêt chez Stripe, même si le worker est mort avant de le noter : le temps
    payé court encore, mais la boutique n'a plus d'abonnement."""
    if request.subscription_stopped_at or request.waived_until is None:
        return request.subscription_stopped_at
    ended = Subscription.objects.filter(
        shop_id=request.shop_id, stripe_subscription_id=''
    ).first()
    early = ended and ended.cancelled_at and ended.cancelled_at < request.waived_until
    return ended.cancelled_at if early else None


def _forget_contacts(now: datetime) -> None:
    """Adresse gardée 7 jours au plus, même si l'envoi n'a jamais abouti."""
    limit = now - CONTACT_LIFETIME
    deletions().exclude(contact_email='').alias(
        since=Coalesce('deleted_at', 'finished_at')
    ).filter(since__lte=limit).update(contact_email='', contact_language='')


def _log_failure(request: DataRequest, exc: Exception) -> None:
    """Type et emplacement, jamais le message : une erreur PostgreSQL cite les
    valeurs des lignes."""
    logger.error(
        'Suppression %s : %s\n%s',
        request.pk,
        type(exc).__name__,
        ''.join(traceback.format_tb(exc.__traceback__)),
    )
