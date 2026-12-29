"""Suppression différée d'une boutique : demande et annulation.

Chaque changement d'état passe par `move`, un `UPDATE … WHERE status = <état
attendu>` : à zéro ligne, un autre a agi avant, on s'arrête. L'exécution, 7 jours
plus tard, est dans `shop_deletion_run`. Procédure : docs/exploitation/rgpd.md, §5.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.core.audit import log_action
from apps.subscriptions.stripe_closure import period_to_waive

from .data_requests import current_owner
from .models import DataRequest

Status = DataRequest.Status
GRACE_PERIOD = timedelta(days=7)


class NotShopOwner(Exception):
    """Seul le propriétaire demande ou annule la suppression de sa boutique."""


class DeletionInProgress(Exception):
    """Une demande de suppression est déjà active pour cette boutique."""


class WaiverRequired(Exception):
    """Temps déjà payé au-delà de l'échéance : le propriétaire doit y renoncer."""

    def __init__(self, paid_until: datetime) -> None:
        super().__init__('waiver_required')
        self.paid_until = paid_until


def deletions() -> QuerySet[DataRequest]:
    return DataRequest.objects.filter(kind=DataRequest.Kind.SHOP_DELETION)


# ── Demande et annulation ────────────────────────────────────────────────────


def request_shop_deletion(
    shop_id: UUID, requester: User, *, waive_paid_period: bool = False
) -> DataRequest:
    """Programme la suppression dans 7 jours. Lève `ClosureRefused` si
    l'abonnement n'est pas résilié, `WaiverRequired` si du temps déjà payé serait
    perdu sans accord exprès."""
    if current_owner(shop_id, requester.pk) is None:
        raise NotShopOwner()
    now = timezone.now()
    due_at = now + GRACE_PERIOD
    waived_until = period_to_waive(shop_id, due_at)
    if waived_until is not None and not waive_paid_period:
        raise WaiverRequired(waived_until)
    try:
        with transaction.atomic():
            request = DataRequest.objects.create(
                kind=DataRequest.Kind.SHOP_DELETION,
                shop_id=shop_id,
                requester_id=requester.pk,
                status=Status.SCHEDULED,
                due_at=due_at,
                waived_at=now if waived_until else None,
                waived_until=waived_until,
            )
            _log(request, requester, 'shop_deletion_requested')
    except IntegrityError as exc:
        raise DeletionInProgress() from exc
    return request


def cancel_shop_deletion(shop_id: UUID, user: User) -> bool:
    """Annule la demande programmée ; faux s'il n'y en a pas, ou plus. Possible
    interrupteur coupé."""
    if current_owner(shop_id, user.pk) is None:
        raise NotShopOwner()
    request = deletions().filter(shop_id=shop_id, status=Status.SCHEDULED).first()
    if request is None:
        return False
    with transaction.atomic():
        done = move(
            request, Status.SCHEDULED, Status.CANCELLED, finished_at=timezone.now()
        )
        if done:
            _log(request, user, 'shop_deletion_cancelled')
    return done


def _log(request: DataRequest, user: User, action: str) -> None:
    log_action(
        shop_id=str(request.shop_id),
        user=user,
        action=action,
        model_name='DataRequest',
        obj_id=request.pk,
        obj_repr=request.get_kind_display(),
    )


def move(request: DataRequest, before: Status, after: Status, **fields: Any) -> bool:
    """Seule façon de changer d'état ; vrai si la demande était bien `before`."""
    moved = (
        deletions()
        .filter(pk=request.pk, shop_id=request.shop_id, status=before)
        .update(status=after, **fields)
    )
    if moved:
        request.refresh_from_db()
    return bool(moved)
