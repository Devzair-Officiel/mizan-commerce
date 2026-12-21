"""Lien de partage d'une facture ou d'un devis (lot 11) : API du commerçant,
formule, boutique, plafond, remise publique du PDF, limites d'appels,
concurrence, purge et absence du jeton dans les logs."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

from django.conf import settings
from django.core.cache import caches
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.json_logging import JsonFormatter
from apps.core.models import AuditLog
from apps.core.testing import race_on_lock
from apps.customers.factories import CustomerFactory
from apps.invoices.factories import InvoiceFactory
from apps.invoices.models import Invoice
from apps.invoices.tests import _make_shop as make_quote_shop
from apps.quotes.factories import QuoteFactory
from apps.quotes.models import Quote
from apps.quotes.test_api import _create as create_quote
from apps.quotes.test_api import _send as send_quote
from apps.shops.models import Shop
from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.test_utils import attach_subscription

from . import document_link
from .factories import DocumentShareLinkFactory
from .models import DocumentShareLink
from .test_document_email import issued_invoice, make_shop
from .throttles import DocumentLinkRateThrottle, PublicDocumentRateThrottle

FRONTEND = 'https://mizan.test'
TOKEN_LENGTH = 43  # secrets.token_urlsafe(32)


def public_url(token: str) -> str:
    return reverse('public-document-pdf', args=[token])


def token_of(url: str) -> str:
    return url.rsplit('/', 1)[1]


@contextmanager
def captured_logs() -> Iterator[list[logging.LogRecord]]:
    """Tous les enregistrements, quel que soit le logger ou le niveau."""
    records: list[logging.LogRecord] = []
    handler = logging.Handler(level=logging.DEBUG)
    handler.emit = records.append  # type: ignore[method-assign]
    root = logging.getLogger()
    level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        yield records
    finally:
        root.removeHandler(handler)
        root.setLevel(level)


@override_settings(FRONTEND_URL=f'{FRONTEND}/')
class DocumentLinkApiCase(TestCase):
    def setUp(self) -> None:
        caches['throttle'].clear()
        self.user, self.shop = make_shop()
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.invoice = issued_invoice(self.shop, buyer_phone='06 12 34 56 78')

    def ref(self, document: object = None, kind: str = 'invoice') -> dict[str, str]:
        document = document or self.invoice
        return {'document_kind': kind, 'document_id': str(document.pk)}

    def create(self, document: object = None, kind: str = 'invoice'):
        url = reverse('document-link-list')
        return self.client.post(url, self.ref(document, kind), format='json')

    def count(self, document: object = None, kind: str = 'invoice'):
        return self.client.get(reverse('document-link-list'), self.ref(document, kind))

    def revoke(self, document: object = None, kind: str = 'invoice'):
        url = reverse('document-link-revoke')
        return self.client.post(url, self.ref(document, kind), format='json')

    def token(self, document: object = None, kind: str = 'invoice') -> str:
        response = self.create(document, kind)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        return token_of(response.json()['url'])


class CreateTest(DocumentLinkApiCase):
    def test_created_once_token_never_stored(self) -> None:
        response = self.create()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        data = response.json()
        self.assertEqual(set(data), {'url', 'expires_at', 'message', 'phone'})
        self.assertTrue(data['url'].startswith(f'{FRONTEND}/d/'))
        token = token_of(data['url'])
        self.assertEqual(len(token), TOKEN_LENGTH)
        link = DocumentShareLink.objects.get()
        self.assertNotEqual(link.token_hash, token)
        self.assertEqual(link.token_hash, document_link.hash_token(token))
        self.assertEqual(link.created_by, self.user)
        self.assertEqual(
            (link.document_kind, link.document_id), ('invoice', self.invoice.pk)
        )
        expected = timezone.now() + timedelta(days=90)
        self.assertLess(abs(link.expires_at - expected), timedelta(minutes=1))

    def test_message_and_phone(self) -> None:
        data = self.create().json()
        self.assertTrue(
            data['message'].startswith('Bonjour Jean Dupont, voici votre facture')
        )
        self.assertIn(self.invoice.number, data['message'])
        self.assertIn(f'({self.shop.name})', data['message'])
        self.assertTrue(data['message'].endswith(data['url']))
        self.assertEqual(data['phone'], '+33612345678')

    def test_message_uses_customer_first_name_and_document_language(self) -> None:
        customer = CustomerFactory(shop=self.shop, first_name='Awa', name='Diop')
        invoice = issued_invoice(
            self.shop, customer=customer, presentation={'language': 'en'}
        )
        message = self.create(invoice).json()['message']
        self.assertTrue(message.startswith('Hello Awa, here is your invoice'))

    def test_quote_message_without_buyer_or_phone(self) -> None:
        quote = QuoteFactory(shop=self.shop, sent=True, buyer_name='', buyer_phone='12')
        data = self.create(quote, 'quote').json()
        self.assertTrue(data['message'].startswith('Bonjour, voici votre devis'))
        self.assertEqual(data['phone'], '')

    def test_each_call_creates_a_new_link(self) -> None:
        first, second = self.create().json()['url'], self.create().json()['url']
        self.assertNotEqual(first, second)
        self.assertEqual(self.count().json(), {'active_count': 2})

    def test_audit_without_token_or_url(self) -> None:
        url = self.create().json()['url']
        audit = AuditLog.objects.get(action='document_link_created')
        self.assertEqual(audit.object_id, str(self.invoice.pk))
        self.assertEqual(audit.changes['document_number'], self.invoice.number)
        stored = f'{audit.object_repr} {audit.changes}'
        self.assertNotIn(token_of(url), stored)
        self.assertNotIn('/d/', stored)

    def test_not_issued(self) -> None:
        documents = (
            (InvoiceFactory(shop=self.shop), 'invoice'),
            (issued_invoice(self.shop, status=Invoice.STATUS_CANCELLED), 'invoice'),
            (InvoiceFactory(shop=self.shop, partial_credit=True), 'invoice'),
            (QuoteFactory(shop=self.shop), 'quote'),
        )
        for document, kind in documents:
            response = self.create(document, kind)
            self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
            self.assertEqual(response.json()['code'], 'not_issued')
        self.assertFalse(DocumentShareLink.objects.exists())

    def test_wrong_kind(self) -> None:
        self.assertEqual(
            self.create(self.invoice, 'quote').status_code, status.HTTP_404_NOT_FOUND
        )
        url = reverse('document-link-list')
        payload = {'document_kind': 'order', 'document_id': str(self.invoice.pk)}
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class TenancyTest(DocumentLinkApiCase):
    """Document d'une autre boutique : la même 404 qu'un identifiant inconnu."""

    def test_create_count_and_revoke(self) -> None:
        _, other = make_shop('other@example.com')
        foreign = issued_invoice(other)
        DocumentShareLinkFactory(shop=other, document=foreign)
        unknown = Invoice(pk=uuid.uuid4())
        for call in (self.create, self.count, self.revoke):
            got, missing = call(foreign), call(unknown)
            self.assertEqual(got.status_code, status.HTTP_404_NOT_FOUND)
            self.assertEqual(
                (got.status_code, got.json()), (missing.status_code, missing.json())
            )
        self.assertEqual(DocumentShareLink.objects.filter(revoked_at=None).count(), 1)
        self.assertEqual(DocumentShareLink.objects.filter(shop=self.shop).count(), 0)


class GatingTest(DocumentLinkApiCase):
    """Découverte : plus de création, facture comme devis ; les liens créés
    avant restent comptés et se désactivent."""

    def setUp(self) -> None:
        super().setUp()
        self.quote = QuoteFactory(shop=self.shop, sent=True)
        for document, kind in ((self.invoice, 'invoice'), (self.quote, 'quote')):
            DocumentShareLinkFactory.create_batch(
                2, shop=self.shop, document=document, document_kind=kind
            )
        attach_subscription(self.shop, plan_code=SubscriptionPlan.CODE_FREE)

    def test_creation_refused(self) -> None:
        for document, kind in ((self.invoice, 'invoice'), (self.quote, 'quote')):
            response = self.create(document, kind)
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(DocumentShareLink.objects.count(), 4)

    def test_count_and_revoke_allowed(self) -> None:
        for document, kind in ((self.invoice, 'invoice'), (self.quote, 'quote')):
            self.assertEqual(self.count(document, kind).json(), {'active_count': 2})
            self.assertEqual(self.revoke(document, kind).json(), {'revoked': 2})
            self.assertEqual(self.count(document, kind).json(), {'active_count': 0})
        self.assertFalse(DocumentShareLink.objects.filter(revoked_at=None).exists())


class LimitTest(DocumentLinkApiCase):
    def test_ten_active_links_then_revocation_frees_them(self) -> None:
        DocumentShareLinkFactory.create_batch(10, shop=self.shop, document=self.invoice)
        # Expirés ou désactivés : ne comptent pas.
        DocumentShareLinkFactory(
            shop=self.shop,
            document=self.invoice,
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        DocumentShareLinkFactory(
            shop=self.shop, document=self.invoice, revoked_at=timezone.now()
        )
        response = self.create()
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.json()['code'], 'share_link_limit')
        self.assertEqual(self.count().json(), {'active_count': 10})

        self.assertEqual(self.revoke().json(), {'revoked': 10})
        self.assertEqual(self.count().json(), {'active_count': 0})
        self.assertEqual(self.create().status_code, status.HTTP_201_CREATED)
        audit = AuditLog.objects.get(action='document_link_revoked')
        self.assertEqual(audit.changes['revoked'], 10)

    def test_limit_is_per_document(self) -> None:
        DocumentShareLinkFactory.create_batch(10, shop=self.shop, document=self.invoice)
        other = issued_invoice(self.shop)
        self.assertEqual(self.create(other).status_code, status.HTTP_201_CREATED)

    def test_revoke_without_active_link(self) -> None:
        self.assertEqual(self.revoke().json(), {'revoked': 0})
        revoked = AuditLog.objects.filter(action='document_link_revoked')
        self.assertFalse(revoked.exists())


class PublicPdfTest(DocumentLinkApiCase):
    def setUp(self) -> None:
        super().setUp()
        self.public = APIClient()

    def assert_same_404(self, token: str, reference) -> None:
        response = self.public.get(public_url(token))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.content, reference.content)
        self.assertEqual(response['Cache-Control'], 'private, no-store')

    def test_serves_the_downloaded_pdf(self) -> None:
        response = self.public.get(public_url(self.token()))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        download = self.client.get(reverse('invoice-pdf', args=[self.invoice.pk]))
        self.assertEqual(response.content, download.content)
        self.assertEqual(
            response['Content-Disposition'], download['Content-Disposition']
        )
        self.assertEqual(
            response['Content-Disposition'],
            f'inline; filename="facture-{self.invoice.number}.pdf"',
        )
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        self.assertEqual(response['X-Robots-Tag'], 'noindex, nofollow')
        self.assertEqual(response['Referrer-Policy'], 'no-referrer')
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        self.assertNotIn('Set-Cookie', response)
        self.assertNotIn('Access-Control-Allow-Origin', response)

    def test_quote(self) -> None:
        # Devis envoyé par l'API (la factory ne fige pas l'instantané du PDF),
        # dans une boutique aux mentions complètes.
        user, shop, _, customer = make_quote_shop('quotes-link@example.com')
        shop.invoice_payment_methods = ['transfer']
        shop.save(update_fields=['invoice_payment_methods'])
        ctx = SimpleNamespace(api=APIClient(), customer=customer)
        ctx.api.force_authenticate(user)
        draft = create_quote(ctx)
        self.assertEqual(send_quote(ctx, draft['id']).status_code, status.HTTP_200_OK)
        self.client = ctx.api
        quote = Quote.objects.get(pk=draft['id'])
        response = self.public.get(public_url(self.token(quote, 'quote')))
        download = self.client.get(reverse('quote-pdf', args=[quote.pk]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.content, download.content)
        self.assertEqual(
            response['Content-Disposition'], download['Content-Disposition']
        )

    def test_head_and_other_methods(self) -> None:
        url = public_url(self.token())
        head = self.public.head(url)
        self.assertEqual(head.status_code, status.HTTP_200_OK)
        self.assertEqual(head['Content-Type'], 'application/pdf')
        for method in (self.public.post, self.public.put, self.public.delete):
            self.assertEqual(
                method(url).status_code, status.HTTP_405_METHOD_NOT_ALLOWED
            )
        self.assertEqual(
            self.public.options(url).status_code, status.HTTP_405_METHOD_NOT_ALLOWED
        )

    def test_session_is_ignored(self) -> None:
        """Sans authentification : un membre connecté n'ouvre rien de plus."""
        unknown = self.public.get(public_url('x' * TOKEN_LENGTH))
        self.public = self.client  # authentifié (`setUp`)
        self.assert_same_404('y' * TOKEN_LENGTH, unknown)

    def test_every_impossibility_gives_the_same_404(self) -> None:
        reference = self.public.get(public_url('inconnu' * 6))
        self.assertEqual(reference.status_code, status.HTTP_404_NOT_FOUND)

        expired = DocumentShareLinkFactory(
            shop=self.shop, document=self.invoice, token='expire' * 7
        )
        expired.expires_at = timezone.now() - timedelta(seconds=1)
        expired.save()
        self.assert_same_404('expire' * 7, reference)

        revoked = self.token()
        self.revoke()
        self.assert_same_404(revoked, reference)

        cancelled = self.token()
        Invoice.objects.filter(pk=self.invoice.pk).update(
            status=Invoice.STATUS_CANCELLED
        )
        self.assert_same_404(cancelled, reference)

        quote = QuoteFactory(shop=self.shop, sent=True)
        deleted = self.token(quote, 'quote')
        quote.delete()
        self.assert_same_404(deleted, reference)

    def test_token_is_the_only_key(self) -> None:
        """Le document est lu dans la boutique du lien : celui d'une autre, non."""
        _, other = make_shop('other@example.com')
        foreign = issued_invoice(other)
        DocumentShareLinkFactory(shop=self.shop, document=foreign, token='forge' * 9)
        reference = self.public.get(public_url('inconnu' * 6))
        self.assert_same_404('forge' * 9, reference)

    def test_nothing_recorded_on_opening(self) -> None:
        token = self.token()
        link = DocumentShareLink.objects.values().get()
        audits = AuditLog.objects.count()
        self.public.get(public_url(token))
        self.assertEqual(DocumentShareLink.objects.values().get(), link)
        self.assertEqual(AuditLog.objects.count(), audits)


class LogsTest(DocumentLinkApiCase):
    """Ni le jeton ni l'adresse du lien dans un log, en production (format JSON) :
    création, remise et échec. Django journalise le chemin d'une 404 :
    `core.redaction` le masque."""

    def assert_no_token(self, records: list[logging.LogRecord], token: str) -> None:
        formatter = JsonFormatter()
        for record in records:
            self.assertNotIn(token, formatter.format(record))
            if record.name.startswith('apps.'):
                self.assertNotIn(token, record.getMessage())

    def test_creation_delivery_and_failure(self) -> None:
        with captured_logs() as records:
            token = self.token()
            self.assertEqual(APIClient().get(public_url(token)).status_code, 200)
            self.revoke()
            self.assertEqual(APIClient().get(public_url(token)).status_code, 404)
        self.assertTrue(any(r.name == 'django.request' for r in records))
        self.assert_no_token(records, token)

    def test_render_error(self) -> None:
        token = self.token()
        client = APIClient(raise_request_exception=False)
        with (
            captured_logs() as records,
            mock.patch.object(
                document_link, 'render_attachment', side_effect=ValueError
            ),
        ):
            self.assertEqual(client.get(public_url(token)).status_code, 500)
        self.assertTrue(records)
        self.assert_no_token(records, token)


class RateLimitTest(DocumentLinkApiCase):
    def test_rates_come_from_settings(self) -> None:
        rates = settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']
        self.assertEqual(DocumentLinkRateThrottle().rate, rates['document_link'])
        self.assertEqual(PublicDocumentRateThrottle().rate, rates['public_document'])

    @mock.patch.object(
        DocumentLinkRateThrottle, 'THROTTLE_RATES', {'document_link': '3/minute'}
    )
    def test_creation_limited_per_user_reads_are_not(self) -> None:
        for _ in range(3):
            self.assertEqual(self.create().status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.create().status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(self.count().status_code, status.HTTP_200_OK)
        self.assertEqual(self.revoke().status_code, status.HTTP_200_OK)

    @mock.patch.object(
        PublicDocumentRateThrottle, 'THROTTLE_RATES', {'public_document': '2/minute'}
    )
    def test_opening_limited_per_address(self) -> None:
        token = self.token()
        public = APIClient()
        for _ in range(2):
            response = public.get(public_url(token), REMOTE_ADDR='203.0.113.7')
            self.assertEqual(response.status_code, status.HTTP_200_OK)
        refused = public.get(public_url(token), REMOTE_ADDR='203.0.113.7')
        self.assertEqual(refused.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        other = public.get(public_url(token), REMOTE_ADDR='203.0.113.8')
        self.assertEqual(other.status_code, status.HTTP_200_OK)

    @mock.patch.object(
        PublicDocumentRateThrottle, 'THROTTLE_RATES', {'public_document': '1/minute'}
    )
    def test_forwarded_address_counts(self) -> None:
        """Derrière le proxy Next.js : la dernière entrée de X-Forwarded-For."""
        url, public = public_url('inconnu' * 6), APIClient()
        first = public.get(url, HTTP_X_FORWARDED_FOR='198.51.100.1')
        self.assertEqual(first.status_code, status.HTTP_404_NOT_FOUND)
        second = public.get(url, HTTP_X_FORWARDED_FOR='198.51.100.2')
        self.assertEqual(second.status_code, status.HTTP_404_NOT_FOUND)
        again = public.get(url, HTTP_X_FORWARDED_FOR='198.51.100.1')
        self.assertEqual(again.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


class PurgeTest(TestCase):
    def test_removes_links_stale_for_30_days(self) -> None:
        now = timezone.now()
        _, shop = make_shop()
        invoice = issued_invoice(shop)
        rows = {
            'active': {},
            'expired_recently': {'expires_at': now - timedelta(days=29)},
            'expired_long_ago': {'expires_at': now - timedelta(days=31)},
            'revoked_recently': {'revoked_at': now - timedelta(days=29)},
            'revoked_long_ago': {'revoked_at': now - timedelta(days=31)},
        }
        links = {
            name: DocumentShareLinkFactory(shop=shop, document=invoice, **fields)
            for name, fields in rows.items()
        }
        self.assertEqual(document_link.purge(now), 2)
        kept = set(DocumentShareLink.objects.values_list('pk', flat=True))
        expected = {
            links[name].pk
            for name in ('active', 'expired_recently', 'revoked_recently')
        }
        self.assertEqual(kept, expected)

    def test_task_is_scheduled_daily(self) -> None:
        tasks = {entry['task'] for entry in settings.CELERY_BEAT_SCHEDULE.values()}
        self.assertIn('apps.comms.tasks.purge_document_links', tasks)


class RevokeConcurrencyTest(TransactionTestCase):
    """Deux désactivations simultanées : aucune erreur, chaque lien compté une fois."""

    serialized_rollback = True

    def test_each_link_counted_once(self) -> None:
        user, shop = make_shop()
        invoice = issued_invoice(shop)
        DocumentShareLinkFactory.create_batch(3, shop=shop, document=invoice)
        shop = Shop.objects.get(pk=shop.pk)

        def revoke() -> int:
            return document_link.revoke_links(shop, user, 'invoice', invoice.pk)

        results = race_on_lock((document_link, '_audit'), revoke, revoke)
        self.assertEqual((results['save'], results['issue']), (3, 0))
        self.assertEqual(DocumentShareLink.objects.filter(revoked_at=None).count(), 0)
        self.assertEqual(
            AuditLog.objects.filter(action='document_link_revoked').count(), 1
        )
