"""Suppression du compte d'un membre (`account_removal`, `delete_member_account`)."""

from __future__ import annotations

from io import StringIO
from typing import Any
from unittest import mock

import pytest
from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from django.core.management import CommandError, call_command
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.models import AuditLog
from apps.notes.factories import NoteFactory, ReminderFactory
from apps.notes.models import Note, Reminder
from apps.orders.factories import OrderFactory
from apps.orders.models import Order
from apps.shops.factories import ShopFactory, ShopMemberFactory
from apps.shops.models import ShopMember
from apps.shops.test_data_removal import _axes
from apps.zakat.factories import (
    ZakatCalculationFactory,
    ZakatProfileFactory,
    ZakatReceivableFollowUpFactory,
)
from apps.zakat.models import ZakatCalculation, ZakatProfile, ZakatReceivableFollowUp

from .account_removal import (
    AccountRemovalRefused,
    plan_account_removal,
    remove_member_account,
)
from .factories import UserFactory
from .models import User

pytestmark = pytest.mark.django_db

EMAIL = 'membre@example.com'
ZAKAT_MODELS = (ZakatProfile, ZakatCalculation, ZakatReceivableFollowUp)
AXES_MODELS = (AccessAttempt, AccessLog, AccessFailureLog)


def _personal_data(shop: Any, user: Any) -> None:
    """Zakat, journal, auteur, jeton et connexions d'un compte dans une boutique."""
    ZakatProfileFactory(shop=shop, user=user)
    ZakatReceivableFollowUpFactory(
        calculation=ZakatCalculationFactory(shop=shop, user=user)
    )
    for action, model_name in (
        ('zakat_created', 'ZakatCalculation'),
        ('order_created', 'Order'),
    ):
        AuditLog.objects.create(
            shop_id=shop.pk, user=user, action=action, model_name=model_name
        )
    OrderFactory(shop=shop, created_by=user)
    NoteFactory(shop=shop, author=user)


@pytest.fixture
def ctx() -> dict[str, Any]:
    shops, owners = [], []
    for tag in ('a', 'b'):
        shop = ShopFactory()
        owner = UserFactory(email=f'owner-{tag}@example.com')
        ShopMemberFactory(shop=shop, user=owner, role=ShopMember.ROLE_OWNER)
        _personal_data(shop, owner)
        RefreshToken.for_user(owner)
        _axes(owner.email)
        shops.append(shop)
        owners.append(owner)
    user = UserFactory(email=EMAIL)
    members = [
        ShopMemberFactory(shop=shops[0], user=user, role=ShopMember.ROLE_STAFF),
        ShopMemberFactory(shop=shops[1], user=user, role=ShopMember.ROLE_ADMIN),
    ]
    for shop in shops:
        _personal_data(shop, user)
    reminder = ReminderFactory(shop=shops[0], author=owners[0], assigned_to=members[0])
    RefreshToken.for_user(user)
    _axes(EMAIL)
    # Même adresse à la casse près : un autre compte, jamais touché.
    twin = UserFactory(email=EMAIL.upper())
    _axes(twin.email)
    return {
        'shops': shops,
        'owners': owners,
        'user': user,
        'twin': twin,
        'reminder': reminder,
    }


def _snapshot(users: list[Any]) -> dict[str, int]:
    """Lignes des autres comptes, par modèle : doivent rester identiques."""
    emails = [user.email for user in users]
    counts = {
        model._meta.label: model.objects.filter(user__in=users).count()
        for model in (*ZAKAT_MODELS, AuditLog, OutstandingToken)
    }
    for model in AXES_MODELS:
        counts[model._meta.label] = model.objects.filter(username__in=emails).count()
    counts['orders'] = Order.objects.filter(created_by__in=users).count()
    counts['notes'] = Note.objects.filter(author__in=users).count()
    return counts


def test_owner_is_refused(ctx: dict[str, Any]) -> None:
    owner = ctx['owners'][0]
    with pytest.raises(AccountRemovalRefused, match='delete_shop_data'):
        plan_account_removal(owner.pk)
    with pytest.raises(CommandError, match=str(ctx['shops'][0].pk)):
        call_command(
            'delete_member_account',
            str(owner.pk),
            '--execute',
            '--confirm-email',
            owner.email,
        )
    assert User.objects.filter(pk=owner.pk).exists()


def test_account_turned_owner_meanwhile_is_refused_cleanly(
    ctx: dict[str, Any],
) -> None:
    # Devenu propriétaire après la vérification de départ : refus, pas de trace.
    user, shop = ctx['user'], ctx['shops'][1]
    ShopMember.objects.filter(user=user, shop=shop).update(role=ShopMember.ROLE_OWNER)
    with (
        mock.patch('apps.accounts.account_removal.check_removable'),
        pytest.raises(CommandError, match=f'{shop.pk} : sa suppression'),
    ):
        call_command(
            'delete_member_account', str(user.pk), '--execute', '--confirm-email', EMAIL
        )
    assert ShopMember.objects.filter(user=user).count() == 2
    assert User.objects.filter(pk=user.pk).exists()


@pytest.mark.parametrize('flag', ['is_staff', 'is_superuser'])
def test_administration_accounts_are_refused(ctx: dict[str, Any], flag: str) -> None:
    User.objects.filter(pk=ctx['user'].pk).update(**{flag: True})
    with pytest.raises(CommandError, match='is_staff ou is_superuser'):
        call_command(
            'delete_member_account',
            str(ctx['user'].pk),
            '--execute',
            '--confirm-email',
            EMAIL,
        )
    assert User.objects.filter(pk=ctx['user'].pk).exists()


def test_simulation_lists_the_memberships_and_changes_nothing(
    ctx: dict[str, Any],
) -> None:
    out = StringIO()
    call_command('delete_member_account', str(ctx['user'].pk), stdout=out)
    text = out.getvalue()
    a, b = ctx['shops']
    assert f'boutique {a.pk} (staff)' in text
    assert f'boutique {b.pk} (admin)' in text
    assert 'zakat.ZakatCalculation: 2' in text
    assert 'orders.Order.created_by: 2' in text
    assert 'Simulation' in text and EMAIL not in text
    assert ShopMember.objects.filter(user=ctx['user']).count() == 2


def test_confirmation_is_required_and_exact(ctx: dict[str, Any]) -> None:
    user_id = str(ctx['user'].pk)
    with pytest.raises(CommandError, match='exige --confirm-email'):
        call_command('delete_member_account', user_id, '--execute')
    for wrong in ('autre@example.com', EMAIL + 'x'):
        with pytest.raises(CommandError, match='ne correspond pas'):
            call_command(
                'delete_member_account', user_id, '--execute', '--confirm-email', wrong
            )
    assert User.objects.filter(pk=user_id).exists()


def test_account_and_personal_data_are_deleted(
    ctx: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    user, reminder = ctx['user'], ctx['reminder']
    others = [*ctx['owners'], ctx['twin']]
    before = _snapshot(others)
    out = StringIO()
    with caplog.at_level('INFO', logger='apps.accounts.account_removal'):
        call_command(
            'delete_member_account',
            str(user.pk),
            '--execute',
            '--confirm-email',
            EMAIL,  # un jumeau existe : adresse exacte
            stdout=out,
        )
    assert not User.objects.filter(pk=user.pk).exists()
    assert not ShopMember.objects.filter(user_id=user.pk).exists()
    for model in (*ZAKAT_MODELS, OutstandingToken):
        assert not model.objects.filter(user_id=user.pk).exists(), model
    # Journal zakat supprimé ; le reste du journal gardé, sans auteur.
    assert not AuditLog.objects.filter(action='zakat_created', user=None).exists()
    assert AuditLog.objects.filter(action='order_created', user=None).count() == 2
    assert Order.objects.filter(created_by=None).count() == 2
    assert Note.objects.filter(author=None).count() == 2
    reminder.refresh_from_db()
    assert reminder.assigned_to_id is None and Reminder.objects.count() == 1
    for model in AXES_MODELS:
        assert not model.objects.filter(username=EMAIL).exists(), model
    assert _snapshot(others) == before
    assert str(user.pk) in caplog.text
    assert EMAIL not in caplog.text.lower() and EMAIL not in out.getvalue().lower()


def test_unknown_account(ctx: dict[str, Any]) -> None:
    with pytest.raises(CommandError, match='Aucun compte'):
        call_command('delete_member_account', '00000000-0000-0000-0000-000000000001')


def test_service_refuses_a_wrong_email(ctx: dict[str, Any]) -> None:
    with pytest.raises(AccountRemovalRefused):
        remove_member_account(ctx['user'].pk, ctx['twin'].email + '.fr')


def test_twin_account_requires_the_exact_email(ctx: dict[str, Any]) -> None:
    # Adresse du jumeau (même adresse à la casse près) sur l'id du compte : refus.
    twin = ctx['twin']
    with pytest.raises(AccountRemovalRefused, match='ne correspond pas'):
        remove_member_account(twin.pk, EMAIL)
    assert User.objects.filter(pk=twin.pk).exists()
    remove_member_account(twin.pk, twin.email)
    assert not User.objects.filter(pk=twin.pk).exists()
    assert User.objects.filter(pk=ctx['user'].pk).exists()
    # Plus de jumeau : la casse ne compte plus.
    remove_member_account(ctx['user'].pk, EMAIL.title())
    assert not User.objects.filter(pk=ctx['user'].pk).exists()
