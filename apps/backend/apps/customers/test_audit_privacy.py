"""Le journal d'activité ne garde jamais l'identité d'un client.

Une ligne de journal survit à l'effacement d'un client (droit à l'oubli) et se
consulte dans l'administration : elle ne porte que des ids, des numéros et des
montants. Ce test parcourt les gestes courants et échoue si le nom, le prénom,
l'e-mail ou le téléphone du client apparaît dans une ligne créée.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.invoices.tests import _make_shop
from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.test_utils import attach_subscription

pytestmark = pytest.mark.django_db

IDENTITY = {
    'name': 'Bensouda',
    'first_name': 'Karima',
    'email': 'karima.bensouda@exemple.fr',
    'phone': '+33612345678',
}
LINE = {'description': 'Prestation', 'quantity': '1', 'unit_price_ht': '50.00'}


@pytest.fixture
def ctx() -> SimpleNamespace:
    user, shop, variant, _ = _make_shop('audit-privacy@example.com')
    attach_subscription(shop, SubscriptionPlan.CODE_BOUTIQUE)
    api = APIClient()
    api.force_authenticate(user)
    return SimpleNamespace(shop=shop, variant=variant, api=api)


def _ok(response, expected: int = 200):  # noqa: ANN001, ANN202
    assert response.status_code == expected, getattr(response, 'data', response)
    return response


def _customer_flows(ctx: SimpleNamespace) -> str:
    response = _ok(ctx.api.post(reverse('customer-list'), IDENTITY, format='json'), 201)
    pk = response.data['id']
    _ok(
        ctx.api.patch(
            reverse('customer-detail', args=[pk]), {'city': 'Lyon'}, format='json'
        )
    )
    return pk


def _order_flows(ctx: SimpleNamespace, customer: str) -> None:
    items = [{'variant': str(ctx.variant.pk), 'quantity': 1}]
    response = _ok(
        ctx.api.post(
            reverse('order-list'),
            {'customer': customer, 'items': items},
            format='json',
        ),
        201,
    )
    order = response.data['id']
    _ok(
        ctx.api.post(
            reverse('order-status', args=[order]), {'status': 'shipped'}, format='json'
        )
    )
    _ok(
        ctx.api.post(
            reverse('order-payment', args=[order]),
            {'amount_paid': '5.00'},
            format='json',
        )
    )


def _draft_flows(ctx: SimpleNamespace, customer: str) -> None:
    payload = {'customer': customer, 'lines': [LINE]}
    draft = _ok(
        ctx.api.post(reverse('invoice-draft-create'), payload, format='json'), 201
    ).data
    draft = _ok(
        ctx.api.patch(
            reverse('invoice-draft', args=[draft['id']]),
            {'notes': 'Merci', 'updated_at': draft['updated_at']},
            format='json',
        )
    ).data
    _ok(ctx.api.delete(reverse('invoice-draft', args=[draft['id']])), 204)
    _ok(ctx.api.post(reverse('quote-draft-create'), payload, format='json'), 201)


def _export_flows(ctx: SimpleNamespace, customer: str) -> None:
    response = _ok(ctx.api.get(reverse('customer-activity-export', args=[customer])))
    b''.join(response.streaming_content)
    _ok(
        ctx.api.get(
            reverse('exports-statement', kwargs={'pk': customer, 'output': 'whatsapp'})
        )
    )


def test_normal_flows_never_log_the_customer_identity(ctx: SimpleNamespace) -> None:
    customer = _customer_flows(ctx)
    _order_flows(ctx, customer)
    _draft_flows(ctx, customer)
    _export_flows(ctx, customer)

    logs = list(AuditLog.objects.filter(shop_id=ctx.shop.pk))
    actions = {log.action for log in logs}
    # Les parcours ont bien écrit : sinon le test ne prouverait rien.
    assert {
        'order_created',
        'invoice_draft_deleted',
        'customer_activity_export',
    } <= actions, actions
    for log in logs:
        line = log.object_repr + json.dumps(log.changes, ensure_ascii=False)
        for value in IDENTITY.values():
            assert value not in line, (log.action, line)
