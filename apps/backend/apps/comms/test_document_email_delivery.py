"""Envoi par la tâche `send_document_email` (lot 10) : message, pièce jointe,
expéditeur, réservation atomique, réessais, échecs, audit, purge, reprise."""

from __future__ import annotations

import smtplib
import uuid
from datetime import UTC, datetime, timedelta
from email import message_from_bytes, policy
from email.utils import parseaddr
from unittest import mock

from celery.exceptions import SoftTimeLimitExceeded
from django.conf import settings
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.models import AuditLog
from apps.invoices.models import Invoice
from apps.invoices.pdf import invoice_pdf_filename
from apps.quotes.factories import QuoteFactory
from apps.quotes.models import Quote
from apps.quotes.services import snapshot_draft

from . import document_email_delivery as delivery
from .factories import DocumentEmailFactory
from .models import DocumentEmail
from .tasks import send_document_email
from .test_document_email import issued_invoice, make_shop

PDF = b'%PDF-1.7 test'
BUILD_INVOICE = 'apps.comms.document_email_delivery.build_invoice_pdf'
BUILD_QUOTE = 'apps.comms.document_email_delivery.build_quote_pdf'
SEND = 'django.core.mail.EmailMessage.send'


def wire_headers(message: mail.EmailMessage) -> tuple[bytes, object]:
    """En-têtes tels qu'envoyés (octets), et le message relu par un client."""
    raw = message.message().as_bytes()
    return raw.split(b'\n\n', 1)[0], message_from_bytes(raw, policy=policy.default)


class DeliveryCase(TestCase):
    def setUp(self) -> None:
        self.user, self.shop = make_shop()
        self.invoice = issued_invoice(self.shop)

    def queued(self, document: object = None, **kwargs: object) -> DocumentEmail:
        defaults = {
            'shop': self.shop,
            'document': document or self.invoice,
            'sent_by': self.user,
            'to_email': 'client@example.com',
            'reply_to': 'owner@example.com',
            'subject': 'Facture',
            'message': 'Bonjour,\nCi-joint votre facture.',
            'status': DocumentEmail.Status.QUEUED,
            'attempts': 0,
            'sent_at': None,
        }
        return DocumentEmailFactory(**{**defaults, **kwargs})

    def deliver(self, email: DocumentEmail, *, last_attempt: bool = False) -> str:
        with mock.patch(BUILD_INVOICE, return_value=PDF):
            return delivery.deliver(str(email.pk), last_attempt=last_attempt)

    def queued_quote(self, quote: Quote, **kwargs: object) -> DocumentEmail:
        return self.queued(
            None,
            document_kind='quote',
            document_id=quote.pk,
            document_number=quote.number,
            **kwargs,
        )

    def audit(self) -> AuditLog:
        return AuditLog.objects.get(action__startswith='document_email_')


class SuccessTest(DeliveryCase):
    def test_message_attachment_and_audit(self) -> None:
        email = self.queued()
        self.assertEqual(self.deliver(email), delivery.SENT)
        [sent] = mail.outbox
        self.assertEqual(sent.to, ['client@example.com'])
        self.assertEqual(sent.reply_to, ['owner@example.com'])
        self.assertEqual(sent.bcc, [])
        self.assertEqual(sent.subject, 'Facture')
        self.assertEqual(
            sent.attachments,
            [(invoice_pdf_filename(self.invoice), PDF, 'application/pdf')],
        )  # noqa: E501
        # Exactement le message saisi : aucun pied ajouté.
        self.assertEqual(sent.body, 'Bonjour,\nCi-joint votre facture.')
        self.assertNotIn('text/html', sent.message().as_string())

        email.refresh_from_db()
        self.assertEqual((email.status, email.attempts, email.message), ('sent', 1, ''))
        self.assertIsNotNone(email.sent_at)
        audit = self.audit()
        self.assertEqual(audit.action, 'document_email_sent')
        self.assertEqual((audit.shop_id, audit.user_id), (self.shop.pk, self.user.pk))
        self.assertEqual(audit.object_id, str(self.invoice.pk))
        self.assertEqual(
            audit.changes,
            {
                'document_kind': 'invoice',
                'document_number': self.invoice.number,
                'status': 'sent',
                'attempts': 1,
                'error_code': '',
            },
        )

    def test_copy_to_self_in_bcc(self) -> None:
        self.deliver(self.queued(copy_to_self=True))
        message = mail.outbox[0]
        self.assertEqual(message.bcc, ['owner@example.com'])
        self.assertNotIn('Bcc', message.message())
        self.assertEqual(
            message.recipients(), ['client@example.com', 'owner@example.com']
        )

    def test_email_id_header_without_personal_data(self) -> None:
        email = self.queued()
        self.deliver(email)
        headers, received = wire_headers(mail.outbox[0])
        self.assertEqual(received['X-Mizan-Email-Id'], str(email.pk))
        self.assertEqual(headers.count(b'X-Mizan-Email-Id'), 1)

    def download(self, route: str, pk: object):
        client = APIClient()
        client.force_authenticate(self.user)
        return client.get(reverse(route, args=[pk]))

    def test_real_pdf_same_bytes_and_name_as_download(self) -> None:
        email = self.queued()
        delivery.deliver(str(email.pk), last_attempt=False)
        response = self.download('invoice-pdf', self.invoice.pk)
        filename, content, mimetype = mail.outbox[0].attachments[0]
        self.assertIn(f'filename="{filename}"', response['Content-Disposition'])
        self.assertTrue(content.startswith(b'%PDF'))
        self.assertEqual(content, response.content)
        self.assertEqual(mimetype, 'application/pdf')

    def test_real_quote_pdf_same_name_as_download(self) -> None:
        quote = QuoteFactory(shop=self.shop, sent=True)
        snapshot_draft(quote, self.shop, None, timezone.now())  # dates figées
        quote.save()
        email = self.queued_quote(quote)
        delivery.deliver(str(email.pk), last_attempt=False)
        response = self.download('quote-pdf', quote.pk)
        filename = mail.outbox[0].attachments[0][0]
        self.assertIn(f'filename="{filename}"', response['Content-Disposition'])

    def test_quote(self) -> None:
        quote = QuoteFactory(shop=self.shop, sent=True)
        email = self.queued_quote(quote)
        with mock.patch(BUILD_QUOTE, return_value=PDF):
            self.assertEqual(
                delivery.deliver(str(email.pk), last_attempt=False), 'sent'
            )
        self.assertEqual(mail.outbox[0].attachments[0][0], f'{quote.number}.pdf')
        self.assertEqual(self.audit().model_name, 'Quote')


@override_settings(DEFAULT_FROM_EMAIL='Mizan <noreply@mizan-commerce.com>')
class SenderTest(DeliveryCase):
    def test_from_is_shop_name_at_mizan_address(self) -> None:
        self.deliver(self.queued())
        name, address = parseaddr(mail.outbox[0].from_email)
        self.assertEqual(name, self.shop.name)
        self.assertEqual(address, 'noreply@mizan-commerce.com')

    def test_sender_name_cleaned(self) -> None:
        cases = {
            '<Evil> "Shop"\\': 'Evil Shop',
            'PayPal': 'PayPal',
            'Shop\r\nBcc: victim@example.com': 'ShopBcc: victim@example.com',
            'Shop‮​Name': 'ShopName',
            'x' * 80: 'x' * 60,
        }
        for name, expected in cases.items():
            self.assertEqual(delivery.sender_name(name, 'Jean', 'fr'), expected, name)

    def test_sender_name_fallbacks(self) -> None:
        cases = [
            (('<>"', 'Jean\r\nDupont', 'fr'), 'JeanDupont'),
            (('', '  ', 'fr'), 'Facturation'),
            (('<>"', '', 'en'), 'Billing'),
        ]
        for args, expected in cases:
            self.assertEqual(delivery.sender_name(*args), expected, args)

    def test_sender_name_never_mizan_unless_shop_is(self) -> None:
        for shop_name in ('Épicerie Lin', 'متجر النور', '', '<>"', '\r\n'):
            for account in ('Jean Dupont', '', '<>'):
                for language in ('fr', 'en'):
                    name = delivery.sender_name(shop_name, account, language)
                    self.assertTrue(name)
                    self.assertNotIn('mizan', name.lower(), (shop_name, account))
        self.assertEqual(delivery.sender_name('Mizan', '', 'fr'), 'Mizan')

    def test_account_name_when_shop_name_empty(self) -> None:
        self.user.full_name = 'Jean Dupont'
        self.user.save(update_fields=['full_name'])
        self.shop.name = '<>'
        self.shop.save(update_fields=['name'])
        self.deliver(self.queued())
        self.assertEqual(parseaddr(mail.outbox[0].from_email)[0], 'Jean Dupont')

    def test_fallback_when_sender_deleted(self) -> None:
        self.shop.name = '<>'
        self.shop.save(update_fields=['name'])
        self.deliver(self.queued(sent_by=None))
        self.assertEqual(parseaddr(mail.outbox[0].from_email)[0], 'Facturation')

    def test_injected_name_adds_no_header(self) -> None:
        self.shop.name = 'Shop\r\nBcc: victim@example.com'
        self.shop.save(update_fields=['name'])
        self.deliver(self.queued())
        message = mail.outbox[0].message()
        self.assertNotIn('Bcc', message)
        self.assertEqual(mail.outbox[0].recipients(), ['client@example.com'])

    def test_arabic_name_encoded(self) -> None:
        self.shop.name = 'متجر النور'
        self.shop.save(update_fields=['name'])
        self.deliver(self.queued(subject='فاتورة'))
        headers, received = wire_headers(mail.outbox[0])
        self.assertTrue(headers.isascii())  # RFC 2047
        self.assertEqual(
            received['From'].addresses[0].display_name, 'متجر النور'
        )
        self.assertEqual(
            received['From'].addresses[0].addr_spec, 'noreply@mizan-commerce.com'
        )
        self.assertEqual(received['Subject'], 'فاتورة')


class ReservationTest(DeliveryCase):
    def test_only_one_delivery_per_send(self) -> None:
        email = self.queued()
        self.assertEqual(self.deliver(email), 'sent')
        self.assertEqual(self.deliver(email), delivery.SKIPPED)
        self.assertEqual(len(mail.outbox), 1)

    def test_send_already_reserved_by_another_task(self) -> None:
        email = self.queued(status='sending', attempts=1)
        self.assertEqual(self.deliver(email), delivery.SKIPPED)
        self.assertEqual(mail.outbox, [])
        email.refresh_from_db()
        self.assertEqual((email.status, email.attempts), ('sending', 1))


class FailureTest(DeliveryCase):
    def assert_failed(self, email: DocumentEmail, code: str) -> None:
        email.refresh_from_db()
        self.assertEqual(
            (email.status, email.error_code, email.message), ('failed', code, '')
        )
        self.assertIsNone(email.sent_at)
        audit = self.audit()
        self.assertEqual(audit.action, 'document_email_failed')
        self.assertEqual(audit.changes['error_code'], code)
        self.assertNotIn('example.com', str(audit.changes) + audit.object_repr)

    def test_temporary_error_requeued_with_message(self) -> None:
        email = self.queued()
        with mock.patch(SEND, side_effect=smtplib.SMTPServerDisconnected('bye')):
            self.assertEqual(self.deliver(email), delivery.RETRY)
        email.refresh_from_db()
        self.assertEqual((email.status, email.attempts), ('queued', 1))
        self.assertTrue(email.message)
        self.assertFalse(
            AuditLog.objects.filter(action__startswith='document_email').exists()
        )

    def test_temporary_error_on_last_attempt(self) -> None:
        email = self.queued()
        with mock.patch(SEND, side_effect=TimeoutError()):
            self.assertEqual(self.deliver(email, last_attempt=True), delivery.FAILED)
        self.assert_failed(email, 'smtp_temporary_exhausted')

    def test_soft_time_limit_is_temporary(self) -> None:
        """Pendant l'envoi SMTP comme pendant le rendu du PDF."""
        during_send, during_render = self.queued(), self.queued()
        with mock.patch(SEND, side_effect=SoftTimeLimitExceeded()):
            self.assertEqual(self.deliver(during_send), delivery.RETRY)
        with mock.patch(BUILD_INVOICE, side_effect=SoftTimeLimitExceeded()):
            outcome = delivery.deliver(str(during_render.pk), last_attempt=False)
        self.assertEqual(outcome, delivery.RETRY)
        for email in (during_send, during_render):
            email.refresh_from_db()
            self.assertEqual(email.status, 'queued')
        with mock.patch(SEND, side_effect=SoftTimeLimitExceeded()):
            self.assertEqual(
                self.deliver(during_send, last_attempt=True), delivery.FAILED
            )
        self.assert_failed(during_send, 'smtp_temporary_exhausted')

    def test_smtp_codes(self) -> None:
        temporary = (
            smtplib.SMTPDataError(451, b'try later'),
            smtplib.SMTPRecipientsRefused({'client@example.com': (450, b'busy')}),
            ConnectionRefusedError(),
        )
        permanent = (
            smtplib.SMTPDataError(554, b'spam'),
            smtplib.SMTPRecipientsRefused({'client@example.com': (550, b'unknown')}),
            smtplib.SMTPSenderRefused(553, b'no', 'noreply@mizan.app'),
        )
        for exc in temporary:
            self.assertIsNone(delivery.smtp_failure(exc), exc)
        for exc in permanent:
            self.assertEqual(delivery.smtp_failure(exc), 'smtp_refused', exc)
        self.assertEqual(delivery.smtp_failure(ValueError()), 'send_error')

    def test_permanent_error(self) -> None:
        email = self.queued()
        refused = smtplib.SMTPRecipientsRefused({'client@example.com': (550, b'no')})
        with mock.patch(SEND, side_effect=refused):
            self.assertEqual(self.deliver(email), delivery.FAILED)
        self.assert_failed(email, 'smtp_refused')

    def test_invoice_cancelled_after_queueing(self) -> None:
        email = self.queued()
        Invoice.objects.filter(pk=self.invoice.pk).update(
            status=Invoice.STATUS_CANCELLED
        )
        with mock.patch(BUILD_INVOICE) as build:
            self.assertEqual(
                delivery.deliver(str(email.pk), last_attempt=False), delivery.FAILED
            )
        build.assert_not_called()
        self.assert_failed(email, 'not_issued')
        self.assertEqual(mail.outbox, [])

    def test_quote_accepted_after_queueing_is_sent(self) -> None:
        quote = QuoteFactory(shop=self.shop, sent=True)
        email = self.queued_quote(quote)
        Quote.objects.filter(pk=quote.pk).update(status=Quote.STATUS_ACCEPTED)
        with mock.patch(BUILD_QUOTE, return_value=PDF):
            outcome = delivery.deliver(str(email.pk), last_attempt=False)
        self.assertEqual(outcome, 'sent')
        self.assertEqual(len(mail.outbox), 1)

    def test_document_of_another_shop_is_missing(self) -> None:
        _, other = make_shop('other@example.com')
        foreign = issued_invoice(other)
        email = self.queued(document_id=foreign.pk)
        self.assertEqual(self.deliver(email), delivery.FAILED)
        self.assert_failed(email, 'document_missing')
        self.assertEqual(mail.outbox, [])

    def test_unknown_document(self) -> None:
        email = self.queued(document_id=uuid.uuid4())
        self.deliver(email)
        self.assert_failed(email, 'document_missing')

    def test_pdf_too_large(self) -> None:
        email = self.queued()
        with mock.patch.object(delivery, 'MAX_PDF_BYTES', len(PDF) - 1):
            self.assertEqual(self.deliver(email), delivery.FAILED)
        self.assert_failed(email, 'pdf_too_large')
        self.assertEqual(mail.outbox, [])

    def test_pdf_error(self) -> None:
        email = self.queued()
        with mock.patch(BUILD_INVOICE, side_effect=RuntimeError('boom')):
            self.assertEqual(
                delivery.deliver(str(email.pk), last_attempt=False), 'failed'
            )
        self.assert_failed(email, 'pdf_error')

    def assert_logs_clean(self, logs) -> None:
        """Ni adresse, ni message, ni trace dans les journaux."""
        for record in logs.records:
            self.assertIsNone(record.exc_info)
            logged = repr(vars(record)) + record.getMessage()
            for secret in ('example.com', 'Bonjour', 'Ci-joint'):
                self.assertNotIn(secret, logged)

    def test_smtp_error_logs_neither_address_nor_message(self) -> None:
        email = self.queued()
        refused = smtplib.SMTPRecipientsRefused(
            {'client@example.com': (550, b'client@example.com: Bonjour unknown')}
        )
        with (
            self.assertLogs(level='DEBUG') as logs,
            mock.patch(SEND, side_effect=refused),
        ):
            self.deliver(email)
        self.assert_logs_clean(logs)
        self.assertEqual(logs.records[-1].code, 'smtp_refused')

    def test_pdf_error_logs_neither_address_nor_message(self) -> None:
        email = self.queued()
        error = RuntimeError('client@example.com Bonjour, Ci-joint')
        with (
            self.assertLogs(level='DEBUG') as logs,
            mock.patch(BUILD_INVOICE, side_effect=error),
        ):
            delivery.deliver(str(email.pk), last_attempt=False)
        self.assert_logs_clean(logs)
        [pdf_log] = [r for r in logs.records if r.msg == 'Document email PDF failed']
        self.assertEqual(
            (pdf_log.email_id, pdf_log.error), (str(email.pk), 'RuntimeError')
        )


class TaskTest(DeliveryCase):
    """`apply()` rejoue les réessais sur place : la chaîne complète en un appel."""

    def test_retries_then_fails(self) -> None:
        email = self.queued()
        with (
            mock.patch(BUILD_INVOICE, return_value=PDF),
            mock.patch(SEND, side_effect=smtplib.SMTPServerDisconnected()) as send,
            mock.patch.object(
                send_document_email, 'retry', wraps=send_document_email.retry
            ) as retry,  # noqa: E501
        ):
            send_document_email.apply(args=[str(email.pk)])
        self.assertEqual(send.call_count, 4)
        self.assertEqual(
            [call.kwargs['countdown'] for call in retry.call_args_list], [60, 300, 1800]
        )
        email.refresh_from_db()
        self.assertEqual((email.status, email.attempts), ('failed', 4))
        self.assertEqual(email.error_code, 'smtp_temporary_exhausted')
        self.assertEqual(email.message, '')

    def test_retry_then_success(self) -> None:
        email = self.queued()
        original = mail.EmailMessage.send
        calls = []

        def flaky(message, *args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                raise smtplib.SMTPServerDisconnected()
            return original(message, *args, **kwargs)

        with mock.patch(BUILD_INVOICE, return_value=PDF), mock.patch(SEND, flaky):
            result = send_document_email.apply(args=[str(email.pk)])
        self.assertEqual(result.get(), 'sent')
        email.refresh_from_db()
        self.assertEqual((email.status, email.attempts), ('sent', 2))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            AuditLog.objects.filter(action='document_email_sent').count(), 1
        )

    def test_task_options(self) -> None:
        self.assertTrue(send_document_email.acks_late)
        self.assertEqual(send_document_email.max_retries, 3)
        self.assertEqual(
            (send_document_email.soft_time_limit, send_document_email.time_limit),
            (90, 120),
        )


class MaintenanceTest(DeliveryCase):
    def age(self, email: DocumentEmail, delta: timedelta) -> None:
        DocumentEmail.objects.filter(pk=email.pk).update(
            created_at=timezone.now() - delta
        )  # noqa: E501

    def test_stalled_sends_failed(self) -> None:
        stalled = [self.queued(), self.queued(status='sending', attempts=1)]
        for email in stalled:
            self.age(email, timedelta(hours=3))
        recent = self.queued()
        old_sent = DocumentEmailFactory(shop=self.shop, document=self.invoice)
        self.age(old_sent, timedelta(hours=3))
        self.assertEqual(delivery.fail_stalled(), 2)
        for email in stalled:
            email.refresh_from_db()
            self.assertEqual(
                (email.status, email.error_code, email.message),
                ('failed', 'interrupted', ''),
            )  # noqa: E501
        for email in (recent, old_sent):
            status_before = email.status
            email.refresh_from_db()
            self.assertEqual(email.status, status_before)
        self.assertEqual(
            AuditLog.objects.filter(action='document_email_failed').count(), 2
        )

    def test_purge_after_twelve_months(self) -> None:
        old = DocumentEmailFactory(shop=self.shop, document=self.invoice)
        kept = DocumentEmailFactory(shop=self.shop, document=self.invoice)
        self.age(old, timedelta(days=366))
        self.age(kept, timedelta(days=360))
        self.assertEqual(delivery.purge(), 1)
        self.assertEqual(
            list(DocumentEmail.objects.values_list('pk', flat=True)), [kept.pk]
        )  # noqa: E501

    def test_purge_on_february_29(self) -> None:
        now = datetime(2028, 2, 29, 12, tzinfo=UTC)
        old = DocumentEmailFactory(shop=self.shop, document=self.invoice)
        DocumentEmail.objects.filter(pk=old.pk).update(
            created_at=datetime(2027, 2, 27, tzinfo=UTC)
        )  # noqa: E501
        self.assertEqual(delivery.purge(now), 1)

    def test_beat_schedule(self) -> None:
        tasks = {entry['task'] for entry in settings.CELERY_BEAT_SCHEDULE.values()}
        self.assertIn('apps.comms.tasks.purge_document_emails', tasks)
        self.assertIn('apps.comms.tasks.fail_stalled_document_emails', tasks)
