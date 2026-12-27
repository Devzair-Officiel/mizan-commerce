"""Facture liée : son statut suit son propre net dû, pas celui de la commande."""

import logging
from decimal import Decimal
from types import SimpleNamespace

import pytest

from apps.orders import services as order_services
from apps.orders.models import Order

from . import credit_notes, services
from .models import Invoice
from .test_credit_notes import _rows
from .tests import _make_shop


def _ctx(price: str, qty: int, *, vat: str = '20', **amounts: str) -> SimpleNamespace:
    user, shop, variant, customer = _make_shop('order-sync@example.com')
    order = order_services.create_order(
        shop,
        user,
        customer=customer,
        discount=Decimal(amounts.get('discount', '0')),
    )
    order_services.add_item(order, variant, qty, unit_price=Decimal(price))
    order_services.update_payment(order, Decimal(amounts.get('paid', '0')))
    invoice = services.issue_invoice_from_order(
        shop=shop, order=order, tax_rate=Decimal(vat)
    )
    return SimpleNamespace(
        user=user, shop=shop, variant=variant, order=order, invoice=invoice
    )


def _credit(ctx: SimpleNamespace, quantity: str) -> Invoice:
    return credit_notes.issue_credit_note(
        ctx.shop,
        Invoice.objects.get(pk=ctx.invoice.pk),
        _rows(ctx.invoice, quantity),
        'Retour',
        None,
        acknowledged_warnings=[],
    )


def _pay(ctx: SimpleNamespace, amount: str) -> Invoice:
    order_services.update_payment(ctx.order, Decimal(amount), user=ctx.user)
    return _fresh(ctx)


def _fresh(ctx: SimpleNamespace) -> Invoice:
    return Invoice.objects.get(pk=ctx.invoice.pk)


def _frozen(invoice: Invoice) -> tuple:
    lines = invoice.lines.order_by('position')
    return (
        invoice.subtotal_ht,
        invoice.discount_amount,
        invoice.shipping_amount,
        invoice.tax_amount,
        invoice.total_ttc,
        list(lines.values_list('description', 'quantity', 'line_subtotal_ht')),
    )


@pytest.mark.django_db
@pytest.mark.parametrize('vat', ['0', '20'])
def test_item_added_after_issue_leaves_the_invoice_paid(vat: str) -> None:
    ctx = _ctx('10', 2, vat=vat)
    paid = _pay(ctx, '20')
    assert paid.status == 'paid'
    frozen = _frozen(paid)
    order_services.add_item(ctx.order, ctx.variant, 1)
    assert Order.objects.get(pk=ctx.order.pk).payment_status == 'partial'
    invoice = _fresh(ctx)
    assert (invoice.status, invoice.paid_at) == ('paid', paid.paid_at)
    assert _frozen(invoice) == frozen


@pytest.mark.django_db
@pytest.mark.parametrize('vat', ['0', '20'])
def test_order_reduced_to_the_deposit_does_not_settle_the_invoice(vat: str) -> None:
    """La facture garde ses 20,00 facturés : 10,00 reçus ne la couvrent pas."""
    ctx = _ctx('10', 2, vat=vat, paid='10')
    frozen = _frozen(ctx.invoice)
    item = ctx.order.items.get()
    order_services.update_item_quantity(ctx.order, item, 1)
    assert Order.objects.get(pk=ctx.order.pk).payment_status == 'paid'
    invoice = _fresh(ctx)
    assert (invoice.status, invoice.amount_paid) == ('issued', Decimal('10'))
    assert _frozen(invoice) == frozen


@pytest.mark.django_db
@pytest.mark.parametrize('vat', ['0', '20'])
def test_credit_note_settles_the_invoice_of_an_order_reduced_to_its_deposit(
    vat: str,
) -> None:
    """20,00 facturés, 10,00 reçus, commande ramenée à 10,00 : l'avoir de l'article
    retiré solde la facture aussitôt, sans autre geste sur la commande."""
    ctx = _ctx('10', 2, vat=vat, paid='10')
    frozen = _frozen(ctx.invoice)
    order_services.update_item_quantity(ctx.order, ctx.order.items.get(), 1)
    assert _fresh(ctx).status == 'issued'
    _credit(ctx, '1')
    invoice = _fresh(ctx)
    assert (invoice.status, invoice.amount_paid) == ('paid', Decimal('10'))
    assert invoice.paid_at is not None
    assert _frozen(invoice) == frozen


@pytest.mark.django_db
def test_credit_note_that_does_not_cover_the_rest_leaves_the_invoice_issued() -> None:
    ctx = _ctx('10', 3, vat='0', paid='10')
    _credit(ctx, '1')
    invoice = _fresh(ctx)
    assert (invoice.status, invoice.amount_paid) == ('issued', Decimal('10'))
    assert invoice.paid_at is None


@pytest.mark.django_db
def test_credit_note_caps_the_amount_received_on_a_paid_invoice() -> None:
    """Trop-perçu (D2) : « Reçu » plafonné au net dû, la commande garde l'encaissé."""
    ctx = _ctx('10', 2, vat='0', paid='20')
    before = Order.objects.filter(pk=ctx.order.pk).values().get()
    frozen, paid_at = _frozen(ctx.invoice), _fresh(ctx).paid_at
    _credit(ctx, '1')
    invoice = _fresh(ctx)
    assert (invoice.status, invoice.amount_paid) == ('paid', Decimal('10'))
    assert invoice.paid_at == paid_at
    assert _frozen(invoice) == frozen
    assert Order.objects.filter(pk=ctx.order.pk).values().get() == before


@pytest.mark.django_db
def test_second_credit_note_on_a_cancelled_order_changes_nothing_else(caplog) -> None:
    ctx = _ctx('10', 3, vat='0', paid='30')
    _credit(ctx, '1')
    order_services.transition_status(ctx.order, 'cancelled', ctx.user)
    before = _fresh(ctx)
    caplog.clear()  # L'annulation a déjà journalisé le cas.
    with caplog.at_level(logging.WARNING, logger='apps.invoices.order_sync'):
        _credit(ctx, '1')
    invoice = _fresh(ctx)
    assert invoice.credited_total == Decimal('20')
    assert (invoice.status, invoice.amount_paid, invoice.paid_at) == (
        before.status,
        before.amount_paid,
        before.paid_at,
    )
    assert len(caplog.records) == 1


@pytest.mark.django_db
def test_invoice_cancelled_with_its_order_is_not_credited() -> None:
    ctx = _ctx('10', 2)
    order_services.transition_status(ctx.order, 'cancelled', ctx.user)
    with pytest.raises(credit_notes.CreditNoteError) as raised:
        _credit(ctx, '1')
    assert raised.value.code == 'invoice_cancelled'


@pytest.mark.django_db
def test_credit_note_after_the_order_is_deleted_keeps_the_payment() -> None:
    ctx = _ctx('10', 2, vat='0', paid='20')
    ctx.order.items.all().delete()
    Order.objects.get(pk=ctx.order.pk).delete()
    _credit(ctx, '1')
    invoice = _fresh(ctx)
    assert invoice.order_id is None
    assert (invoice.status, invoice.amount_paid) == ('paid', Decimal('20'))


@pytest.mark.django_db
def test_invoice_issued_after_an_addition_is_not_paid() -> None:
    ctx = _ctx('10', 3, paid='20')
    assert (ctx.invoice.status, ctx.invoice.amount_paid) == ('issued', Decimal('20'))
    assert ctx.invoice.paid_at is None
    assert _pay(ctx, '30').status == 'paid'


@pytest.mark.django_db
def test_overpaid_order_yields_a_capped_invoice() -> None:
    ctx = _ctx('10', 2, paid='50')
    assert (ctx.invoice.status, ctx.invoice.amount_paid) == ('paid', Decimal('24'))


@pytest.mark.django_db
@pytest.mark.parametrize(
    'price,credited_ttc,short,enough',
    [
        # Base 9,99, TTC 11,99, avoir 4,00 : 9,99 × 7,99 / 11,99 = 6,657… → 6,66.
        # Un centime toléré (avoir) : 6,65 suffit, 6,64 non.
        ('3.33', '4.00', '6.64', '6.65'),
        # Base 9,06, TTC 10,87, avoir 3,62 : 9,06 × 7,25 / 10,87 = 6,0427… → 6,04 :
        ('3.02', '3.62', '6.02', '6.03'),
    ],
)
def test_partial_credit_note_is_rounded_to_the_cent(
    price: str, credited_ttc: str, short: str, enough: str
) -> None:
    ctx = _ctx(price, 3)
    assert _credit(ctx, '1').total_ttc == Decimal(credited_ttc)
    assert _pay(ctx, short).status == 'issued'
    assert _pay(ctx, enough).status == 'paid'


@pytest.mark.django_db
def test_customer_paying_the_kept_item_settles_a_credited_invoice() -> None:
    """Base 6,03, TTC 7,24, avoir 4,82 : 6,03 × 2,42 / 7,24 = 2,0155… → 2,02,
    un centime de plus que l'article gardé (2,01)."""
    ctx = _ctx('2.01', 3)
    assert _credit(ctx, '2').total_ttc == Decimal('4.82')
    assert _pay(ctx, '2.00').status == 'issued'
    paid = _pay(ctx, '2.01')
    assert (paid.status, paid.amount_paid) == ('paid', Decimal('2.01'))
    assert paid.paid_at is not None


@pytest.mark.django_db
@pytest.mark.parametrize('vat', ['0', '20'])
def test_no_tolerance_without_a_credit_note(vat: str) -> None:
    ctx = _ctx('2.01', 3, vat=vat)
    assert _pay(ctx, '6.02').status == 'issued'
    assert _pay(ctx, '6.03').status == 'paid'


@pytest.mark.django_db
def test_tolerance_never_settles_an_invoice_without_payment() -> None:
    """Il reste 0,01 dû après l'avoir : rien de réglé, la facture reste émise."""
    ctx = _ctx('0.01', 2, vat='0')
    _credit(ctx, '1')
    assert _pay(ctx, '0').status == 'issued'
    assert _pay(ctx, '0.01').status == 'paid'


@pytest.mark.django_db
def test_free_invoice_is_paid_without_dividing_by_zero() -> None:
    ctx = _ctx('10', 2, discount='20')
    assert ctx.invoice.total_ttc == 0
    assert (ctx.invoice.status, ctx.invoice.amount_paid) == ('paid', 0)
    assert _pay(ctx, '0').status == 'paid'


@pytest.mark.django_db
def test_fully_credited_invoice_ignores_order_changes() -> None:
    ctx = _ctx('10', 2)
    _credit(ctx, '2')
    order_services.add_item(ctx.order, ctx.variant, 1)
    _pay(ctx, '30')
    invoice = _fresh(ctx)
    assert (invoice.status, invoice.amount_paid, invoice.paid_at) == ('issued', 0, None)


@pytest.mark.django_db
def test_cancelled_invoice_ignores_a_reactivated_order() -> None:
    ctx = _ctx('10', 2)
    order_services.transition_status(ctx.order, 'cancelled', ctx.user)
    order_services.transition_status(ctx.order, 'to_prepare', ctx.user)
    order_services.add_item(ctx.order, ctx.variant, 1)
    assert _pay(ctx, '30').status == 'cancelled'
