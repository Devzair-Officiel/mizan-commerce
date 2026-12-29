"""Effacement d'un client depuis sa fiche : droits, mot de passe, journal, libellés."""

from __future__ import annotations

import uuid
from decimal import Decimal
from io import StringIO
from typing import Any

import pytest
from django.conf import settings
from django.core.cache import caches
from django.core.management import call_command
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.factories import UserFactory
from apps.accounts.models import User
from apps.core.models import AuditLog
from apps.core.permissions import TOGGLEABLE_MODULES
from apps.exports.services import _customer_label
from apps.exports.texts import TEXTS
from apps.invoices.factories import InvoiceFactory
from apps.invoices.models import Invoice
from apps.loyalty.factories import LoyaltyCardFactory
from apps.notes.factories import NoteFactory
from apps.orders.factories import OrderFactory
from apps.quotes.factories import QuoteFactory
from apps.quotes.models import Quote
from apps.shops.factories import ShopFactory, ShopMemberFactory
from apps.shops.models import Shop, ShopMember
from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.test_utils import attach_subscription
from apps.zakat.factories import ZakatCalculationFactory
from apps.zakat.services import receivable_review

from .erasure import erase_customer
from .factories import CustomerFactory
from .models import ERASED_CUSTOMER_NAME, Customer

pytestmark = pytest.mark.django_db

NAME = 'Yasmina Ferhat'
PASSWORD = 'StrongPass123!'


def _member(shop: Shop, role: str, **kwargs: Any) -> tuple[User, APIClient]:
    user = UserFactory()
    user.set_password(PASSWORD)
    user.save(update_fields=['password'])
    ShopMemberFactory(shop=shop, user=user, role=role, **kwargs)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture
def ctx() -> dict[str, Any]:
    caches['throttle'].clear()
    shop = ShopFactory()
    owner, client = _member(shop, ShopMember.ROLE_OWNER)
    customer = CustomerFactory(shop=shop, name=NAME, first_name='')
    return {'shop': shop, 'owner': owner, 'client': client, 'customer': customer}


def _url(customer: Customer) -> str:
    return reverse('customer-erasure', args=[customer.pk])


def _is_intact(customer: Customer) -> bool:
    return Customer.objects.filter(
        pk=customer.pk, name=NAME, erased_at__isnull=True
    ).exists()


def _logs(customer: Customer) -> Any:
    return AuditLog.objects.filter(action='customer_erased', object_id=str(customer.pk))


def test_preview_lists_what_is_deleted_and_unpaid(ctx: dict[str, Any]) -> None:
    shop, customer = ctx['shop'], ctx['customer']
    NoteFactory(shop=shop, author=ctx['owner'], customer=customer)
    order = OrderFactory(shop=shop, customer=customer, payment_status='unpaid')
    InvoiceFactory(
        shop=shop,
        customer=customer,
        status=Invoice.STATUS_ISSUED,
        number='fa-2026-0001',
    )
    response = ctx['client'].get(_url(customer))
    assert response.status_code == 200
    assert set(response.data) == {
        'counts',
        'unpaid_invoice_numbers',
        'unpaid_order_numbers',
    }
    assert response.data['counts']['notes'] == 1
    # Ni fiche zakat (personnelle à un autre membre) ni ligne du journal.
    assert not {'zakat_calculations', 'audit_rows', 'draft_logs'} & set(
        response.data['counts']
    )
    assert response.data['unpaid_invoice_numbers'] == ['fa-2026-0001']
    assert response.data['unpaid_order_numbers'] == [order.order_number]
    assert NAME not in response.content.decode()
    assert _is_intact(customer)


@pytest.mark.parametrize('role', [ShopMember.ROLE_OWNER, ShopMember.ROLE_ADMIN])
def test_owner_and_admin_erase_with_password(ctx: dict[str, Any], role: str) -> None:
    customer = ctx['customer']
    user, client = (
        (ctx['owner'], ctx['client'])
        if role == ShopMember.ROLE_OWNER
        else _member(ctx['shop'], role)
    )
    response = client.post(_url(customer), {'password': PASSWORD}, format='json')
    assert response.status_code == 204
    customer.refresh_from_db()
    assert customer.is_erased and customer.name == ERASED_CUSTOMER_NAME
    log = _logs(customer).get()
    assert log.user_id == user.pk
    assert log.shop_id == ctx['shop'].pk
    assert log.object_repr == ERASED_CUSTOMER_NAME
    assert log.changes == {}


def test_staff_is_refused_even_with_every_module(ctx: dict[str, Any]) -> None:
    _, client = _member(
        ctx['shop'],
        ShopMember.ROLE_STAFF,
        permissions=list(TOGGLEABLE_MODULES),
    )
    assert client.get(_url(ctx['customer'])).status_code == 403
    response = client.post(_url(ctx['customer']), {'password': PASSWORD}, format='json')
    assert response.status_code == 403
    assert _is_intact(ctx['customer'])


def test_anonymous_is_refused(ctx: dict[str, Any]) -> None:
    client = APIClient()
    assert client.get(_url(ctx['customer'])).status_code == 401
    assert client.post(_url(ctx['customer']), {}, format='json').status_code == 401


def test_customer_of_another_shop_is_not_found(ctx: dict[str, Any]) -> None:
    foreign = CustomerFactory(shop=ShopFactory(), name=NAME, first_name='')
    client = ctx['client']
    unknown = reverse('customer-erasure', args=[uuid.uuid4()])
    for url in (_url(foreign), unknown):
        assert client.get(url).status_code == 404
        response = client.post(url, {'password': PASSWORD}, format='json')
        assert response.status_code == 404
    assert _is_intact(foreign)
    assert not _logs(foreign).exists()


@pytest.mark.parametrize('body', [{}, {'password': ''}, {'password': 'mauvais'}])
def test_missing_or_wrong_password_erases_nothing(
    ctx: dict[str, Any], body: dict[str, str]
) -> None:
    response = ctx['client'].post(_url(ctx['customer']), body, format='json')
    assert response.status_code == 400
    assert 'password' in response.data['errors']
    assert _is_intact(ctx['customer'])
    assert not _logs(ctx['customer']).exists()


def test_failures_count_with_those_of_the_login(ctx: dict[str, Any]) -> None:
    url, client = _url(ctx['customer']), ctx['client']
    for _ in range(settings.AXES_FAILURE_LIMIT):
        response = client.post(url, {'password': 'mauvais'}, format='json')
        assert response.status_code == 400
    # Bloqué, même avec le bon mot de passe ; la connexion l'est aussi.
    login = {'email': ctx['owner'].email, 'password': PASSWORD}
    for response in (
        client.post(url, {'password': PASSWORD}, format='json'),
        APIClient().post(reverse('auth-login'), login, format='json'),
    ):
        assert response.status_code == 429
        assert response.data['code'] == 'too_many_attempts'
        assert response['Retry-After'] == str(response.data['retry_after'])
    assert _is_intact(ctx['customer'])


def test_right_password_forgets_the_failures(ctx: dict[str, Any]) -> None:
    other = CustomerFactory(shop=ctx['shop'], name='Autre', first_name='')
    client = ctx['client']
    for customer in (ctx['customer'], other):
        for _ in range(settings.AXES_FAILURE_LIMIT - 1):
            client.post(_url(customer), {'password': 'mauvais'}, format='json')
        response = client.post(_url(customer), {'password': PASSWORD}, format='json')
        assert response.status_code == 204


def test_second_call_changes_nothing(ctx: dict[str, Any]) -> None:
    customer, client = ctx['customer'], ctx['client']
    client.post(_url(customer), {'password': PASSWORD}, format='json')
    erased_at = Customer.objects.get(pk=customer.pk).erased_at
    again = client.post(_url(customer), {'password': PASSWORD}, format='json')
    assert again.status_code == 204
    assert Customer.objects.get(pk=customer.pk).erased_at == erased_at
    assert _logs(customer).count() == 1
    assert client.get(_url(customer)).status_code == 404


def test_command_logs_without_author(ctx: dict[str, Any]) -> None:
    customer = ctx['customer']
    call_command(
        'erase_customer',
        str(ctx['shop'].pk),
        str(customer.pk),
        '--execute',
        stdout=StringIO(),
    )
    assert _logs(customer).get().user_id is None


# --- « Client supprimé » : un drapeau, traduit par l'interface ---


def test_orders_dashboard_and_search_flag_the_erased_customer(
    ctx: dict[str, Any],
) -> None:
    shop, client = ctx['shop'], ctx['client']
    kept = CustomerFactory(shop=shop, name='Cliente gardée', first_name='')
    for customer in (ctx['customer'], kept, None):
        OrderFactory(
            shop=shop,
            customer=customer,
            status='to_prepare',
            payment_status='unpaid',
            total_amount=Decimal('10.00'),
            amount_paid=Decimal('0.00'),
        )
    erase_customer(shop.pk, ctx['customer'].pk)
    expected = {ERASED_CUSTOMER_NAME: True, 'Cliente gardée': False, None: False}

    dashboard = client.get(reverse('dashboard-today')).data
    for block in ('orders_to_prepare', 'unpaid_orders'):
        rows = dashboard[block]['items']
        assert {
            row['customer_name']: row['customer_is_erased'] for row in rows
        } == expected
        assert not any('customer__erased_at' in row for row in rows)
    found = client.get(reverse('global-search'), {'q': 'supprimé'}).data
    assert [row['customer_is_erased'] for row in found['orders']['items']] == [True]


def test_only_anonymized_quotes_are_flagged(ctx: dict[str, Any]) -> None:
    shop, customer = ctx['shop'], ctx['customer']
    open_quote = QuoteFactory(
        shop=shop, customer=customer, status=Quote.STATUS_SENT, buyer_name=NAME
    )
    invoice = InvoiceFactory(
        shop=shop,
        customer=customer,
        status=Invoice.STATUS_ISSUED,
        number='fa-2026-0002',
    )
    invoiced = QuoteFactory(
        shop=shop,
        customer=customer,
        status=Quote.STATUS_INVOICED,
        invoice=invoice,
        buyer_name=NAME,
    )
    erase_customer(shop.pk, customer.pk)
    response = ctx['client'].get(reverse('quote-list'))
    rows = {row['id']: row for row in response.data['results']}
    assert rows[str(open_quote.pk)]['buyer_is_erased'] is True
    assert rows[str(invoiced.pk)]['buyer_is_erased'] is False
    assert rows[str(invoiced.pk)]['buyer_name'] == NAME
    # Plus de fiche à ouvrir, que l'acheteur soit anonymisé ou non.
    assert all(row['customer_is_erased'] for row in rows.values())


def test_invoice_keeps_the_name_but_flags_the_missing_record(
    ctx: dict[str, Any],
) -> None:
    shop, customer = ctx['shop'], ctx['customer']
    attach_subscription(shop, plan_code=SubscriptionPlan.CODE_SOLO)
    kept = CustomerFactory(shop=shop, name='Cliente gardée', first_name='')
    invoices = [
        InvoiceFactory(
            shop=shop,
            customer=buyer,
            status=Invoice.STATUS_ISSUED,
            number=f'fa-2026-001{index}',
            buyer_name=NAME,
        )
        for index, buyer in enumerate((customer, kept, None))
    ]
    erase_customer(shop.pk, customer.pk)
    details = [
        ctx['client'].get(reverse('invoice-detail', args=[invoice.pk])).data
        for invoice in invoices
    ]
    assert [row['customer_is_erased'] for row in details] == [True, False, False]
    assert details[0]['buyer_name'] == NAME


def test_order_of_an_erased_customer_can_still_be_edited(ctx: dict[str, Any]) -> None:
    order = OrderFactory(
        shop=ctx['shop'], customer=ctx['customer'], discount_amount=Decimal('0.00')
    )
    erase_customer(ctx['shop'].pk, ctx['customer'].pk)
    url = reverse('order-detail', args=[order.pk])
    # L'écran n'envoie le client que s'il change : renvoyer un client effacé est refusé.
    refused = {'customer': str(ctx['customer'].pk), 'shipping_amount': '3.00'}
    assert ctx['client'].patch(url, refused, format='json').status_code == 400
    response = ctx['client'].patch(url, {'shipping_amount': '3.00'}, format='json')
    assert response.status_code == 200
    order.refresh_from_db()
    assert order.customer_id == ctx['customer'].pk
    assert order.shipping_amount == Decimal('3.00')


def test_zakat_orders_and_loyalty_cards_are_flagged(ctx: dict[str, Any]) -> None:
    shop, customer = ctx['shop'], ctx['customer']
    order = OrderFactory(
        shop=shop,
        customer=customer,
        status='to_prepare',
        payment_status='unpaid',
        total_amount=Decimal('10.00'),
        amount_paid=Decimal('0.00'),
    )
    LoyaltyCardFactory(shop=shop, customer=customer)
    erase_customer(shop.pk, customer.pk)
    calc = ZakatCalculationFactory(
        shop=shop,
        receivable_items=[
            {
                'id': str(uuid.uuid4()),
                'order_id': str(order.pk),
                'label': ERASED_CUSTOMER_NAME,
                'amount': '10.00',
                'doubtful': False,
                'scope': 'shop',
            }
        ],
    )
    linked = receivable_review(calc)['linked']
    assert [row['customer_is_erased'] for row in linked] == [True]
    cards = ctx['client'].get(reverse('loyalty-card-list')).data
    rows = cards['results'] if isinstance(cards, dict) else cards
    assert [row['customer_is_erased'] for row in rows] == [True]


@pytest.mark.parametrize(
    ('lang', 'label'),
    [('fr', 'Client supprimé'), ('en', 'Deleted customer'), ('ar', 'عميل محذوف')],
)
def test_orders_export_translates_the_label(
    ctx: dict[str, Any], lang: str, label: str
) -> None:
    order = OrderFactory(shop=ctx['shop'], customer=ctx['customer'])
    erase_customer(ctx['shop'].pk, ctx['customer'].pk)
    order.refresh_from_db()
    assert _customer_label(order, TEXTS[lang]) == label
