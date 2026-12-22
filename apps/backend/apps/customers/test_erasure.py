"""Effacement RGPD d'un client (`erasure`, `erase_customer`)."""

from __future__ import annotations

import uuid
from io import StringIO
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.factories import UserFactory
from apps.comms.factories import (
    DocumentEmailFactory,
    DocumentShareLinkFactory,
    PreparedMessageFactory,
)
from apps.comms.models import DocumentEmail, DocumentShareLink, PreparedMessage
from apps.core.models import AuditLog
from apps.invoices.factories import InvoiceFactory, InvoiceLineFactory
from apps.invoices.models import Invoice, InvoiceLine
from apps.loyalty.factories import LoyaltyCardFactory, LoyaltyTransactionFactory
from apps.notes.factories import NoteFactory, ReminderFactory
from apps.notes.models import Note, Reminder
from apps.orders.factories import OrderFactory
from apps.quotes.factories import QuoteFactory
from apps.quotes.models import Quote
from apps.shops.factories import ShopFactory, ShopMemberFactory
from apps.shops.models import ShopMember
from apps.zakat.factories import ZakatCalculationFactory

from .erasure import CustomerNotFound, erase_customer, plan_customer_erasure
from .factories import CustomerFactory
from .models import ERASED_CUSTOMER_NAME, Customer

pytestmark = pytest.mark.django_db

NAME = 'Yasmina Ferhat'
EMAIL = 'yasmina@exemple.fr'


@pytest.fixture
def ctx() -> dict[str, Any]:
    shop = ShopFactory()
    owner = UserFactory()
    member = ShopMemberFactory(shop=shop, user=owner, role=ShopMember.ROLE_OWNER)
    customer = CustomerFactory(
        shop=shop, name=NAME, first_name='', email=EMAIL, siren='123456789'
    )
    other = CustomerFactory(shop=shop, name='Autre Client')
    client = APIClient()
    client.force_authenticate(user=owner)
    return {
        'shop': shop,
        'owner': owner,
        'member': member,
        'customer': customer,
        'other': other,
        'client': client,
    }


def _erase(ctx: dict[str, Any]) -> Any:
    return erase_customer(ctx['shop'].pk, ctx['customer'].pk)


def test_identity_is_emptied(ctx: dict[str, Any]) -> None:
    _erase(ctx)
    customer = Customer.objects.get(pk=ctx['customer'].pk)
    assert customer.name == ERASED_CUSTOMER_NAME
    for name in (
        'first_name',
        'siren',
        'phone',
        'email',
        'address_line',
        'city',
        'postal_code',
        'country',
        'notes',
    ):
        assert getattr(customer, name) == ''
    assert not customer.is_active
    assert customer.erased_at is not None
    assert customer.is_erased
    other = Customer.objects.get(pk=ctx['other'].pk)
    assert other.name == 'Autre Client' and other.erased_at is None


def test_notes_reminders_and_prepared_messages_are_deleted(ctx: dict[str, Any]) -> None:
    shop, owner, customer = ctx['shop'], ctx['owner'], ctx['customer']
    NoteFactory(shop=shop, author=owner, customer=customer)
    ReminderFactory(shop=shop, author=owner, customer=customer)
    PreparedMessageFactory(shop=shop, customer=customer)
    kept = [
        NoteFactory(shop=shop, author=owner, customer=ctx['other']),
        ReminderFactory(shop=shop, author=owner, customer=ctx['other']),
        PreparedMessageFactory(shop=shop, customer=ctx['other']),
    ]
    _erase(ctx)
    for model in (Note, Reminder, PreparedMessage):
        assert not model.objects.filter(customer=customer).exists()
    for obj in kept:
        assert type(obj).objects.filter(pk=obj.pk).exists()


def test_items_of_customer_orders_without_customer_are_deleted(
    ctx: dict[str, Any],
) -> None:
    shop, owner, customer = ctx['shop'], ctx['owner'], ctx['customer']
    order = OrderFactory(shop=shop, customer=customer)
    other_order = OrderFactory(shop=shop, customer=ctx['other'])
    gone = [
        NoteFactory(shop=shop, author=owner, customer=None, order=order),
        ReminderFactory(shop=shop, author=owner, customer=None, order=order),
        PreparedMessageFactory(
            shop=shop, customer=None, context_type='order', context_id=order.pk
        ),
        PreparedMessageFactory(
            shop=shop, customer=None, context_type='customer', context_id=customer.pk
        ),
    ]
    kept = [
        NoteFactory(shop=shop, author=owner, customer=None, order=other_order),
        ReminderFactory(shop=shop, author=owner, customer=None, order=None),
        PreparedMessageFactory(
            shop=shop, customer=None, context_type='order', context_id=other_order.pk
        ),
        # Même id de commande dans une autre boutique : jamais touché.
        PreparedMessageFactory(
            customer=None, context_type='order', context_id=order.pk
        ),
    ]
    assert plan_customer_erasure(shop.pk, customer.pk).counts['prepared_messages'] == 2
    _erase(ctx)
    for obj in gone:
        assert not type(obj).objects.filter(pk=obj.pk).exists()
    for obj in kept:
        assert type(obj).objects.filter(pk=obj.pk).exists()


def test_orders_invoices_and_invoiced_quotes_are_kept(ctx: dict[str, Any]) -> None:
    shop, customer = ctx['shop'], ctx['customer']
    order = OrderFactory(shop=shop, customer=customer)
    invoice = InvoiceFactory(shop=shop, customer=customer, issued=True, buyer_name=NAME)
    quote = QuoteFactory(
        shop=shop,
        customer=customer,
        invoiced=True,
        invoice=invoice,
        accepted_name=NAME,
        buyer_name=NAME,
    )
    _erase(ctx)
    order.refresh_from_db()
    assert order.customer_id == customer.pk
    invoice.refresh_from_db()
    assert invoice.buyer_name == NAME
    quote.refresh_from_db()
    assert (quote.accepted_name, quote.buyer_name) == (NAME, NAME)


BUYER = {
    'buyer_name': NAME,
    'buyer_address': '3 rue des Lilas',
    'buyer_city': 'Lyon',
    'buyer_postal_code': '69003',
    'buyer_country': 'FR',
    'buyer_email': EMAIL,
    'buyer_phone': '+33612345678',
    'buyer_siren': '123456789',
}


def test_quotes_not_invoiced_lose_the_buyer_snapshot(ctx: dict[str, Any]) -> None:
    shop, customer = ctx['shop'], ctx['customer']
    presentation = {'contacts': {'email': 'boutique@ex.fr'}, 'siret': '12345678900012'}
    quotes = [
        QuoteFactory(shop=shop, customer=customer, presentation=presentation, **BUYER),
        QuoteFactory(shop=shop, customer=customer, sent=True, **BUYER),
        QuoteFactory(shop=shop, customer=customer, declined=True, **BUYER),
        QuoteFactory(
            shop=shop, customer=customer, accepted=True, accepted_name=NAME, **BUYER
        ),
    ]
    invoiced = QuoteFactory(
        shop=shop,
        customer=customer,
        invoiced=True,
        invoice=InvoiceFactory(shop=shop, customer=customer, issued=True),
        **BUYER,
    )
    other = QuoteFactory(shop=shop, customer=ctx['other'], **BUYER)
    before = {quote.pk: quote.updated_at for quote in quotes}
    _erase(ctx)
    for quote in quotes:
        quote.refresh_from_db()
        assert quote.buyer_name == ERASED_CUSTOMER_NAME
        for name in BUYER.keys() - {'buyer_name'}:
            assert getattr(quote, name) == '', name
        assert quote.accepted_name == ''
        # Un brouillon de devis ouvert avant l'effacement est périmé (409).
        assert quote.updated_at > before[quote.pk]
    # `presentation` ne porte que les coordonnées du vendeur : intacte.
    assert quotes[0].presentation == presentation
    for kept in (invoiced, other):
        kept.refresh_from_db()
        assert {name: getattr(kept, name) for name in BUYER} == BUYER


def test_document_emails_are_deleted(ctx: dict[str, Any]) -> None:
    shop, customer = ctx['shop'], ctx['customer']
    own_invoice = InvoiceFactory(shop=shop, customer=customer, issued=True)
    other_invoice = InvoiceFactory(shop=shop, customer=ctx['other'], issued=True)
    DocumentEmailFactory(shop=shop, document=own_invoice, to_email='compta@ex.fr')
    DocumentEmailFactory(shop=shop, document=other_invoice, to_email=EMAIL.upper())
    kept = DocumentEmailFactory(shop=shop, document=other_invoice, to_email='a@ex.fr')
    elsewhere = DocumentEmailFactory(to_email=EMAIL)
    _erase(ctx)
    assert set(DocumentEmail.objects.values_list('pk', flat=True)) == {
        kept.pk,
        elsewhere.pk,
    }


def test_share_links_are_revoked(ctx: dict[str, Any]) -> None:
    shop, customer = ctx['shop'], ctx['customer']
    own = DocumentShareLinkFactory(
        shop=shop, document=InvoiceFactory(shop=shop, customer=customer, issued=True)
    )
    other = DocumentShareLinkFactory(
        shop=shop,
        document=InvoiceFactory(shop=shop, customer=ctx['other'], issued=True),
    )
    _erase(ctx)
    assert DocumentShareLink.objects.get(pk=own.pk).revoked_at is not None
    assert DocumentShareLink.objects.get(pk=other.pk).revoked_at is None


def test_loyalty_notes_are_emptied(ctx: dict[str, Any]) -> None:
    card = LoyaltyCardFactory(shop=ctx['shop'], customer=ctx['customer'])
    transaction = LoyaltyTransactionFactory(card=card, note=f'Cadeau pour {NAME}')
    _erase(ctx)
    transaction.refresh_from_db()
    assert transaction.note == ''
    assert transaction.card.customer_id == ctx['customer'].pk


def test_drafts_are_deleted_and_quote_names_emptied(ctx: dict[str, Any]) -> None:
    shop, customer = ctx['shop'], ctx['customer']
    draft = InvoiceFactory(shop=shop, customer=customer)
    InvoiceLineFactory(invoice=draft)
    reopened = QuoteFactory(
        shop=shop, customer=customer, invoiced=True, invoice=draft, accepted_name=NAME
    )
    accepted = QuoteFactory(
        shop=shop, customer=customer, accepted=True, accepted_name=NAME
    )
    plan = plan_customer_erasure(shop.pk, customer.pk)
    assert plan.draft_invoice_ids == [draft.pk]
    _erase(ctx)
    assert not Invoice.objects.filter(pk=draft.pk).exists()
    assert not InvoiceLine.objects.filter(invoice_id=draft.pk).exists()
    reopened.refresh_from_db()
    assert reopened.status == Quote.STATUS_ACCEPTED
    assert reopened.accepted_name == ''
    accepted.refresh_from_db()
    assert accepted.accepted_name == ''


def test_zakat_labels_of_customer_orders_are_replaced(ctx: dict[str, Any]) -> None:
    shop, customer = ctx['shop'], ctx['customer']
    order = OrderFactory(shop=shop, customer=customer)
    other_order = OrderFactory(shop=shop, customer=ctx['other'])
    calc = ZakatCalculationFactory(
        shop=shop,
        user=ctx['owner'],
        receivable_items=[
            {
                'id': str(uuid.uuid4()),
                'order_id': str(order.pk),
                'label': NAME,
                'amount': '10.00',
            },
            {
                'id': str(uuid.uuid4()),
                'order_id': str(other_order.pk),
                'label': 'Autre Client',
                'amount': '20.00',
            },
            {
                'id': str(uuid.uuid4()),
                'order_id': None,
                'label': f'Prêt à {NAME}',
                'amount': '30.00',
            },
        ],
    )
    version = calc.version
    _erase(ctx)
    calc.refresh_from_db()
    labels = [item['label'] for item in calc.receivable_items]
    # Une ligne libre saisie à la main n'est rattachée à aucun client : inchangée.
    assert labels == [ERASED_CUSTOMER_NAME, 'Autre Client', f'Prêt à {NAME}']
    assert calc.version == version + 1


def test_audit_rows_lose_the_name(ctx: dict[str, Any]) -> None:
    shop, customer = ctx['shop'], ctx['customer']
    AuditLog.objects.create(
        shop_id=shop.pk,
        action='customer_update',
        model_name='Customer',
        object_id=str(customer.pk),
        object_repr=NAME,
        changes={'name': [NAME, NAME], 'city': ['a', 'b']},
    )
    AuditLog.objects.create(
        shop_id=shop.pk,
        action='invoice_draft_deleted',
        model_name='Invoice',
        object_id=str(uuid.uuid4()),
        object_repr=f'Brouillon {NAME}',
    )
    other = AuditLog.objects.create(
        shop_id=shop.pk,
        action='customer_update',
        model_name='Customer',
        object_id=str(ctx['other'].pk),
        object_repr='Autre Client',
    )
    _erase(ctx)
    assert not AuditLog.objects.filter(object_repr__icontains=NAME).exists()
    assert not AuditLog.objects.filter(changes__icontains=NAME).exists()
    row = AuditLog.objects.get(action='customer_update', object_id=str(customer.pk))
    assert row.object_repr == ERASED_CUSTOMER_NAME
    assert row.changes == {'city': ['a', 'b']}
    assert (
        AuditLog.objects.get(action='invoice_draft_deleted').object_repr == 'Brouillon'
    )
    other.refresh_from_db()
    assert other.object_repr == 'Autre Client'


def test_rerun_has_no_effect(ctx: dict[str, Any]) -> None:
    _erase(ctx)
    before = Customer.objects.get(pk=ctx['customer'].pk)
    plan = _erase(ctx)
    assert plan.already_erased
    after = Customer.objects.get(pk=ctx['customer'].pk)
    assert (after.erased_at, after.updated_at) == (before.erased_at, before.updated_at)


def test_customer_of_another_shop_is_refused(ctx: dict[str, Any]) -> None:
    stranger = CustomerFactory(name='Étranger')
    with pytest.raises(CustomerNotFound):
        erase_customer(ctx['shop'].pk, stranger.pk)
    with pytest.raises(CommandError, match='Aucun client'):
        call_command(
            'erase_customer', str(ctx['shop'].pk), str(stranger.pk), '--execute'
        )
    assert Customer.objects.get(pk=stranger.pk).name == 'Étranger'


def test_command_never_prints_the_name(ctx: dict[str, Any]) -> None:
    shop, customer = ctx['shop'], ctx['customer']
    draft = InvoiceFactory(shop=shop, customer=customer)
    InvoiceFactory(shop=shop, customer=customer, issued=True, number='fact-0042')
    OrderFactory(shop=shop, customer=customer, order_number='2026-042')
    args = (str(shop.pk), str(customer.pk))
    out = StringIO()
    call_command('erase_customer', *args, stdout=out)
    dry = out.getvalue()
    assert 'Simulation' in dry and str(draft.pk) in dry
    assert 'fact-0042' in dry and '2026-042' in dry
    assert Customer.objects.get(pk=customer.pk).erased_at is None
    call_command('erase_customer', *args, '--execute', stdout=out)
    call_command('erase_customer', *args, '--execute', stdout=out)
    text = out.getvalue()
    assert 'effacé.' in text and 'déjà effacé' in text
    assert NAME not in text and EMAIL not in text


def test_logs_carry_no_name(
    ctx: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level('INFO', logger='apps.customers.erasure'):
        _erase(ctx)
    assert str(ctx['customer'].pk) in caplog.text
    assert NAME not in caplog.text and EMAIL not in caplog.text


def test_hard_delete_log_has_no_name(ctx: dict[str, Any]) -> None:
    ctx['other'].delete()
    row = AuditLog.objects.get(action='customer_delete')
    assert row.object_repr == ERASED_CUSTOMER_NAME and row.changes == {}


# ── Nom unique par boutique ───────────────────────────────────────────────────


def _create(ctx: dict[str, Any], name: str) -> Any:
    return ctx['client'].post(reverse('customer-list'), {'name': name}, format='json')


def test_two_erased_customers_in_the_same_shop(ctx: dict[str, Any]) -> None:
    _erase(ctx)
    erase_customer(ctx['shop'].pk, ctx['other'].pk)
    assert Customer.objects.filter(name=ERASED_CUSTOMER_NAME).count() == 2


def test_new_customer_may_take_an_erased_name(ctx: dict[str, Any]) -> None:
    _erase(ctx)
    assert _create(ctx, ERASED_CUSTOMER_NAME).status_code == 201
    assert _create(ctx, NAME).status_code == 201


def test_real_customer_named_like_the_placeholder(ctx: dict[str, Any]) -> None:
    assert _create(ctx, ERASED_CUSTOMER_NAME).status_code == 201
    _erase(ctx)
    real = Customer.objects.get(name=ERASED_CUSTOMER_NAME, erased_at__isnull=True)
    assert real.is_active


def test_two_active_customers_with_the_same_name_are_refused(
    ctx: dict[str, Any],
) -> None:
    response = _create(ctx, NAME.upper())
    assert response.status_code == 400
    assert 'name' in response.data['errors']


# ── API ───────────────────────────────────────────────────────────────────────


def test_erased_customer_is_hidden_from_the_api(ctx: dict[str, Any]) -> None:
    client, customer = ctx['client'], ctx['customer']
    order = OrderFactory(shop=ctx['shop'], customer=customer)
    _erase(ctx)
    for params in ('', '?is_active=false', '?is_active=all', '?search=client'):
        ids = [
            row['id']
            for row in client.get(reverse('customer-list') + params).data['results']
        ]
        assert str(customer.pk) not in ids
    detail = reverse('customer-detail', kwargs={'pk': customer.pk})
    assert client.get(detail).status_code == 404
    assert client.patch(detail, {'is_active': True}, format='json').status_code == 404
    activity = reverse('customer-activity', kwargs={'pk': customer.pk})
    assert client.get(activity).status_code == 404
    data = client.get(reverse('order-detail', kwargs={'pk': order.pk})).data
    assert data['customer_is_erased'] is True
    rows = client.get(reverse('order-list')).data['results']
    assert rows[0]['customer_is_erased'] is True


def test_active_customer_exposes_is_erased_false(ctx: dict[str, Any]) -> None:
    detail = reverse('customer-detail', kwargs={'pk': ctx['other'].pk})
    assert ctx['client'].get(detail).data['is_erased'] is False
