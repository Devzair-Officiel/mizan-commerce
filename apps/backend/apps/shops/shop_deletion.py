"""Suppression différée d'une boutique : demande, état et annulation.

Chaque changement d'état passe par `move`, un `UPDATE … WHERE status = <état
attendu>` : à zéro ligne, un autre a agi avant, on s'arrête. L'exécution, 7 jours
plus tard, est dans `shop_deletion_run` ; les actions suspendues d'ici là dans
`deletion_guard`. Procédure : docs/exploitation/rgpd.md, §5.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.core.audit import log_action
from apps.subscriptions.models import Subscription
from apps.subscriptions.stripe_billing import refresh_subscription
from apps.subscriptions.stripe_closure import expire_checkouts, period_to_waive

from .data_requests import current_owner
from .deletion_guard import active_deletion, deletion_request_lock
from .models import DataRequest, Shop

Status = DataRequest.Status
GRACE_PERIOD = timedelta(days=7)


class NotShopOwner(Exception):
    """Seul le propriétaire demande ou annule la suppression de sa boutique."""


class DeletionDisabled(Exception):
    """Interrupteur coupé : aucune nouvelle demande, le support s'en charge."""


class DeletionInProgress(Exception):
    """Une demande de suppression est déjà active pour cette boutique ou ce compte."""


class WaiverRequired(Exception):
    """Temps déjà payé au-delà de l'échéance : le propriétaire doit y renoncer."""

    def __init__(self, paid_until: datetime) -> None:
        super().__init__('waiver_required')
        self.paid_until = paid_until


def is_enabled() -> bool:
    return settings.SHOP_DELETION_ENABLED is True


def deletions() -> QuerySet[DataRequest]:
    return DataRequest.objects.filter(kind=DataRequest.Kind.SHOP_DELETION)


# ── Demande ──────────────────────────────────────────────────────────────────


def request_shop_deletion(
    shop_id: UUID, requester: User, *, waived_until: datetime | None = None
) -> DataRequest:
    """Programme la suppression dans 7 jours.

    `waived_until` : fin de période payée affichée au propriétaire et à laquelle il
    a renoncé. Lève `ClosureRefused` si l'abonnement n'est pas résilié,
    `WaiverRequired` si du temps payé serait perdu sans cet accord,
    `ClosureUnavailable` ou `BillingError` si Stripe ne répond pas.
    """
    if current_owner(shop_id, requester.pk) is None:
        raise NotShopOwner()
    if not is_enabled():
        raise DeletionDisabled()
    with deletion_request_lock(shop_id):
        if active_deletion(shop_id) is not None:
            raise DeletionInProgress()
        # Refus connus d'avance, avant de toucher aux pages de paiement.
        _period_waived(shop_id, waived_until)
        _close_payments(shop_id)
        return _schedule(shop_id, requester, waived_until)


def _period_waived(shop_id: UUID, accepted: datetime | None) -> datetime | None:
    paid_until = period_to_waive(shop_id, timezone.now() + GRACE_PERIOD)
    if paid_until is not None and (accepted is None or accepted < paid_until):
        raise WaiverRequired(paid_until)
    return paid_until


def _close_payments(shop_id: UUID) -> None:
    """Ferme les pages de paiement ouvertes, puis relit Stripe : un paiement
    terminé juste avant, webhook pas encore reçu, est ainsi vu."""
    expire_checkouts(shop_id)
    shop = Shop.objects.get(pk=shop_id)
    if Subscription.objects.filter(shop=shop).exclude(stripe_customer_id='').exists():
        refresh_subscription(shop)


def _schedule(shop_id: UUID, requester: User, accepted: datetime | None) -> DataRequest:
    paid_until = _period_waived(shop_id, accepted)
    now = timezone.now()
    try:
        with transaction.atomic():
            request = DataRequest.objects.create(
                kind=DataRequest.Kind.SHOP_DELETION,
                shop_id=shop_id,
                requester_id=requester.pk,
                status=Status.SCHEDULED,
                due_at=now + GRACE_PERIOD,
                waived_at=now if paid_until else None,
                waived_until=paid_until,
                notice_due=DataRequest.Notice.REQUESTED,
            )
            _log(request, requester, 'shop_deletion_requested')
            notify_soon()
    except IntegrityError as exc:
        raise DeletionInProgress() from exc
    return request


# ── Annulation ───────────────────────────────────────────────────────────────


def cancel_shop_deletion(shop_id: UUID, user: User) -> DataRequest | None:
    """Annule la demande programmée ; `None` s'il n'y en a pas, ou plus. Possible
    interrupteur coupé.

    Abonnement déjà arrêté par une suppression ensuite reportée : la demande
    annulée le note (`subscription_stopped_at`) et le support reçoit un compte
    rendu, car du temps payé est perdu alors que la boutique est gardée.
    """
    if current_owner(shop_id, user.pk) is None:
        raise NotShopOwner()
    request = deletions().filter(shop_id=shop_id, status=Status.SCHEDULED).first()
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
        request.subscription_stopped_at = stopped_at(request)
        request.support_report_due = request.subscription_stopped_at is not None
        request.save(update_fields=['subscription_stopped_at', 'support_report_due'])
        _log(request, user, 'shop_deletion_cancelled')
        notify_soon()
    return request


def stopped_at(request: DataRequest) -> datetime | None:
    """Arrêt chez Stripe, même si le worker est mort avant de le noter : le temps
    payé court encore, mais la boutique n'a plus d'abonnement."""
    if request.subscription_stopped_at or request.waived_until is None:
        return request.subscription_stopped_at
    ended = Subscription.objects.filter(
        shop_id=request.shop_id, stripe_subscription_id=''
    ).first()
    early = ended and ended.cancelled_at and ended.cancelled_at < request.waived_until
    return ended.cancelled_at if early else None


# ── Outils ───────────────────────────────────────────────────────────────────


def notify_soon() -> None:
    """E-mail dès la validation ; courtier en panne, le passage suivant de
    `run_deletions` l'envoie."""
    from .tasks import send_shop_deletion_notices

    transaction.on_commit(send_shop_deletion_notices.delay, robust=True)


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
    moved = DataRequest.objects.filter(
        pk=request.pk, kind=request.kind, shop_id=request.shop_id, status=before
    ).update(status=after, **fields)
    if moved:
        request.refresh_from_db()
    return bool(moved)
