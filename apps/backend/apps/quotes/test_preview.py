"""Aperçu d'un devis en brouillon (URS-111) : le PDF de l'envoi, sans numéro."""

from types import SimpleNamespace

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.invoices.models import DocumentSequence
from apps.invoices.test_pdf import text_pages
from apps.invoices.tests import _make_shop

from . import services
from .models import Quote
from .pdf import build_quote_pdf
from .preview import preview_quote_pdf
from apps.invoices.test_issue import LINE


@pytest.fixture
def ctx() -> SimpleNamespace:
    user, shop, _, customer = _make_shop('quote-preview@example.com')
    shop.invoice_payment_methods = ['transfer']
    shop.save(update_fields=['invoice_payment_methods'])
    api = APIClient()
    api.force_authenticate(user)
    draft = services.create_draft_quote(
        shop, {'customer': customer.pk, 'lines': [LINE]}
    )
    return SimpleNamespace(user=user, shop=shop, api=api, draft=draft)


def _preview(api: APIClient, quote: Quote):
    return api.get(reverse('quote-preview', args=[quote.pk]))


def _send(ctx: SimpleNamespace) -> Quote:
    return services.send_quote(
        Quote.objects.get(pk=ctx.draft.pk), ctx.user, acknowledged_warnings=[]
    )


@pytest.mark.django_db
def test_preview_writes_nothing_and_shows_no_number(ctx) -> None:
    before = Quote.objects.filter(pk=ctx.draft.pk).values().get()
    response = _preview(ctx.api, ctx.draft)
    assert response.status_code == 200, response.data
    assert response['Cache-Control'] == 'private, no-store'
    assert "Numéro attribué à l'envoi" in response.data['pages'][0]['text']
    assert Quote.objects.filter(pk=ctx.draft.pk).values().get() == before
    assert not DocumentSequence.objects.filter(shop=ctx.shop).exists()
    assert _send(ctx).number.endswith('-0001')


@pytest.mark.django_db
def test_preview_is_the_sent_pdf_but_the_number(ctx) -> None:
    preview = text_pages(preview_quote_pdf(ctx.draft, 'fr'))[0].splitlines()
    sent = _send(ctx)
    final = text_pages(build_quote_pdf(sent))[0].splitlines()
    assert set(preview) - set(final) == {'APERÇU', "Numéro attribué à l'envoi"}
    # Un devis envoyé ne porte pas de badge d'état : seul le numéro s'ajoute.
    assert set(final) - set(preview) == {f'N° {sent.number}'}


@pytest.mark.django_db
def test_sent_quote_has_no_preview_and_shops_are_isolated(ctx) -> None:
    intruder, _, _, _ = _make_shop('quote-preview-intruder@example.com')
    api = APIClient()
    api.force_authenticate(intruder)
    assert _preview(api, ctx.draft).status_code == 404
    response = _preview(ctx.api, _send(ctx))
    assert response.status_code == 409
    assert response.data['code'] == 'not_draft'
