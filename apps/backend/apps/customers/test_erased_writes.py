"""Un client effacé ne se rattache plus à rien : chaque écriture qui accepte un
id de client le refuse (400, même message qu'un client inconnu)."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.core.cache import caches
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.comms.test_document_email import issued_invoice
from apps.invoices.tests import _make_shop
from apps.loyalty.models import LoyaltyCard
from apps.loyalty.services import get_or_create_card
from apps.orders import services as order_services
from apps.orders.factories import OrderFactory
from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.test_utils import attach_subscription

from .erasure import erase_customer
from .factories import CustomerFactory
from .models import Customer

pytestmark = pytest.mark.django_db

NOT_FOUND = 'Client introuvable.'
LINE = {'description': 'Prestation', 'quantity': '1', 'unit_price_ht': '50.00'}


@pytest.fixture
def ctx() -> SimpleNamespace:
    user, shop, variant, customer = _make_shop('erased-writes@example.com')
    attach_subscription(shop, SubscriptionPlan.CODE_BOUTIQUE)
    erased = CustomerFactory(shop=shop)
    card = LoyaltyCard.objects.create(shop=shop, customer=erased)
    erase_customer(shop.pk, erased.pk)
    api = APIClient()
    api.force_authenticate(user)
    return SimpleNamespace(
        user=user,
        shop=shop,
        variant=variant,
        customer=customer,
        erased=str(erased.pk),
        card=card,
        api=api,
    )


def _refused(response, status: int = 400) -> None:  # noqa: ANN001
    assert response.status_code == status, response.data
    assert NOT_FOUND in str(response.data)


def test_order_creation_refuses_an_erased_customer(ctx: SimpleNamespace) -> None:
    items = [{'variant': str(ctx.variant.pk), 'quantity': 1}]
    response = ctx.api.post(
        reverse('order-list'), {'customer': ctx.erased, 'items': items}, format='json'
    )
    _refused(response)


def test_order_update_refuses_erased_and_foreign_customers(
    ctx: SimpleNamespace,
) -> None:
    order = order_services.create_order(ctx.shop, ctx.user)
    url = reverse('order-detail', args=[order.pk])
    _, other_shop, _, foreign = _make_shop('erased-writes-other@example.com')
    for customer in (
        ctx.erased,
        str(foreign.pk),
        '00000000-0000-0000-0000-000000000000',
    ):
        _refused(ctx.api.patch(url, {'customer': customer}, format='json'))
    order.refresh_from_db()
    assert order.customer_id is None
    response = ctx.api.patch(url, {'customer': str(ctx.customer.pk)}, format='json')
    assert response.status_code == 200, response.data
    assert response.data['customer'] == ctx.customer.pk


def test_invoice_drafts_refuse_an_erased_customer(ctx: SimpleNamespace) -> None:
    create = reverse('invoice-draft-create')
    _refused(
        ctx.api.post(create, {'customer': ctx.erased, 'lines': [LINE]}, format='json')
    )
    response = ctx.api.post(
        create, {'customer': str(ctx.customer.pk), 'lines': [LINE]}, format='json'
    )
    draft = response.data
    _refused(
        ctx.api.patch(
            reverse('invoice-draft', args=[draft['id']]),
            {'customer': ctx.erased, 'updated_at': draft['updated_at']},
            format='json',
        )
    )


def test_quote_drafts_refuse_an_erased_customer(ctx: SimpleNamespace) -> None:
    response = ctx.api.post(
        reverse('quote-draft-create'),
        {'customer': ctx.erased, 'lines': [LINE]},
        format='json',
    )
    _refused(response)


def test_loyalty_refuses_points_for_an_erased_customer(ctx: SimpleNamespace) -> None:
    for name in ('loyalty-card-earn', 'loyalty-card-redeem', 'loyalty-card-adjust'):
        response = ctx.api.post(
            reverse(name, args=[ctx.card.pk]), {'points': 5}, format='json'
        )
        _refused(response)
    ctx.card.refresh_from_db()
    assert ctx.card.points_balance == 0
    with pytest.raises(ValueError, match=NOT_FOUND):
        get_or_create_card(ctx.shop, ctx.card.customer)


def test_notes_and_reminders_refuse_an_erased_customer(ctx: SimpleNamespace) -> None:
    _refused(
        ctx.api.post(
            reverse('note-list'),
            {'content': 'À rappeler', 'customer': ctx.erased},
            format='json',
        )
    )
    due = (timezone.now() + timedelta(days=1)).isoformat()
    _refused(
        ctx.api.post(
            reverse('reminder-list'),
            {'title': 'Relancer', 'due_at': due, 'customer': ctx.erased},
            format='json',
        )
    )


def test_prepared_messages_refuse_an_erased_customer(ctx: SimpleNamespace) -> None:
    # Même réponse qu'un client inconnu dans ce module (404).
    response = ctx.api.post(
        reverse('prepared-message-list'),
        {
            'template_type': 'unpaid_followup',
            'context_type': 'customer',
            'context_id': ctx.erased,
            'customer_id': ctx.erased,
            'custom_message': 'Bonjour, il reste un solde.',
        },
        format='json',
    )
    _refused(response, 404)


def test_notes_and_reminders_answer_alike_for_foreign_and_unknown_ids(
    ctx: SimpleNamespace,
) -> None:
    _, _, _, foreign = _make_shop('erased-writes-foreign@example.com')
    foreign_order = OrderFactory(shop=foreign.shop)
    unknown = '00000000-0000-0000-0000-000000000000'
    due = (timezone.now() + timedelta(days=1)).isoformat()
    payloads = {
        'note-list': {'content': 'À rappeler'},
        'reminder-list': {'title': 'Relancer', 'due_at': due},
    }
    for name, payload in payloads.items():
        for field, value, message in (
            ('customer', str(foreign.pk), NOT_FOUND),
            ('customer', unknown, NOT_FOUND),
            ('order', str(foreign_order.pk), 'Commande introuvable.'),
            ('order', unknown, 'Commande introuvable.'),
        ):
            response = ctx.api.post(
                reverse(name), {**payload, field: value}, format='json'
            )
            assert response.status_code == 400, response.data
            assert response.data['errors'] == {field: [message]}, (name, field)


def test_document_email_and_link_refuse_an_erased_customer(
    ctx: SimpleNamespace,
) -> None:
    # Document émis : il reste, mais ne s'envoie ni ne se partage plus (409).
    caches['throttle'].clear()
    invoice = issued_invoice(ctx.shop, customer=Customer.objects.get(pk=ctx.erased))
    ref = {'document_kind': 'invoice', 'document_id': str(invoice.pk)}
    email = {
        **ref,
        'to': 'client@example.com',
        'subject': 'Facture',
        'message': 'Bonjour',
    }  # noqa: E501
    for name, payload in (('document-email-list', email), ('document-link-list', ref)):
        response = ctx.api.post(reverse(name), payload, format='json')
        assert response.status_code == 409, response.data
        assert response.data['code'] == 'customer_erased'


def test_notes_and_reminders_refuse_an_order_of_an_erased_customer(
    ctx: SimpleNamespace,
) -> None:
    order = OrderFactory(shop=ctx.shop, customer=Customer.objects.get(pk=ctx.erased))
    note = ctx.api.post(
        reverse('note-list'), {'content': 'À rappeler'}, format='json'
    ).data
    due = (timezone.now() + timedelta(days=1)).isoformat()
    for method, name, args, payload in (
        ('post', 'note-list', [], {'content': 'À rappeler'}),
        ('post', 'reminder-list', [], {'title': 'Relancer', 'due_at': due}),
        # Note existante, rattachée après coup à la commande.
        ('patch', 'note-detail', [note['id']], {}),
    ):
        response = getattr(ctx.api, method)(
            reverse(name, args=args), {**payload, 'order': str(order.pk)}, format='json'
        )
        assert response.status_code == 400, response.data
        assert response.data['errors'] == {
            'order': ['Le client de cette commande a été effacé.']
        }
