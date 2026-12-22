"""Effacement d'un client en même temps qu'une écriture qui le touche : l'écriture
attend la fin de l'effacement, puis est refusée ; rien n'est réécrit ni recréé."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal

from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.comms import document_email, document_link
from apps.comms.models import DocumentEmail, DocumentShareLink, PreparedMessage
from apps.comms.services import prepare_message
from apps.comms.test_document_email import issued_invoice
from apps.core.testing import race_on_lock
from apps.invoices import drafts
from apps.invoices.models import Invoice
from apps.invoices.tests import _make_shop
from apps.loyalty.models import LoyaltyCard, LoyaltyTransaction
from apps.loyalty.services import adjust_points, earn_points
from apps.notes.models import Note, Reminder
from apps.orders.factories import OrderFactory
from apps.quotes.factories import QuoteFactory
from apps.quotes.services import convert_quote_to_invoice, update_draft_quote
from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.test_utils import attach_subscription
from apps.zakat import services as zakat_services
from apps.zakat.factories import ZakatCalculationFactory
from apps.zakat.models import ZakatCalculation

from . import erasure
from .factories import CustomerFactory
from .models import ERASED_CUSTOMER_NAME, Customer

# L'effacement s'arrête juste avant de valider : tous ses verrous sont tenus.
BEFORE_COMMIT = (erasure.logger, 'info')


class ErasureRaceTest(TransactionTestCase):
    serialized_rollback = True

    def setUp(self) -> None:
        self.user, self.shop, _, _ = _make_shop('erasure-race@example.com')
        attach_subscription(self.shop, SubscriptionPlan.CODE_BOUTIQUE)
        self.customer = CustomerFactory(shop=self.shop, name='Nadia Benali')
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def erase(self) -> object:
        return erasure.erase_customer(self.shop.pk, self.customer.pk)

    def test_zakat_write_of_a_stale_version_is_refused(self) -> None:
        order = OrderFactory(shop=self.shop, customer=self.customer)
        calc = ZakatCalculationFactory(
            shop=self.shop,
            user=self.user,
            receivable_items=[
                {'id': 'r1', 'order_id': str(order.pk), 'label': 'Nadia Benali'}
            ],
        )
        opened = ZakatCalculation.objects.get(pk=calc.pk)
        results = race_on_lock(
            # Fiches verrouillées, première fiche pas encore réécrite.
            pause=(ZakatCalculation, 'save'),
            save=self.erase,
            issue=lambda: zakat_services._conditional_write(
                opened,
                {'cash_amount': Decimal('1.00')},
                expected_version=opened.version,
            ),
        )
        self.assertIsInstance(results['issue'], zakat_services.VersionConflictError)
        calc.refresh_from_db()
        self.assertEqual(calc.receivable_items[0]['label'], ERASED_CUSTOMER_NAME)
        self.assertNotEqual(calc.cash_amount, Decimal('1.00'))
        self.assertEqual(calc.version, opened.version + 1)

    def test_note_and_reminder_wait_then_are_refused(self) -> None:
        due = (timezone.now() + timedelta(days=1)).isoformat()
        for name, payload, model in (
            ('note-list', {'content': 'À rappeler'}, Note),
            ('reminder-list', {'title': 'Relancer', 'due_at': due}, Reminder),
        ):
            with self.subTest(name):
                customer = CustomerFactory(shop=self.shop)
                self.customer = customer
                results = race_on_lock(
                    pause=BEFORE_COMMIT,
                    save=self.erase,
                    issue=lambda: self.api.post(
                        reverse(name),
                        {**payload, 'customer': str(customer.pk)},
                        format='json',
                    ),
                )
                response = results['issue']
                self.assertEqual(response.status_code, 400, response.data)
                self.assertEqual(
                    response.data['errors'], {'customer': ['Client introuvable.']}
                )
                self.assertFalse(model.objects.filter(customer=customer).exists())

    def test_note_update_does_not_recreate_a_deleted_note(self) -> None:
        note = Note.objects.create(
            shop=self.shop, author=self.user, customer=self.customer, content='a'
        )
        url = reverse('note-detail', args=[note.pk])
        results = race_on_lock(
            pause=BEFORE_COMMIT,
            save=self.erase,
            issue=lambda: self.api.patch(url, {'content': 'b'}, format='json'),
        )
        self.assertEqual(results['issue'].status_code, 404)
        self.assertFalse(Note.objects.filter(pk=note.pk).exists())

    def test_prepared_message_waits_then_is_refused(self) -> None:
        results = race_on_lock(
            pause=BEFORE_COMMIT,
            save=self.erase,
            issue=lambda: prepare_message(
                shop=self.shop,
                user=self.user,
                template_type='free',
                context_type='customer',
                context_id=self.customer.pk,
                custom_message='Bonjour',
            ),
        )
        self.assertIsInstance(results['issue'], ValueError)
        self.assertFalse(
            PreparedMessage.objects.filter(customer=self.customer).exists()
        )

    def race(self, issue: Callable[[], object]) -> object:
        """`issue` part pendant l'effacement, attend son verrou ; son issue."""
        return race_on_lock(pause=BEFORE_COMMIT, save=self.erase, issue=issue)['issue']

    def test_invoice_and_quote_drafts_wait_then_are_refused(self) -> None:
        other = CustomerFactory(shop=self.shop)
        quote = QuoteFactory(shop=self.shop, customer=other, buyer_name=other.name)

        def convert(customer: Customer) -> Callable[[], object]:
            # Devis créé avant la course : seule la conversion attend.
            accepted = QuoteFactory(
                shop=self.shop, accepted=True, customer=customer, buyer_name='Nadia'
            )
            return lambda: convert_quote_to_invoice(accepted, self.user)

        for name, prepare in (
            (
                'facture',
                lambda c: lambda: drafts.create_draft_invoice(
                    self.shop, {'customer': c.pk}
                ),
            ),
            # Devis passé d'un autre client au client effacé.
            (
                'devis',
                lambda c: lambda: update_draft_quote(
                    quote, {'customer': c.pk}, quote.updated_at
                ),
            ),
            ('conversion', convert),
        ):
            with self.subTest(name):
                customer = self.customer = CustomerFactory(shop=self.shop)
                self.assertIsInstance(self.race(prepare(customer)), ValidationError)
                self.assertFalse(Invoice.objects.filter(customer=customer).exists())
        quote.refresh_from_db()
        self.assertEqual(quote.customer_id, other.pk)
        self.assertEqual(quote.buyer_name, other.name)

    def test_prepared_message_update_does_not_recreate_it(self) -> None:
        prepared = prepare_message(
            shop=self.shop,
            user=self.user,
            template_type='free',
            context_type='customer',
            context_id=self.customer.pk,
            custom_message='Bonjour',
        )
        url = reverse('prepared-message-detail', args=[prepared.pk])
        response = self.race(
            lambda: self.api.patch(url, {'message': 'Modifié'}, format='json')
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(PreparedMessage.objects.filter(pk=prepared.pk).exists())

    def test_order_only_note_and_reminder_are_not_recreated(self) -> None:
        due = timezone.now() + timedelta(days=1)
        for name, model, fields, edit in (
            ('note-detail', Note, {'content': 'a'}, {'content': 'b'}),
            (
                'reminder-detail',
                Reminder,
                {'title': 'Relancer', 'due_at': due},
                {'description': 'b'},
            ),
        ):
            with self.subTest(name):
                self.customer = CustomerFactory(shop=self.shop)
                order = OrderFactory(shop=self.shop, customer=self.customer)
                row = model.objects.create(
                    shop=self.shop, author=self.user, order=order, **fields
                )
                url = reverse(name, args=[row.pk])
                response = self.race(lambda: self.api.patch(url, edit, format='json'))
                self.assertEqual(response.status_code, 404, response.data)
                self.assertFalse(model.objects.filter(pk=row.pk).exists())

    def test_note_moved_to_another_customer_is_not_recreated(self) -> None:
        other = CustomerFactory(shop=self.shop)
        note = Note.objects.create(
            shop=self.shop, author=self.user, customer=self.customer, content='a'
        )
        url = reverse('note-detail', args=[note.pk])
        response = self.race(
            lambda: self.api.patch(url, {'customer': str(other.pk)}, format='json')
        )
        self.assertEqual(response.status_code, 404, response.data)
        self.assertFalse(Note.objects.filter(pk=note.pk).exists())
        self.assertFalse(Note.objects.filter(customer=other).exists())

    def test_document_email_and_link_wait_then_are_refused(self) -> None:
        invoice = issued_invoice(self.shop, customer=self.customer)
        request = {
            'document_kind': 'invoice',
            'document_id': invoice.pk,
            'to': 'client@example.com',
            'reply_to': '',
            'subject': 'Facture',
            'message': 'Bonjour',
            'copy_to_self': False,
        }
        email = self.race(
            lambda: document_email.queue_email(self.shop, self.user, request, None)
        )
        self.assertIsInstance(email, document_email.DocumentEmailError)
        self.assertEqual(email.code, 'customer_erased')
        # Après l'effacement : même refus pour un lien.
        with self.assertRaises(document_link.DocumentLinkError) as refused:
            document_link.create_link(self.shop, self.user, 'invoice', invoice.pk)
        self.assertEqual(refused.exception.code, 'customer_erased')
        self.assertFalse(DocumentEmail.objects.filter(document_id=invoice.pk).exists())
        self.assertFalse(DocumentShareLink.objects.exists())

    def test_loyalty_note_waits_then_is_refused(self) -> None:
        for name, write in (
            ('earn', lambda card: earn_points(card, 5, note='Merci Nadia')),
            (
                'adjust',
                lambda card: adjust_points(
                    card, 5, created_by=self.user, note='Geste Nadia'
                ),
            ),
        ):
            with self.subTest(name):
                self.customer = CustomerFactory(shop=self.shop)
                card = LoyaltyCard.objects.create(
                    shop=self.shop, customer=self.customer
                )
                self.assertIsInstance(self.race(lambda: write(card)), ValueError)
                self.assertFalse(LoyaltyTransaction.objects.filter(card=card).exists())
                card.refresh_from_db()
                self.assertEqual(card.points_balance, 0)

    def test_erasure_waits_for_a_draft_without_deadlock(self) -> None:
        # Ordre inverse : le brouillon tient le client et sa propre ligne ;
        # l'effacement attend le client, sans rien tenir que le brouillon attende.
        draft = drafts.create_draft_invoice(self.shop, {'customer': self.customer.pk})
        results = race_on_lock(
            pause=(drafts, '_apply'),
            save=lambda: drafts.update_draft_invoice(
                draft, {'customer': self.customer.pk}, draft.updated_at
            ),
            issue=self.erase,
        )
        self.assertIsInstance(results['save'], Invoice)
        self.assertIsInstance(results['issue'], erasure.ErasurePlan)
        self.assertFalse(Invoice.objects.filter(pk=draft.pk).exists())
        self.assertIsNotNone(Customer.objects.get(pk=self.customer.pk).erased_at)

    def test_order_only_note_and_reminder_creation_waits_then_is_refused(
        self,
    ) -> None:
        due = (timezone.now() + timedelta(days=1)).isoformat()
        for name, payload, model in (
            ('note-list', {'content': 'À rappeler'}, Note),
            ('reminder-list', {'title': 'Relancer', 'due_at': due}, Reminder),
        ):
            with self.subTest(name):
                self.customer = CustomerFactory(shop=self.shop)
                order = OrderFactory(shop=self.shop, customer=self.customer)
                body = {**payload, 'order': str(order.pk)}
                response = self.race(
                    lambda: self.api.post(reverse(name), body, format='json')
                )
                self.assertEqual(response.status_code, 400, response.data)
                self.assertEqual(
                    response.data['errors'],
                    {'order': ['Le client de cette commande a été effacé.']},
                )
                self.assertFalse(model.objects.filter(order=order).exists())

    def reminder_race(self, method: str, name: str, **fields: object) -> object:
        """Rappel du client supprimé par l'effacement pendant `method` sur `name`."""
        reminder = Reminder.objects.create(
            shop=self.shop,
            author=self.user,
            customer=self.customer,
            title='Relancer',
            due_at=timezone.now() + timedelta(days=1),
            **fields,
        )
        url = reverse(name, args=[reminder.pk])
        response = self.race(lambda: getattr(self.api, method)(url))
        self.assertFalse(Reminder.objects.filter(pk=reminder.pk).exists())
        # Même réponse qu'un id inconnu.
        unknown = reverse(name, args=['00000000-0000-0000-0000-000000000000'])
        expected = getattr(self.api, method)(unknown)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data, expected.data)
        return response

    def test_reminder_done_on_a_deleted_reminder_is_not_found(self) -> None:
        self.reminder_race('post', 'reminder-done')

    def test_reminder_reopen_on_a_deleted_reminder_is_not_found(self) -> None:
        self.reminder_race('post', 'reminder-reopen', status='done')

    def test_reminder_delete_on_a_deleted_reminder_is_not_found(self) -> None:
        # Rappel automatique : sa suppression l'écrit (`dismissed`).
        self.reminder_race(
            'delete', 'reminder-detail', is_automatic=True, auto_key='unpaid:1'
        )
