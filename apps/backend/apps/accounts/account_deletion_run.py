"""Suppression différée d'un compte : exécution à l'échéance.

Appelée par `shops.shop_deletion_run.run_deletions`, sous son verrou de session :
jamais en même temps que la suppression d'une boutique. Ni fichier ni Stripe : le
compte et l'état de la demande changent dans une seule transaction, `running` veut
donc toujours dire « compte intact ».

Tout est relu au moment d'agir. Compte devenu propriétaire ou administrateur de
Mizan : refus. Retiré de l'équipe : supprimé quand même, c'est son compte. Déjà
disparu (avec la boutique, ou par le support) : demande close.
"""

from __future__ import annotations

import logging
from datetime import datetime

from django.db import transaction
from django.utils import timezone

from apps.shops.deletion_engine import (
    Superseded,
    database_time,
    lock_request,
    note_witness,
    postpone,
    run_due,
    start,
)
from apps.shops.models import DataRequest
from apps.shops.shop_deletion import is_enabled, move
from apps.shops.shop_deletion_checks import DeletionPostponed, check_archiving

from .account_deletion import account_deletions, membership
from .account_removal import (
    AccountNotFound,
    AccountRemovalRefused,
    check_removable,
    remove_member_account,
)
from .models import User

logger = logging.getLogger(__name__)

Status = DataRequest.Status
ALREADY_DELETED = 'already_deleted'


def run_due_accounts(now: datetime) -> int:
    """Demandes échues ; renvoie le nombre de comptes supprimés."""
    return run_due(account_deletions(), _attempt, now)


def _attempt(request: DataRequest, now: datetime) -> bool:
    if not start(request):
        return False
    try:
        _check(request, now)
        _delete_account(request)
    except DeletionPostponed as exc:
        postpone(request, exc.code, now)
    except AccountRemovalRefused as exc:
        _fail(request, exc.code)
    except AccountNotFound:
        _close_without_account(request)
    except Superseded:
        pass
    else:
        return True
    return False


def _check(request: DataRequest, now: datetime) -> None:
    """Contrôles sans effet : les refus avant l'archivage, qui peut attendre."""
    check_removable(_account(request))
    note_witness(request, now)
    check_archiving(request.wal_witness, request.wal_witness_at, now)


def _account(request: DataRequest, *, lock: bool = False) -> User:
    users = User.objects.select_for_update() if lock else User.objects
    user = users.filter(pk=request.requester_id).first()
    if user is None:
        raise AccountNotFound()
    return user


@transaction.atomic
def _delete_account(request: DataRequest) -> None:
    """Tout ce qui a pu changer depuis les contrôles est relu sous les verrous
    (`remove_member_account` refait les siens)."""
    lock_request(request)
    user = _account(request, lock=True)
    if not is_enabled():
        raise DeletionPostponed('disabled')
    member = membership(user)
    moment = database_time()
    plan = remove_member_account(user.pk, user.email)
    done = move(
        request,
        Status.RUNNING,
        Status.COMPLETED,
        deleted_at=moment,
        finished_at=timezone.now(),
        # Compte compris.
        row_count=sum(plan.counts.values()) + 1,
        error_code='',
        postponed_since=None,
        # Boutique quittée aujourd'hui, pas forcément celle de la demande. Déjà
        # retiré de l'équipe : aucun propriétaire à prévenir.
        shop_id=member.shop_id if member else request.shop_id,
        notice_due=DataRequest.Notice.OWNER if member else '',
        contact_email=user.email,
        contact_language=user.language,
        support_report_due=True,
    )
    if not done:
        raise Superseded()


def _fail(request: DataRequest, code: str) -> None:
    """Refus définitif : compte intact, son titulaire et le support prévenus."""
    user = _account(request)
    if move(
        request,
        Status.RUNNING,
        Status.FAILED,
        error_code=code,
        finished_at=timezone.now(),
        postponed_since=None,
        contact_email=user.email,
        contact_language=user.language,
        support_report_due=True,
    ):
        logger.warning('Suppression %s refusée : %s', request.pk, code)


def _close_without_account(request: DataRequest) -> None:
    """Ce qui était demandé est fait, par une autre voie : plus personne à
    prévenir, sauf le support pour son registre."""
    move(
        request,
        Status.RUNNING,
        Status.COMPLETED,
        error_code=ALREADY_DELETED,
        finished_at=timezone.now(),
        postponed_since=None,
        notice_due='',
        support_report_due=True,
    )
