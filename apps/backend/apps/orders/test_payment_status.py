"""Le statut de paiement suit le total : lignes, remise, livraison et règlement."""

from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.test import TransactionTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core.testing import race_on_lock

from . import services
from .errors import OrderTotalError
from .models import Order, OrderItem
from .tests import setup


def _ctx(email: str, *, paid: str = '0', qty: int = 2) -> SimpleNamespace:
    """Commande de `qty` articles à 20,00, `paid` déjà réglés."""
    user, shop, _product, variant, _customer = setup(email)
    order = services.create_order(shop, user)
    item = services.add_item(order, variant, qty)
    services.update_payment(order, Decimal(paid), user=user)
    api = APIClient()
    api.force_authenticate(user)
    return SimpleNamespace(
        user=user, shop=shop, variant=variant, order=order, item=item, api=api
    )


@pytest.fixture
def ctx() -> SimpleNamespace:
    return _ctx('pay-status@example.com')


def _state(order: Order) -> tuple[str, Decimal, Decimal]:
    fresh = Order.objects.get(pk=order.pk)
    return fresh.payment_status, fresh.amount_paid, fresh.total_amount


def _patch(ctx: SimpleNamespace, **data: str):
    url = reverse('order-detail', args=[ctx.order.pk])
    return ctx.api.patch(url, data, format='json')


# Lignes


@pytest.mark.django_db
def test_adding_an_item_reopens_a_paid_order(ctx) -> None:
    services.update_payment(ctx.order, Decimal('40'))
    services.add_item(ctx.order, ctx.variant, 1)
    assert _state(ctx.order) == ('partial', Decimal('40'), Decimal('60'))
    assert services.build_orders_summary(ctx.shop)['due']['count'] == 1


@pytest.mark.django_db
def test_quantity_change_follows_both_ways(ctx) -> None:
    services.update_payment(ctx.order, Decimal('40'))
    services.update_item_quantity(ctx.order, ctx.item, 3)
    assert _state(ctx.order)[0] == 'partial'
    services.update_item_quantity(ctx.order, ctx.item, 2)
    assert _state(ctx.order)[0] == 'paid'


@pytest.mark.django_db
def test_removing_an_item_settles_a_deposit(ctx) -> None:
    extra = services.add_item(ctx.order, ctx.variant, 1)
    services.update_payment(ctx.order, Decimal('40'))
    assert _state(ctx.order)[0] == 'partial'
    services.remove_item(ctx.order, extra)
    assert _state(ctx.order) == ('paid', Decimal('40'), Decimal('40'))


@pytest.mark.django_db
def test_total_below_the_amount_paid_keeps_the_payment(ctx) -> None:
    services.update_payment(ctx.order, Decimal('40'))
    services.update_item_quantity(ctx.order, ctx.item, 1)
    assert _state(ctx.order) == ('paid', Decimal('40'), Decimal('20'))


@pytest.mark.django_db
def test_unpaid_order_stays_unpaid(ctx) -> None:
    services.add_item(ctx.order, ctx.variant, 1)
    assert _state(ctx.order)[0] == 'unpaid'


# Total nul : avec ou sans ligne


@pytest.mark.django_db
@pytest.mark.parametrize('paid', ['0', '40'])
def test_order_without_items_is_unpaid(ctx, paid: str) -> None:
    services.update_payment(ctx.order, Decimal(paid))
    services.remove_item(ctx.order, ctx.item)
    assert _state(ctx.order) == ('unpaid', Decimal(paid), Decimal('0'))
    services.update_payment(ctx.order, Decimal(paid))
    assert _state(ctx.order)[0] == 'unpaid'


@pytest.mark.django_db
def test_order_with_items_and_no_total_is_paid(ctx) -> None:
    assert _patch(ctx, discount_amount='40').status_code == 200
    assert _state(ctx.order) == ('paid', Decimal('0'), Decimal('0'))
    services.update_payment(ctx.order, Decimal('0'))
    assert _state(ctx.order)[0] == 'paid'


# Remise et livraison


@pytest.mark.django_db
def test_discount_and_shipping_change_the_status(ctx) -> None:
    services.update_payment(ctx.order, Decimal('30'))
    assert _patch(ctx, discount_amount='10').data['payment_status'] == 'paid'
    response = _patch(ctx, shipping_amount='5')
    assert response.data['payment_status'] == 'partial'
    assert _state(ctx.order) == ('partial', Decimal('30'), Decimal('35'))


@pytest.mark.django_db
@pytest.mark.parametrize(
    'data',
    [
        {'discount_amount': '-1'},
        {'shipping_amount': '-1'},
        {'discount_amount': '40.01'},
    ],
)
def test_invalid_amounts_are_refused(ctx, data: dict[str, str]) -> None:
    assert _patch(ctx, **data).status_code == 400
    ctx.order.refresh_from_db()
    assert (ctx.order.discount_amount, ctx.order.shipping_amount) == (0, 0)
    assert ctx.order.total_amount == Decimal('40')


@pytest.mark.django_db
def test_reduction_below_the_discount_is_refused(ctx) -> None:
    extra = services.add_item(ctx.order, ctx.variant, 1)
    assert _patch(ctx, discount_amount='50').status_code == 200
    with pytest.raises(OrderTotalError):
        services.update_item_quantity(ctx.order, ctx.item, 1)
    url = reverse('order-item-detail', args=[ctx.order.pk, extra.pk])
    assert ctx.api.delete(url).status_code == 400
    assert OrderItem.objects.filter(order=ctx.order).count() == 2
    assert _state(ctx.order)[2] == Decimal('10')


@pytest.mark.django_db
@pytest.mark.parametrize(
    'discount,expected', [('40', 201), ('40.01', 400), ('-1', 400)]
)
def test_creation_checks_the_discount(ctx, discount: str, expected: int) -> None:
    # Deux lignes : la remise dépasse la première, seul le total final compte.
    line = {'variant': str(ctx.variant.pk), 'quantity': 1}
    before = Order.objects.count()
    response = ctx.api.post(
        reverse('order-list'),
        {'items': [line, line], 'discount_amount': discount},
        format='json',
    )
    assert response.status_code == expected
    assert Order.objects.count() == before + (expected == 201)


@pytest.mark.django_db
def test_cancelled_order_cannot_change(ctx) -> None:
    services.update_payment(ctx.order, Decimal('40'))
    services.transition_status(ctx.order, 'cancelled', ctx.user)
    before = _state(ctx.order)
    assert _patch(ctx, discount_amount='5').status_code == 400
    with pytest.raises(ValueError):
        services.add_item(ctx.order, ctx.variant, 1)
    assert _state(ctx.order) == before


@pytest.mark.django_db
def test_another_shop_cannot_change_the_order(ctx) -> None:
    other = _ctx('pay-status-other@example.com')
    url = reverse('order-detail', args=[ctx.order.pk])
    response = other.api.patch(url, {'discount_amount': '5'}, format='json')
    assert response.status_code == 404
    assert _state(ctx.order)[2] == Decimal('40')


class ConcurrentTotalAndPaymentTest(TransactionTestCase):
    """Total et règlement modifiés au même moment : le second attend le premier."""

    serialized_rollback = True

    def _pay(self, ctx: SimpleNamespace) -> Order:
        # Objet lu avant la course : son total est périmé.
        return services.update_payment(ctx.order, Decimal('40'), user=ctx.user)

    def test_item_added_during_a_payment(self) -> None:
        ctx = _ctx('race-pay-item@example.com')
        results = race_on_lock(
            (services, 'log_action'),
            lambda: self._pay(ctx),
            lambda: services.add_item(ctx.order, ctx.variant, 1),
        )
        assert isinstance(results['issue'], OrderItem), results
        assert _state(ctx.order) == ('partial', Decimal('40'), Decimal('60'))

    def test_payment_during_an_item_addition(self) -> None:
        ctx = _ctx('race-item-pay@example.com')
        results = race_on_lock(
            (services, '_sync_invoice'),
            lambda: services.add_item(ctx.order, ctx.variant, 1),
            lambda: self._pay(ctx),
        )
        assert isinstance(results['issue'], Order), results
        assert _state(ctx.order) == ('partial', Decimal('40'), Decimal('60'))

    def test_discount_does_not_overwrite_a_payment(self) -> None:
        ctx = _ctx('race-pay-discount@example.com')
        stale = Order.objects.get(pk=ctx.order.pk)
        results = race_on_lock(
            (services, 'log_action'),
            lambda: self._pay(ctx),
            lambda: services.update_order_details(
                stale, {'discount_amount': Decimal('5')}
            ),
        )
        assert isinstance(results['issue'], Order), results
        assert _state(ctx.order) == ('paid', Decimal('40'), Decimal('35'))
