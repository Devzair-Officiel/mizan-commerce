"""Aperçu d'une facture en brouillon (URS-110) : le PDF de l'émission, sans numéro."""

from types import SimpleNamespace
from unittest import mock

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.test_utils import attach_subscription

from . import drafts
from .draft_preview import preview_invoice_pdf
from .models import DocumentSequence, Invoice
from .pdf import build_invoice_pdf
from .test_issue import LINE
from .test_pdf import text_pages
from .tests import _make_shop

LOGO = 'shops/preview/logo.png'


@pytest.fixture
def ctx() -> SimpleNamespace:
    user, shop, _, customer = _make_shop('preview@example.com')
    api = APIClient()
    api.force_authenticate(user)
    draft = drafts.create_draft_invoice(
        shop, {'customer': customer.pk, 'lines': [LINE]}
    )
    return SimpleNamespace(user=user, shop=shop, api=api, draft=draft)


def _preview(api: APIClient, invoice: Invoice):
    return api.get(reverse('invoice-preview', args=[invoice.pk]))


def _brand(shop) -> None:
    shop.logo_object_key = LOGO
    shop.invoice_color_mode = 'custom'
    shop.invoice_color = '#9c4f2c'
    shop.save(update_fields=['logo_object_key', 'invoice_color_mode', 'invoice_color'])


@pytest.mark.django_db
def test_preview_returns_pages_without_number_nor_cache(ctx) -> None:
    response = _preview(ctx.api, ctx.draft)
    assert response.status_code == 200, response.data
    assert response['Cache-Control'] == 'private, no-store'
    assert response.data['page_count'] == 1
    page = response.data['pages'][0]
    assert page['image'].startswith('data:image/webp;base64,')
    assert (page['width'], page['height']) == (1191, 1684)
    assert "Numéro attribué à l'émission" in page['text']
    assert 'Accompagnement' in page['text']
    assert 'APERÇU' in page['text']


@pytest.mark.django_db
def test_preview_consumes_no_number_and_writes_nothing(ctx) -> None:
    before = Invoice.objects.filter(pk=ctx.draft.pk).values().get()
    for _ in range(2):
        assert _preview(ctx.api, ctx.draft).status_code == 200
    assert Invoice.objects.filter(pk=ctx.draft.pk).values().get() == before
    assert not DocumentSequence.objects.filter(shop=ctx.shop).exists()
    # Le premier numéro reste libre pour l'émission.
    issued = drafts.issue_invoice(
        Invoice.objects.get(pk=ctx.draft.pk), ctx.user, acknowledged_warnings=[]
    )
    assert issued.number.endswith('-0001')


@pytest.mark.django_db
def test_preview_is_the_issued_pdf_but_the_number(ctx) -> None:
    preview = text_pages(preview_invoice_pdf(ctx.draft, 'fr'))[0].splitlines()
    issued = drafts.issue_invoice(
        Invoice.objects.get(pk=ctx.draft.pk), ctx.user, acknowledged_warnings=[]
    )
    final = text_pages(build_invoice_pdf(issued))[0].splitlines()
    # Seuls changent le numéro et l'état : « Aperçu » (badge et filigrane).
    assert sorted(set(preview) - set(final)) == [
        'APERÇU',
        "Numéro attribué à l'émission",
    ]
    assert set(final) - set(preview) == {f'N° {issued.number}', 'NON PAYÉE'}
    assert preview.count('APERÇU') == 2


@pytest.mark.django_db
def test_issued_invoice_has_no_preview(ctx) -> None:
    issued = drafts.issue_invoice(ctx.draft, ctx.user, acknowledged_warnings=[])
    response = _preview(ctx.api, issued)
    assert response.status_code == 409
    assert response.data['code'] == 'not_draft'


@pytest.mark.django_db
def test_preview_of_another_shop_draft_is_not_found(ctx) -> None:
    intruder, _, _, _ = _make_shop('preview-intruder@example.com')
    api = APIClient()
    api.force_authenticate(intruder)
    assert _preview(api, ctx.draft).status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize(
    ('plan', 'branded'),
    [(SubscriptionPlan.CODE_SOLO, False), (SubscriptionPlan.CODE_BOUTIQUE, True)],
)
def test_logo_and_color_follow_invoice_branding(ctx, plan, branded) -> None:
    attach_subscription(ctx.shop, plan_code=plan)
    _brand(ctx.shop)
    from .test_settings import logo

    # Relue comme par la vue : la formule en cache sur la boutique est l'ancienne.
    draft = Invoice.objects.select_related('shop').get(pk=ctx.draft.pk)
    with (
        mock.patch('apps.invoices.pdf_blocks.is_storage_configured', return_value=True),
        mock.patch(
            'apps.invoices.pdf_blocks.download_bytes',
            return_value=logo('#ffcc00').read(),
        ) as download,
    ):
        content = preview_invoice_pdf(draft, 'fr')
    assert (b'/Subtype /Image' in content) is branded
    assert download.called is branded
    assert draft.presentation['color'] == ('#9c4f2c' if branded else '')
    assert draft.presentation['logo_object_key'] == (LOGO if branded else '')


@pytest.mark.django_db
def test_onboarding_until_the_first_invoice(ctx) -> None:
    ctx.shop.legal_address = ''
    ctx.shop.vat_number = ''
    ctx.shop.save(update_fields=['legal_address', 'vat_number'])
    url = reverse('invoice-onboarding')
    assert ctx.api.get(url).data == {
        'has_issued': False,
        'missing': ['seller_address', 'vat_number'],
        'branding': False,
    }
    drafts.issue_invoice(
        ctx.draft, ctx.user, acknowledged_warnings=['seller_address', 'vat_number']
    )
    assert ctx.api.get(url).data['has_issued'] is True


@pytest.mark.django_db
def test_onboarding_is_per_shop_and_french_rules_only(ctx) -> None:
    intruder, shop, _, customer = _make_shop('preview-other@example.com')
    issued = drafts.create_draft_invoice(
        shop, {'customer': customer.pk, 'lines': [LINE]}
    )
    drafts.issue_invoice(issued, intruder, acknowledged_warnings=[])
    response = ctx.api.get(reverse('invoice-onboarding'))
    assert response.data['has_issued'] is False
    ctx.shop.country = 'BE'
    ctx.shop.legal_address = ''
    ctx.shop.save(update_fields=['country', 'legal_address'])
    assert ctx.api.get(reverse('invoice-onboarding')).data['missing'] == []
