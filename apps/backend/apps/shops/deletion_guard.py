"""Actions suspendues pendant le délai de suppression d'une boutique.

Demande et actions suspendues (paiement, reprise, changement de formule, portail
Stripe, ajout de membre) prennent le même verrou PostgreSQL, propre à la boutique :
exclusif pour la demande, partagé pour les actions. Une action qui voit « pas de
demande » le garde jusqu'à sa fin, appel Stripe compris : aucune demande ne peut
donc se glisser entre le contrôle et l'action. Sans attente : le second des deux est
refusé et peut réessayer.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import wraps
from typing import Concatenate, ParamSpec, TypeVar
from uuid import UUID

from rest_framework import status
from rest_framework.exceptions import APIException

from apps.core.locks import advisory_key, session_lock, transaction_lock

from .models import DataRequest, Shop

P = ParamSpec('P')
R = TypeVar('R')


class _Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT

    def __init__(self) -> None:
        super().__init__({'detail': self.default_detail, 'code': self.default_code})


class ShopDeletionPending(_Conflict):
    default_detail = (
        'La suppression de cette boutique est programmée : annulez-la avant.'
    )
    default_code = 'shop_deletion_pending'


class ShopBusy(_Conflict):
    default_detail = 'Une autre opération est en cours. Réessayez dans un instant.'
    default_code = 'shop_busy'


def active_deletion(shop_id: UUID) -> DataRequest | None:
    return DataRequest.objects.filter(
        kind=DataRequest.Kind.SHOP_DELETION,
        shop_id=shop_id,
        status__in=DataRequest.DELETION_ACTIVE,
    ).first()


@contextmanager
def deletion_request_lock(shop_id: UUID) -> Iterator[None]:
    """Côté demande : aucune action suspendue n'est en cours ni ne commence."""
    with session_lock(_key(shop_id)) as acquired:
        if not acquired:
            raise ShopBusy()
        yield


def suspended_during_deletion(
    action: Callable[Concatenate[Shop, P], R],
) -> Callable[Concatenate[Shop, P], R]:
    """Côté action, hors transaction : verrou tenu jusqu'au retour de Stripe."""

    @wraps(action)
    def guarded(shop: Shop, *args: P.args, **kwargs: P.kwargs) -> R:
        with session_lock(_key(shop.pk), shared=True) as acquired:
            _check(shop.pk, acquired=acquired)
            return action(shop, *args, **kwargs)

    return guarded


def refuse_during_deletion(shop_id: UUID) -> None:
    """Côté action, dans une transaction : verrou tenu jusqu'à sa validation."""
    _check(shop_id, acquired=transaction_lock(_key(shop_id), shared=True))


def _check(shop_id: UUID, *, acquired: bool) -> None:
    if active_deletion(shop_id) is not None:
        raise ShopDeletionPending()
    if not acquired:
        raise ShopBusy()


def _key(shop_id: UUID) -> int:
    return advisory_key('shop-deletion', shop_id)
