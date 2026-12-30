"""Suppression différée d'une boutique : exécution à l'échéance.

Lancée par la tâche Beat `run_shop_deletions`, avec celle des comptes
(`accounts.account_deletion_run`) ; ne supprime que si `SHOP_DELETION_ENABLED`
vaut `true`. `running` veut toujours dire « boutique intacte », `cleaning`
« lignes supprimées, fichiers en cours » : le passage de l'un à l'autre est dans la
transaction qui supprime les lignes.

Une boutique à la fois, sous un verrou de session : une demande `running` quand il
est libre a perdu son worker. Contrôles : `shop_deletion_checks` ; e-mails :
`shop_deletion_notices`. Procédure : docs/exploitation/rgpd.md, §5.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from uuid import UUID

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.accounts.account_deletion_notices import (
    send_account_notices,
    send_account_outcomes,
)
from apps.accounts.account_deletion_run import run_due_accounts
from apps.core.locks import session_lock
from apps.subscriptions.stripe_closure import (
    ClosureRefused,
    ClosureUnavailable,
    expire_checkouts,
    stop_subscriptions,
    subscriptions_to_stop,
)

from .data_removal import (
    RemovalReport,
    ShopFiles,
    ShopRemovalRefused,
    delete_files,
    delete_rows,
    file_prefixes,
    lock_shop,
)
from .deletion_engine import (
    Superseded,
    database_time,
    forget_contacts,
    lock_request,
    log_failure,
    note_witness,
    postpone,
    recover_lost,
    run_due,
    start,
)
from .deletion_mail import queue_reminders, shop_owner
from .models import DataRequest, Shop, ShopMember
from .shop_deletion import deletions, is_enabled, move, stopped_at
from .shop_deletion_checks import (
    DeletionPostponed,
    DeletionRefused,
    check_accounts,
    check_archiving,
    check_bucket,
    check_file_keys,
    check_no_export,
    check_owner,
)
from .shop_deletion_notices import (
    Recipient,
    notify_members,
    send_pending_notices,
    warn_support,
)
from .shop_deletion_owner import send_owner_notices

logger = logging.getLogger(__name__)

Status = DataRequest.Status
# Un envoi de fichier commencé avant la suppression a fini depuis longtemps.
SETTLE_TIME = timedelta(minutes=10)
# Clé du verrou « une suppression à la fois » : nombre arbitraire, propre à cet
# usage.
DELETION_LOCK = 7_301_202_613


def run_deletions(now: datetime | None = None) -> int:
    """Un passage : demandes échues (comptes, boutiques), fichiers restants, puis
    e-mails. Renvoie le nombre de boutiques supprimées. Interrupteur coupé, rien
    n'est supprimé."""
    now = now or timezone.now()
    with session_lock(DELETION_LOCK) as acquired:
        if not acquired:
            return 0
        recover_lost(now)
        deleted = 0
        if is_enabled():
            # Quelques lignes par compte : avant les boutiques, qui peuvent être
            # longues.
            run_due_accounts(now)
            _resume_cleaning(now)
            deleted = run_due(deletions(), _attempt, now)
        forget_contacts(now)
        queue_reminders(now)
        send_owner_notices()
        send_account_notices()
        send_pending_notices()
        send_account_outcomes()
        warn_support(now, enabled=is_enabled())
    return deleted


def _resume_cleaning(now: datetime) -> None:
    for request in deletions().filter(status=Status.CLEANING):
        try:
            _clean(request, now)
        except Exception as exc:
            log_failure(request, exc)


def _attempt(request: DataRequest, now: datetime) -> bool:
    """Contrôles, arrêt chez Stripe, suppression, fichiers ; vrai si la boutique
    est supprimée."""
    if not start(request):
        return False
    try:
        _check(request, now)
        _stop_subscription(request, now)
        members = _delete_shop(request)
    except (DeletionPostponed, ClosureUnavailable) as exc:
        postpone(request, exc.code, now)
        return False
    except (DeletionRefused, ClosureRefused) as exc:
        _fail(request, exc.code)
        return False
    except Superseded:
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
    note_witness(request, now)
    check_archiving(request.wal_witness, request.wal_witness_at, now)


def _stop_subscription(request: DataRequest, now: datetime) -> None:
    """Dernière étape avant la suppression : plus aucun prélèvement possible."""
    to_stop = subscriptions_to_stop(request.shop_id, request.waived_until, now)
    stop_subscriptions(request.shop_id, to_stop, f'mizan-deletion-{request.pk}')
    request.subscription_stopped_at = stopped_at(request) or (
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
    lock_request(request)
    lock_shop(shop_id)
    owner = check_owner(shop_id, request.requester_id)
    check_no_export(shop_id)
    files = check_file_keys(shop_id)
    scope = check_accounts(shop_id)
    if not is_enabled():
        raise DeletionPostponed('disabled')
    members = _members(request, scope.user_ids)
    moment = database_time()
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
        raise Superseded()
    return members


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


def _fail(request: DataRequest, code: str) -> None:
    """Refus définitif : boutique intacte, propriétaire actuel et support prévenus."""
    owner = shop_owner(request.shop_id)
    if move(
        request,
        Status.RUNNING,
        Status.FAILED,
        error_code=code,
        finished_at=timezone.now(),
        postponed_since=None,
        subscription_stopped_at=stopped_at(request),
        contact_email=owner.user.email if owner else '',
        contact_language=owner.user.language if owner else '',
        support_report_due=True,
    ):
        logger.warning('Suppression %s refusée : %s', request.pk, code)
