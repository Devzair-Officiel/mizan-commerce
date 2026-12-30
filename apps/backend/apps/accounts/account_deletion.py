"""Suppression différée de son propre compte (« Mon profil ») : demande, état et
annulation.

Réservée au membre d'une boutique qui n'en est pas propriétaire : un propriétaire
supprime sa boutique, son compte part avec elle. Même délai, même interrupteur et
même moteur que `shops.shop_deletion` ; l'exécution est dans
`account_deletion_run`. Le compte visé est toujours celui du demandeur : aucune
fonction ne reçoit d'autre id. Procédure : docs/exploitation/rgpd.md, §7.
"""

from __future__ import annotations

from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.core.audit import NO_SHOP_ID, log_action
from apps.shops.models import DataRequest, ShopMember
from apps.shops.shop_deletion import (
    GRACE_PERIOD,
    DeletionDisabled,
    DeletionInProgress,
    is_enabled,
    move,
    notify_soon,
)

from .account_removal import AccountRemovalRefused, check_removable
from .models import User

Status = DataRequest.Status


class AccountDeletionBlocked(Exception):
    """Compte que cet écran ne supprime pas ; `code` dit pourquoi."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def account_deletions() -> QuerySet[DataRequest]:
    return DataRequest.objects.filter(kind=DataRequest.Kind.ACCOUNT_DELETION)


def active_account_deletion(user: User) -> DataRequest | None:
    return (
        account_deletions()
        .filter(requester_id=user.pk, status__in=DataRequest.DELETION_ACTIVE)
        .first()
    )


def membership(user: User) -> ShopMember | None:
    """Même membre que `core.permissions.get_member` (premier par clé primaire)."""
    return ShopMember.objects.filter(user=user).order_by('pk').first()


def blocked_reason(user: User) -> str:
    """`owner_account`, `staff_account`, `no_shop`, ou vide."""
    try:
        check_removable(user)
    except AccountRemovalRefused as exc:
        return exc.code
    return '' if membership(user) else 'no_shop'


def request_account_deletion(user: User) -> DataRequest:
    """Programme la suppression du compte de `user` dans 7 jours."""
    if not is_enabled():
        raise DeletionDisabled()
    if code := blocked_reason(user):
        raise AccountDeletionBlocked(code)
    try:
        with transaction.atomic():
            request = account_deletions().create(
                kind=DataRequest.Kind.ACCOUNT_DELETION,
                shop_id=membership(user).shop_id,
                requester_id=user.pk,
                status=Status.SCHEDULED,
                due_at=timezone.now() + GRACE_PERIOD,
                notice_due=DataRequest.Notice.REQUESTED,
            )
            _log(request, user, 'account_deletion_requested')
            notify_soon()
    except IntegrityError as exc:
        raise DeletionInProgress() from exc
    return request


def cancel_account_deletion(user: User) -> DataRequest | None:
    """Annule la demande de `user` ; `None` s'il n'y en a pas, ou plus. Possible
    interrupteur coupé, accès suspendu, ou retiré de l'équipe."""
    request = (
        account_deletions()
        .filter(requester_id=user.pk, status=Status.SCHEDULED)
        .first()
    )
    if request is None:
        return None
    with transaction.atomic():
        if not move(
            request,
            Status.SCHEDULED,
            Status.CANCELLED,
            finished_at=timezone.now(),
            notice_due=DataRequest.Notice.CANCELLED,
        ):
            return None
        _log(request, user, 'account_deletion_cancelled')
        notify_soon()
    return request


def _log(request: DataRequest, user: User, action: str) -> None:
    """Sans la boutique : son propriétaire lirait la demande dans l'export de ses
    données, alors qu'il n'est prévenu qu'à la fin."""
    log_action(
        shop_id=str(NO_SHOP_ID),
        user=user,
        action=action,
        model_name='DataRequest',
        obj_id=request.pk,
        obj_repr=request.get_kind_display(),
    )
