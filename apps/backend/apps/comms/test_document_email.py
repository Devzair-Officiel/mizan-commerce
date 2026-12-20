"""Envoi d'une facture ou d'un devis par e-mail (lot 10) : API, formule, états,
quotas, idempotence, validation des en-têtes, limite d'appels, concurrence."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.core.cache import caches
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.testing import race_on_lock
from apps.invoices.factories import InvoiceFactory
from apps.invoices.models import Invoice
from apps.quotes.factories import QuoteFactory
from apps.shops.factories import ShopFactory
from apps.shops.models import Shop, ShopMember
from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.test_utils import attach_subscription

from . import document_email
from .document_email_views import DocumentEmailListCreateView
from .factories import DocumentEmailFactory
from .models import DocumentEmail
from .throttles import DocumentEmailRateThrottle

SOLO = SubscriptionPlan.CODE_SOLO
BOUTIQUE = SubscriptionPlan.CODE_BOUTIQUE
DELAY = 'apps.comms.tasks.send_document_email.delay'


def make_shop(
    email: str = 'owner@example.com', *, plan: str | None = SOLO, age_days: int = 30
) -> tuple[User, Shop]:
    """Boutique en formule `plan` (aucune : Découverte), créée il y a `age_days`."""
    user = User.objects.create_user(email=email, password='Pass123!Strong')
    shop = ShopFactory(name=f'Boutique {email}', currency='EUR')
    Shop.objects.filter(pk=shop.pk).update(
        created_at=timezone.now() - timedelta(days=age_days)
    )
    shop.refresh_from_db()
    ShopMember.objects.create(shop=shop, user=user, role='owner')
    if plan is not None:
        attach_subscription(shop, plan_code=plan)
    return user, shop


def issued_invoice(shop: Shop, **kwargs: object) -> Invoice:
    return InvoiceFactory(
        shop=shop,
        issued=True,
        seller_name=shop.name,
        buyer_name='Jean Dupont',
        buyer_email='client@example.com',
        **kwargs,
    )


class DocumentEmailApiCase(TestCase):
    def setUp(self) -> None:
        caches['throttle'].clear()
        self.user, self.shop = make_shop()
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.invoice = issued_invoice(self.shop)

    def ref(self, document: object = None, kind: str = 'invoice') -> dict[str, str]:
        document = document or self.invoice
        return {'document_kind': kind, 'document_id': str(document.pk)}

    def prepare(self, document: object = None, kind: str = 'invoice'):
        url = reverse('document-email-prepare')
        return self.client.get(url, self.ref(document, kind))

    def history(self, document: object = None, kind: str = 'invoice'):
        return self.client.get(reverse('document-email-list'), self.ref(document, kind))

    def payload(self, document: object = None, kind: str = 'invoice', **extra):
        return {
            **self.ref(document, kind),
            'to': 'client@example.com',
            'subject': 'Facture',
            'message': 'Bonjour,\nCi-joint votre facture.',
            'copy_to_self': False,
            **extra,
        }

    def send(self, payload: dict | None = None, key: str | None = None):
        headers = {'HTTP_IDEMPOTENCY_KEY': key} if key is not None else {}
        with mock.patch(DELAY) as delay, self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse('document-email-list'),
                payload or self.payload(),
                format='json',
                **headers,
            )
        self.delay = delay
        return response


class PrepareTest(DocumentEmailApiCase):
    def test_defaults_in_french(self) -> None:
        response = self.prepare()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['to'], 'client@example.com')
        self.assertEqual(data['reply_to'], self.user.email)
        self.assertEqual(data['language'], 'fr')
        self.assertEqual(
            data['subject'], f'Facture {self.invoice.number} — {self.shop.name}'
        )
        self.assertTrue(data['message'].startswith('Bonjour Jean Dupont,'))
        self.assertIn(self.invoice.number, data['message'])
        self.assertIn('Signaler un abus : support@', data['footer'])
        self.assertEqual(data['quota']['daily']['limit'], 20)
        self.assertEqual(data['quota']['daily']['used'], 0)
        self.assertEqual(data['quota']['monthly']['limit'], 200)

    def test_defaults_follow_document_language(self) -> None:
        invoice = issued_invoice(self.shop, presentation={'language': 'en'})
        data = self.prepare(invoice).json()
        self.assertEqual(data['language'], 'en')
        self.assertTrue(data['subject'].startswith(f'Invoice {invoice.number}'))
        self.assertTrue(data['message'].startswith('Hello Jean Dupont,'))
        self.assertIn('Report abuse', data['footer'])

    def test_quote(self) -> None:
        quote = QuoteFactory(shop=self.shop, sent=True, buyer_email='q@example.com')
        data = self.prepare(quote, 'quote').json()
        self.assertEqual(data['to'], 'q@example.com')
        self.assertTrue(data['subject'].startswith(f'Devis {quote.number}'))
        self.assertIn("valable jusqu'au", data['message'])

    def test_quota_of_boutique_plan(self) -> None:
        attach_subscription(self.shop, plan_code=BOUTIQUE)
        quota = self.prepare().json()['quota']
        self.assertEqual(
            (quota['daily']['limit'], quota['monthly']['limit']), (100, 1000)
        )

    def test_draft_credit_note_and_cancelled_are_not_sendable(self) -> None:
        documents = (
            InvoiceFactory(shop=self.shop),
            InvoiceFactory(shop=self.shop, partial_credit=True),
            InvoiceFactory(
                shop=self.shop, issued=True, status=Invoice.STATUS_CANCELLED
            ),
        )
        for document in documents:
            response = self.prepare(document)
            self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
            self.assertEqual(response.json()['code'], 'not_issued')
        response = self.prepare(QuoteFactory(shop=self.shop), 'quote')
        self.assertEqual(response.json()['code'], 'not_issued')

    def test_paid_invoice_and_answered_quote_are_sendable(self) -> None:
        paid = issued_invoice(self.shop, status=Invoice.STATUS_PAID)
        self.assertEqual(self.prepare(paid).status_code, status.HTTP_200_OK)
        declined = QuoteFactory(shop=self.shop, declined=True)
        self.assertEqual(
            self.prepare(declined, 'quote').status_code, status.HTTP_200_OK
        )

    def test_invalid_parameters(self) -> None:
        url = reverse('document-email-prepare')
        response = self.client.get(url, {'document_kind': 'order', 'document_id': 'x'})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class TenancyTest(DocumentEmailApiCase):
    """Document d'une autre boutique : 404 partout, rien n'est créé."""

    def setUp(self) -> None:
        super().setUp()
        _, other = make_shop('other@example.com')
        self.foreign = issued_invoice(other)
        DocumentEmailFactory(shop=other, document=self.foreign)

    def test_prepare_history_and_send(self) -> None:
        self.assertEqual(
            self.prepare(self.foreign).status_code, status.HTTP_404_NOT_FOUND
        )
        self.assertEqual(
            self.history(self.foreign).status_code, status.HTTP_404_NOT_FOUND
        )
        response = self.send(self.payload(self.foreign))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(DocumentEmail.objects.filter(shop=self.shop).exists())

    def test_foreign_and_unknown_documents_answer_alike(self) -> None:
        """Rien ne trahit l'existence d'un document dans une autre boutique."""
        unknown = Invoice(pk=uuid.uuid4())
        for call in (
            self.prepare,
            self.history,
            lambda document: self.send(self.payload(document)),
        ):
            foreign, missing = call(self.foreign), call(unknown)
            self.assertEqual(foreign.status_code, status.HTTP_404_NOT_FOUND)
            self.assertEqual(
                (foreign.status_code, foreign.json()),
                (missing.status_code, missing.json()),
            )

    def test_unknown_id_or_wrong_kind(self) -> None:
        response = self.send(
            self.payload(document=QuoteFactory(shop=self.shop, sent=True))
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            self.prepare(Invoice(pk=uuid.uuid4())).status_code,
            status.HTTP_404_NOT_FOUND,
        )


class GatingTest(DocumentEmailApiCase):
    """Découverte : facture refusée (lecture comprise), devis lu mais pas envoyé."""

    def setUp(self) -> None:
        super().setUp()
        attach_subscription(self.shop, plan_code=SubscriptionPlan.CODE_FREE)
        self.quote = QuoteFactory(shop=self.shop, sent=True)

    def test_invoice(self) -> None:
        self.assertEqual(self.prepare().status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.history().status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.send().status_code, status.HTTP_403_FORBIDDEN)

    def test_quote(self) -> None:
        self.assertEqual(
            self.prepare(self.quote, 'quote').status_code, status.HTTP_200_OK
        )
        self.assertEqual(
            self.history(self.quote, 'quote').status_code, status.HTTP_200_OK
        )
        response = self.send(self.payload(self.quote, 'quote'))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(DocumentEmail.objects.exists())

    def test_member_without_invoices_module(self) -> None:
        attach_subscription(self.shop, plan_code=SOLO)
        seller = User.objects.create_user(
            email='seller@example.com', password='Pass123!Strong'
        )  # noqa: E501
        ShopMember.objects.create(
            shop=self.shop, user=seller, role='staff', permissions=['sales']
        )
        self.client.force_authenticate(seller)
        self.assertEqual(self.prepare().status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.send().status_code, status.HTTP_403_FORBIDDEN)


class SendTest(DocumentEmailApiCase):
    def test_queues_and_schedules_after_commit(self) -> None:
        response = self.send(self.payload(copy_to_self=True))
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        email = DocumentEmail.objects.get()
        self.assertEqual(response.json()['id'], str(email.pk))
        self.assertEqual(response.json()['status'], 'queued')
        self.assertEqual(email.document_number, self.invoice.number)
        self.assertEqual(email.reply_to, self.user.email)
        self.assertEqual(email.sent_by, self.user)
        self.assertTrue(email.copy_to_self)
        self.delay.assert_called_once_with(str(email.pk))

    def test_reply_to_can_be_changed(self) -> None:
        self.send(self.payload(reply_to='compta@example.com'))
        self.assertEqual(DocumentEmail.objects.get().reply_to, 'compta@example.com')

    def test_reply_to_trailing_line_break_trimmed(self) -> None:
        response = self.send(self.payload(reply_to='compta@example.com\n'))
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(DocumentEmail.objects.get().reply_to, 'compta@example.com')

    def test_history_without_message(self) -> None:
        self.send()
        DocumentEmailFactory(shop=self.shop)  # Autre document : absent.
        data = self.history().json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['to'], 'client@example.com')
        self.assertNotIn('message', data[0])

    def test_header_injection_and_several_recipients_refused(self) -> None:
        payloads = (
            self.payload(to='client@example.com\r\nBcc: victim@example.com'),
            self.payload(to='a@example.com, b@example.com'),
            self.payload(to='a@example.com;b@example.com'),
            self.payload(reply_to='me@example.com\nBcc: victim@example.com'),
            self.payload(subject='Facture\r\nBcc: victim@example.com'),
            self.payload(subject='x' * 201),
            self.payload(message='x' * 5001),
            self.payload(to=f'{"a" * 245}@example.com'),
        )
        for payload in payloads:
            response = self.send(payload)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, payload)
        self.assertFalse(DocumentEmail.objects.exists())

    def test_not_issued(self) -> None:
        response = self.send(self.payload(InvoiceFactory(shop=self.shop)))
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.json()['code'], 'not_issued')


class IdempotencyTest(DocumentEmailApiCase):
    def test_replay_returns_the_same_send(self) -> None:
        key = str(uuid.uuid4())
        first = self.send(key=key)
        replay = self.send(key=key)
        self.assertEqual(replay.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(replay.json(), first.json())
        self.assertEqual(DocumentEmail.objects.count(), 1)
        self.delay.assert_not_called()

    def test_replay_after_message_cleared(self) -> None:
        key = str(uuid.uuid4())
        self.send(key=key)
        DocumentEmail.objects.update(status='sent', message='')
        self.assertEqual(self.send(key=key).status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(DocumentEmail.objects.count(), 1)

    def test_key_reused_for_another_send(self) -> None:
        key = str(uuid.uuid4())
        self.send(key=key)
        response = self.send(self.payload(to='other@example.com'), key=key)
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.json()['code'], 'idempotency_key_reused')
        self.assertEqual(DocumentEmail.objects.count(), 1)

    def test_same_key_in_another_shop_is_independent(self) -> None:
        key = str(uuid.uuid4())
        self.send(key=key)
        user, other = make_shop('other@example.com')
        self.client.force_authenticate(user)
        response = self.send(self.payload(issued_invoice(other)), key=key)
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(DocumentEmail.objects.count(), 2)

    def test_invalid_key(self) -> None:
        response = self.send(key='pas-un-uuid')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()['code'], 'invalid_idempotency_key')


class QuotaTest(DocumentEmailApiCase):
    def refused(self, response, code: str, limit: int) -> None:
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        body = response.json()
        self.assertEqual((body['code'], body['limit']), (code, limit))
        self.assertIn('resets_at', body)

    def test_daily_quota(self) -> None:
        DocumentEmailFactory.create_batch(20, shop=self.shop, document=self.invoice)
        self.refused(self.send(), 'email_quota_daily', 20)
        tomorrow = datetime.fromisoformat(self.send().json()['resets_at'])
        local = tomorrow.astimezone(ZoneInfo(self.shop.timezone))
        self.assertEqual((local.hour, local.minute), (0, 0))

    def test_failed_sends_give_the_quota_back(self) -> None:
        DocumentEmailFactory.create_batch(
            20, shop=self.shop, document=self.invoice, status='failed'
        )
        self.assertEqual(self.send().status_code, status.HTTP_202_ACCEPTED)

    @mock.patch.dict(document_email.QUOTAS, {SOLO: (100, 2)})
    def test_monthly_quota(self) -> None:
        DocumentEmailFactory.create_batch(2, shop=self.shop, document=self.invoice)
        response = self.send()
        self.refused(response, 'email_quota_monthly', 2)
        local = datetime.fromisoformat(response.json()['resets_at'])
        self.assertEqual(local.astimezone(ZoneInfo(self.shop.timezone)).day, 1)

    @mock.patch.dict(document_email.QUOTAS, {SOLO: (100, 2)})
    def test_failed_sends_give_the_monthly_quota_back(self) -> None:
        DocumentEmailFactory(shop=self.shop, document=self.invoice)
        DocumentEmailFactory.create_batch(
            5, shop=self.shop, document=self.invoice, status='failed'
        )
        self.assertEqual(self.send().status_code, status.HTTP_202_ACCEPTED)
        self.refused(self.send(), 'email_quota_monthly', 2)

    def test_interrupted_sends_count_today(self) -> None:
        """Tâche perdue : le message a pu partir, la place n'est pas rendue."""
        DocumentEmailFactory.create_batch(
            20,
            shop=self.shop,
            document=self.invoice,
            status='failed',
            error_code='interrupted',
        )
        self.refused(self.send(), 'email_quota_daily', 20)

    @mock.patch.dict(document_email.QUOTAS, {SOLO: (100, 2)})
    def test_interrupted_sends_count_this_month(self) -> None:
        DocumentEmailFactory.create_batch(
            2,
            shop=self.shop,
            document=self.invoice,
            status='failed',
            error_code='interrupted',
        )
        self.refused(self.send(), 'email_quota_monthly', 2)

    def test_quotas_are_per_shop(self) -> None:
        _, other = make_shop('other@example.com')
        DocumentEmailFactory.create_batch(20, shop=other)
        self.assertEqual(self.send().status_code, status.HTTP_202_ACCEPTED)

    def test_same_document_same_address(self) -> None:
        DocumentEmailFactory.create_batch(
            3, shop=self.shop, document=self.invoice, to_email='CLIENT@example.com'
        )
        self.refused(self.send(), 'email_recipient_limit', 3)
        response = self.send(self.payload(to='autre@example.com'))
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)

    def test_same_address_allowed_again_after_24_hours(self) -> None:
        DocumentEmailFactory.create_batch(
            3, shop=self.shop, document=self.invoice, to_email='client@example.com'
        )
        DocumentEmail.objects.update(created_at=timezone.now() - timedelta(hours=25))
        self.assertEqual(self.send().status_code, status.HTTP_202_ACCEPTED)


class NewAccountTest(DocumentEmailApiCase):
    """Première semaine : plafond quotidien divisé par deux (au moins 5), 5
    destinataires distincts par heure."""

    def setUp(self) -> None:
        super().setUp()
        Shop.objects.filter(pk=self.shop.pk).update(created_at=timezone.now())

    def test_daily_quota_halved(self) -> None:
        self.assertEqual(self.prepare().json()['quota']['daily']['limit'], 10)
        attach_subscription(self.shop, plan_code=BOUTIQUE)
        self.assertEqual(self.prepare().json()['quota']['daily']['limit'], 50)
        with mock.patch.dict(document_email.QUOTAS, {BOUTIQUE: (6, 1000)}):
            self.assertEqual(self.prepare().json()['quota']['daily']['limit'], 5)

    def test_older_account_keeps_full_quota(self) -> None:
        old = timezone.now() - timedelta(days=8)
        Shop.objects.filter(pk=self.shop.pk).update(created_at=old)
        self.assertEqual(self.prepare().json()['quota']['daily']['limit'], 20)

    def test_distinct_recipients_per_hour(self) -> None:
        for i in range(5):
            DocumentEmailFactory(
                shop=self.shop, document=self.invoice, to_email=f'c{i}@example.com'
            )
        response = self.send()
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(response.json()['code'], 'email_new_account_limit')
        response = self.send(self.payload(to='C0@example.com'))
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)


class RateLimitTest(DocumentEmailApiCase):
    @mock.patch.object(
        DocumentEmailRateThrottle, 'THROTTLE_RATES', {'document_email': '10/minute'}
    )
    def test_post_limited_per_user_reads_are_not(self) -> None:
        with mock.patch.object(document_email, 'queue_email') as queue:
            queue.return_value = DocumentEmailFactory(
                shop=self.shop, document=self.invoice
            )
            for _ in range(10):
                self.assertEqual(self.send().status_code, status.HTTP_202_ACCEPTED)
            response = self.send()
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(self.history().status_code, status.HTTP_200_OK)
        self.assertEqual(self.prepare().status_code, status.HTTP_200_OK)

    def test_throttle_only_on_post(self) -> None:
        view = DocumentEmailListCreateView()
        view.request = mock.Mock(method='GET')
        self.assertFalse(
            any(isinstance(t, DocumentEmailRateThrottle) for t in view.get_throttles())
        )


class QuotaConcurrencyTest(TransactionTestCase):
    """Deux envois simultanés au plafond : la ligne `shops` verrouillée les fait
    passer l'un après l'autre, le second voit le premier et est refusé."""

    serialized_rollback = True

    def setUp(self) -> None:
        self.user, self.shop = make_shop()
        self.invoice = issued_invoice(self.shop)

    def send(self, to: str):
        request: document_email.EmailRequest = {
            'document_kind': 'invoice',
            'document_id': self.invoice.pk,
            'to': to,
            'reply_to': self.user.email,
            'subject': 'Facture',
            'message': '',
            'copy_to_self': False,
        }
        return lambda: document_email.queue_email(self.shop, self.user, request, None)

    @mock.patch.dict(document_email.QUOTAS, {SOLO: (1, 200)})
    def test_only_one_send_at_the_cap(self) -> None:
        with mock.patch(DELAY):
            results = race_on_lock(
                (document_email, 'load_document'),
                self.send('a@example.com'),
                self.send('b@example.com'),
            )
        self.assertIsInstance(results['save'], DocumentEmail)
        self.assertIsInstance(results['issue'], document_email.DocumentEmailError)
        self.assertEqual(results['issue'].code, 'email_quota_daily')
        self.assertEqual(DocumentEmail.objects.count(), 1)
