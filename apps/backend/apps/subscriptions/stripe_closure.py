"""Clôture de l'abonnement Stripe d'une boutique sur le point d'être supprimée.

`period_to_waive` sert à la demande (lecture locale). À l'échéance, Stripe seul
fait foi : `expire_checkouts`, `subscriptions_to_stop` (lecture), puis
`stop_subscriptions`. Un abonnement encore en cours n'est arrêté que s'il est déjà
résilié et que sa fin ne dépasse pas la date à laquelle le propriétaire a renoncé.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import stripe

from .models import Subscription
from .stripe_client import billing_enabled, get_client
from .stripe_sync import field_or_none, period_end, sync_subscription_from_stripe

logger = logging.getLogger(__name__)

ENDED_STATUSES = frozenset({'canceled', 'incomplete_expired'})
# Paiement en attente ou en retard : l'abonnement se termine ou se règle de
# lui-même (23 h pour `incomplete`, règle des 15 jours pour un retard).
UNSETTLED_STATUSES = frozenset({'incomplete', 'past_due', 'unpaid'})


class ClosureUnavailable(Exception):
    """Stripe ne permet pas de conclure maintenant : à refaire plus tard."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class ClosureRefused(Exception):
    """Abonnement en cours, sans renonciation valable."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def period_to_waive(shop_id: UUID, due_at: datetime) -> datetime | None:
    """Fin de la période payée à laquelle renoncer, si elle dépasse `due_at`.

    Refuse un abonnement non résilié ou en retard de paiement. Essai gratuit et
    formule attribuée : aucun abonnement Stripe, rien à abandonner.
    """
    local = _local(shop_id)
    if (
        local is None
        or not local.stripe_subscription_id
        or local.status == Subscription.STATUS_CANCELLED
    ):
        return None
    if local.status != Subscription.STATUS_ACTIVE or not local.cancel_at_period_end:
        raise ClosureRefused('subscription_active')
    end = local.current_period_end
    if end is None:
        raise ClosureRefused('subscription_active')
    return end if end > due_at else None


def expire_checkouts(shop_id: UUID) -> int:
    """Ferme les pages de paiement ouvertes : aucune ne doit créer d'abonnement
    après la suppression."""
    linked = _linked(shop_id)
    if linked is None:
        return 0
    client, local = linked
    with _stripe_errors(shop_id):
        sessions = client.v1.checkout.sessions.list(
            params={
                'customer': local.stripe_customer_id,
                'status': 'open',
                'limit': 100,
            }
        )
        ids = [session.id for session in sessions.auto_paging_iter()]
        for session_id in ids:
            client.v1.checkout.sessions.expire(session_id)
    return len(ids)


def subscriptions_to_stop(
    shop_id: UUID, waived_until: datetime | None, now: datetime
) -> list[str]:
    """Abonnements du client encore en cours, à arrêter ; lecture seule.

    Tous sont relus, pas seulement celui de notre base (webhook perdu, second
    abonnement).
    """
    linked = _linked(shop_id)
    if linked is None:
        return []
    client, local = linked
    with _stripe_errors(shop_id):
        remotes = client.v1.subscriptions.list(
            params={
                'customer': local.stripe_customer_id,
                'status': 'all',
                'limit': 100,
            }
        )
        live = [
            remote
            for remote in remotes.auto_paging_iter()
            if remote.status not in ENDED_STATUSES
        ]
    for remote in live:
        _check_waiver(remote, waived_until, now)
    return [remote.id for remote in live]


def stop_subscriptions(shop_id: UUID, remote_ids: list[str], key: str) -> None:
    """Arrête ces abonnements tout de suite, sans prorata ni facture, puis aligne
    la base. `key` rend l'arrêt rejouable sans effet."""
    linked = _linked(shop_id)
    if linked is None:
        return
    client, local = linked
    known = local.stripe_subscription_id
    with _stripe_errors(shop_id):
        for remote_id in remote_ids:
            client.v1.subscriptions.cancel(
                remote_id,
                params={'invoice_now': False, 'prorate': False},
                options={'idempotency_key': f'{key}-{remote_id}'},
            )
        if known and local.status != Subscription.STATUS_CANCELLED:
            sync_subscription_from_stripe(client, known)


def _check_waiver(remote: Any, waived_until: datetime | None, now: datetime) -> None:
    if remote.status in UNSETTLED_STATUSES:
        raise ClosureUnavailable('payment_pending')
    cancel_at = field_or_none(remote, 'cancel_at')
    if cancel_at is None and not field_or_none(remote, 'cancel_at_period_end'):
        raise ClosureRefused('subscription_active')
    end = (
        period_end(remote)
        if cancel_at is None
        else datetime.fromtimestamp(cancel_at, tz=UTC)
    )
    if end is None:
        raise ClosureRefused('subscription_active')
    if end <= now:
        # Période finie : Stripe clôt l'abonnement dans l'heure.
        raise ClosureUnavailable('subscription_ending')
    if waived_until is None:
        raise ClosureRefused('waiver_missing')
    if end > waived_until:
        raise ClosureRefused('period_extended')


def _local(shop_id: UUID) -> Subscription | None:
    return Subscription.objects.filter(shop_id=shop_id).first()


def _linked(shop_id: UUID) -> tuple[stripe.StripeClient, Subscription] | None:
    """Client Stripe et abonnement local ; `None` si la boutique n'a jamais eu
    affaire à Stripe."""
    local = _local(shop_id)
    if local is None:
        return None
    if not local.stripe_customer_id:
        if local.stripe_subscription_id:
            raise ClosureUnavailable('customer_missing')
        return None
    if not billing_enabled():
        raise ClosureUnavailable('billing_disabled')
    return get_client(), local


@contextmanager
def _stripe_errors(shop_id: UUID) -> Iterator[None]:
    try:
        yield
    except stripe.StripeError as exc:
        logger.warning(
            'Clôture Stripe de la boutique %s : %s, code %s',
            shop_id,
            type(exc).__name__,
            exc.code or '-',
        )
        raise ClosureUnavailable('stripe_unavailable') from exc
