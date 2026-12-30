"""Suppression du compte d'un membre à sa demande (RGPD) : `delete_member_account`,
et `account_deletion_run` quand la demande vient de « Mon profil ».

En une transaction : le compte est retiré de chaque boutique (`remove_member`,
profil et fiches zakat de la boutique compris), ses lignes de journal zakat, ses
jetons de connexion et ses connexions axes sont supprimés, puis le compte. Les
champs auteur qui pointent vers lui (commandes, notes, mouvements de stock…)
passent à NULL par la base ; les données des boutiques restent.

Refus : propriétaire d'une boutique (sa boutique part avec `delete_shop_data`),
compte d'administration de Mizan (is_staff, is_superuser). Le journal ne porte
que l'id du compte et des nombres.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from uuid import UUID

from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from django.db import models, transaction
from django.db.models import QuerySet
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

from apps.core.audit import ZAKAT_LOGS
from apps.core.models import AuditLog
from apps.shops.models import ShopMember
from apps.shops.services import remove_member
from apps.zakat.models import ZakatCalculation, ZakatProfile, ZakatReceivableFollowUp

from .models import User
from .services import axes_username_q

logger = logging.getLogger(__name__)


class AccountNotFound(Exception):
    """Aucun compte avec cet id."""


class AccountRemovalRefused(Exception):
    """Suppression impossible en l'état ; le message dit quoi faire, `code` le
    résume pour la suppression demandée depuis l'application."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class AccountRemovalPlan:
    user_id: UUID
    # Adhésions : (boutique, rôle), retirées une à une.
    memberships: list[tuple[UUID, str]] = field(default_factory=list)
    # Lignes supprimées, par libellé (`app.Model`).
    counts: dict[str, int] = field(default_factory=dict)
    # Champs auteur vidés (`app.Model.champ`), lignes gardées.
    nulled: dict[str, int] = field(default_factory=dict)
    executed: bool = False


def _get_user(user_id: UUID, *, lock: bool) -> User:
    users = User.objects.select_for_update() if lock else User.objects
    try:
        return users.get(pk=user_id)
    except User.DoesNotExist:
        raise AccountNotFound() from None


def check_removable(user: User) -> None:
    if user.is_staff or user.is_superuser:
        raise AccountRemovalRefused(
            "Compte d'administration de Mizan (is_staff ou is_superuser) : retirez "
            "ces droits d'abord, dans l'administration.",
            'staff_account',
        )
    _refuse_owner(
        ShopMember.objects.filter(user=user, role=ShopMember.ROLE_OWNER)
        .order_by('shop_id')
        .values_list('shop_id', flat=True)
    )


def _refuse_owner(owned: Iterable[UUID]) -> None:
    if owned := list(owned):
        raise AccountRemovalRefused(
            'Ce compte est propriétaire de la boutique '
            + ', '.join(str(pk) for pk in owned)
            + ' : sa suppression passe par delete_shop_data.',
            'owner_account',
        )


def _deleted(user: User) -> dict[str, QuerySet]:
    """Lignes supprimées, dans l'ordre ; adhésions à part (`remove_member`)."""
    rows: dict[str, QuerySet] = {
        'zakat.ZakatReceivableFollowUp': ZakatReceivableFollowUp.objects.filter(
            user=user
        ),
        'zakat.ZakatCalculation': ZakatCalculation.objects.filter(user=user),
        'zakat.ZakatProfile': ZakatProfile.objects.filter(user=user),
        'core.AuditLog (zakat)': AuditLog.objects.filter(ZAKAT_LOGS, user=user),
        'token_blacklist.OutstandingToken': OutstandingToken.objects.filter(user=user),
    }
    for model in (AccessAttempt, AccessLog, AccessFailureLog):
        rows[model._meta.label] = model.objects.filter(axes_username_q(user.email))
    return rows


def _nulled(user: User) -> dict[str, int]:
    """Champs auteur en SET_NULL : lignes gardées qui perdent leur auteur."""
    counts = {}
    for rel in User._meta.related_objects:
        model = rel.related_model
        if rel.on_delete is not models.SET_NULL or model is OutstandingToken:
            continue
        qs = model.objects.filter(**{rel.field.name: user})
        if model is AuditLog:
            qs = qs.exclude(ZAKAT_LOGS)
        counts[f'{model._meta.label}.{rel.field.name}'] = qs.count()
    return counts


def _plan(user: User) -> AccountRemovalPlan:
    memberships = ShopMember.objects.filter(user=user).order_by('shop_id')
    return AccountRemovalPlan(
        user_id=user.pk,
        memberships=list(memberships.values_list('shop_id', 'role')),
        counts={label: qs.count() for label, qs in _deleted(user).items()},
        nulled=_nulled(user),
    )


def plan_account_removal(user_id: UUID) -> AccountRemovalPlan:
    """Simulation : ce que `remove_member_account` ferait ; refus compris."""
    user = _get_user(user_id, lock=False)
    check_removable(user)
    return _plan(user)


@transaction.atomic
def remove_member_account(user_id: UUID, confirm_email: str) -> AccountRemovalPlan:
    """Supprime le compte ; `confirm_email` : son adresse, à la casse près, sauf
    si un autre compte porte la même adresse à la casse près."""
    user = _get_user(user_id, lock=True)
    check_removable(user)
    confirm = confirm_email.strip()
    # Un autre compte à la même adresse à la casse près : adresse exacte exigée.
    twin = User.objects.filter(email__iexact=user.email).exclude(pk=user.pk).exists()
    if confirm != user.email if twin else confirm.casefold() != user.email.casefold():
        raise AccountRemovalRefused(
            "--confirm-email ne correspond pas à l'adresse de ce compte.",
            'email_mismatch',
        )
    # Adhésions verrouillées puis relues : un compte devenu propriétaire depuis
    # `check_removable` est refusé proprement, sans trace de `remove_member`.
    members = list(
        ShopMember.objects.select_for_update(of=('self',))
        .filter(user=user)
        .select_related('shop', 'user')
        .order_by('shop_id')
    )
    _refuse_owner(m.shop_id for m in members if m.role == ShopMember.ROLE_OWNER)
    plan = _plan(user)
    for member in members:
        remove_member(member)
    plan.counts['shops.ShopMember'] = len(plan.memberships)
    # Zakat restée dans une boutique dont le compte n'est plus membre, journal,
    # jetons, connexions.
    for qs in _deleted(user).values():
        qs.delete()
    user.delete()
    plan.executed = True
    logger.info(
        'Compte %s supprimé : %s adhésions, %s',
        user_id,
        len(plan.memberships),
        ', '.join(f'{label}={count}' for label, count in sorted(plan.counts.items())),
    )
    return plan
