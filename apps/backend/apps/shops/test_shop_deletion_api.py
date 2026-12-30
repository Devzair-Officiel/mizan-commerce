"""Suppression depuis les Paramètres : droits, confirmation, actions suspendues,
annulation, e-mails au propriétaire. L'exécution est dans `test_shop_deletion`."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from unittest import mock

from django.core import mail
from django.core.cache import caches
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.factories import UserFactory
from apps.core.testing import run_while_paused
from apps.subscriptions import stripe_billing
from apps.subscriptions.factories import SubscriptionPlanFactory
from apps.subscriptions.models import Subscription
from apps.subscriptions.stripe_fakes import subscription_data

from . import services, shop_deletion, shop_deletion_run
from .deletion_guard import ShopBusy, ShopDeletionPending
from .models import DataRequest, ShopMember
from .shop_deletion import cancel_shop_deletion, request_shop_deletion
from .shop_deletion_owner import send_owner_notices
from .shop_deletion_run import run_deletions
from .test_shop_deletion import SUPPORT, DeletionMixin

Status = DataRequest.Status
PASSWORD = 'StrongPass123!'
URL = reverse('shop-deletion')
CANCEL_URL = reverse('shop-deletion-cancel')
SUSPENDED = {
    'subscription-checkout': {'plan': 'solo', 'interval': 'month'},
    'subscription-resume': {},
    'subscription-portal': {},
    'subscription-change': {'plan_code': 'free'},
    'subscription-scheduled-change-cancel': {},
}


class ApiMixin(DeletionMixin):
    def setUp(self) -> None:
        super().setUp()
        caches['throttle'].clear()
        self.data = self._populate('A')
        self.shop, self.owner = self.data['shop'], self.data['owner']
        self.owner.set_password(PASSWORD)
        self.owner.save()
        self.client = self._client(self.owner)

    def _client(self, user: Any) -> APIClient:
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def _body(self, **changes: Any) -> dict[str, Any]:
        return {'shop_name': self.shop.name, 'password': PASSWORD, **changes}

    def _post(self, **changes: Any) -> Any:
        return self.client.post(URL, self._body(**changes), format='json')

    def _member(self, role: str) -> APIClient:
        user = UserFactory()
        ShopMember.objects.create(shop=self.shop, user=user, role=role)
        return self._client(user)

    def _refused(self, response: Any, code: str, status: int = 409) -> None:
        self.assertEqual(
            (response.status_code, response.json()['code']), (status, code)
        )


class RequestApiTest(ApiMixin, TestCase):
    def test_request_then_state_then_cancel(self) -> None:
        self.assertIsNone(self.client.get(URL).json()['deletion'])
        self.assertEqual(self._post().status_code, 201)
        state = self.client.get(URL).json()
        self.assertEqual(state['deletion']['status'], 'scheduled')
        self.assertFalse(state['deletion']['overdue'])
        self._refused(self._post(), 'deletion_in_progress')
        cancelled = self.client.post(CANCEL_URL)
        self.assertEqual(cancelled.json(), {'subscription_stopped': False})
        self.assertIsNone(self.client.get(URL).json()['deletion'])
        self._refused(self.client.post(CANCEL_URL), 'nothing_to_cancel')

    def test_name_and_password_are_both_checked(self) -> None:
        for changes, field in (
            ({'shop_name': 'Autre boutique'}, 'shop_name'),
            ({'shop_name': ''}, 'shop_name'),
            ({'password': 'faux'}, 'password'),
        ):
            with self.subTest(changes):
                response = self._post(**changes)
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json()['errors'])
        self.assertFalse(DataRequest.objects.exists())
        typed = f'  {self.shop.name.upper()} '
        self.assertEqual(self._post(shop_name=typed).status_code, 201)

    def test_members_see_the_banner_but_do_not_act(self) -> None:
        request_shop_deletion(self.shop.pk, self.owner)
        for role in ('admin', 'staff'):
            with self.subTest(role):
                client = self._member(role)
                state = client.get(URL).json()
                self.assertEqual(state['deletion']['status'], 'scheduled')
                self.assertIsNone(state['subscription'])
                self.assertEqual(client.post(URL, self._body()).status_code, 403)
                self.assertEqual(client.post(CANCEL_URL).status_code, 403)
        self.assertEqual(APIClient().get(URL).status_code, 401)

    def test_another_shop_is_neither_seen_nor_touched(self) -> None:
        request_shop_deletion(self.shop.pk, self.owner)
        other = self._client(self._populate('B')['owner'])
        self.assertIsNone(other.get(URL).json()['deletion'])
        self._refused(other.post(CANCEL_URL), 'nothing_to_cancel')
        self.assertEqual(DataRequest.objects.get().status, Status.SCHEDULED)

    def test_switched_off_refuses_requests_but_not_the_cancellation(self) -> None:
        request_shop_deletion(self.shop.pk, self.owner)
        with override_settings(SHOP_DELETION_ENABLED=False):
            state = self.client.get(URL).json()
            self.assertFalse(state['enabled'])
            self.assertEqual(state['deletion']['status'], 'scheduled')
            self.assertEqual(self.client.post(CANCEL_URL).status_code, 200)
            self._refused(self._post(), 'deletion_disabled')

    def test_running_subscription_blocks(self) -> None:
        self._subscribe(
            self.data, timezone.now() + timedelta(days=20), cancel_at_period_end=False
        )
        Subscription.objects.update(cancel_at_period_end=False)
        self.assertTrue(self.client.get(URL).json()['subscription']['blocked'])
        self._refused(self._post(), 'subscription_active')

    def test_waiver_is_for_the_date_shown(self) -> None:
        end = timezone.now().replace(microsecond=0) + timedelta(days=20)
        self._subscribe(self.data, end)
        shown = self.client.get(URL).json()['subscription']['paid_until']
        self._refused(self._post(), 'waiver_required')
        before = (end - timedelta(days=1)).isoformat()
        self._refused(self._post(waived_until=before), 'waiver_required')
        self.assertEqual(self._post(waived_until=shown).status_code, 201)
        self.assertEqual(DataRequest.objects.get().waived_until, end)

    def test_open_checkouts_are_expired(self) -> None:
        Subscription.objects.filter(shop=self.shop).update(stripe_customer_id='cus_1')
        self.stripe.checkout.sessions.put('cs_1', 'cus_1')
        self.stripe.checkout.sessions.put('cs_other', 'cus_2')
        self.assertEqual(self._post().status_code, 201)
        self.assertEqual(self.stripe.checkout.sessions.expired, ['cs_1'])

    def test_payment_just_finished_is_seen_without_its_webhook(self) -> None:
        plan = SubscriptionPlanFactory(stripe_price_id='price_test')
        Subscription.objects.filter(shop=self.shop).update(stripe_customer_id='cus_1')
        self.stripe.put_subscription(
            subscription_data('sub_new', 'cus_1', price=plan.stripe_price_id)
        )
        self._refused(self._post(), 'subscription_active')
        self.assertFalse(DataRequest.objects.exists())

    def test_stripe_down_refuses(self) -> None:
        Subscription.objects.filter(shop=self.shop).update(stripe_customer_id='cus_1')
        with override_settings(STRIPE_SECRET_KEY=''):
            self._refused(self._post(), 'payment_unavailable', 503)
        self.assertFalse(DataRequest.objects.exists())


class SuspendedActionsTest(ApiMixin, TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.end = timezone.now().replace(microsecond=0) + timedelta(days=20)
        self._subscribe(self.data, self.end)
        request_shop_deletion(self.shop.pk, self.owner, waived_until=self.end)

    def test_payment_resume_change_and_portal_are_refused(self) -> None:
        paid = {'plan': 'boutique', 'interval': 'month'}
        for name, body in [*SUSPENDED.items(), ('subscription-change', paid)]:
            with self.subTest(name, body=body):
                response = self.client.post(reverse(name), body, format='json')
                self._refused(response, 'shop_deletion_pending')
        self.assertTrue(
            self.stripe.subscriptions.items['sub_1']['cancel_at_period_end']
        )

    def test_member_is_refused(self) -> None:
        with self.assertRaises(ShopDeletionPending):
            _add_member(self.shop)

    def test_everything_reopens_after_the_cancellation(self) -> None:
        cancel_shop_deletion(self.shop.pk, self.owner)
        response = self.client.post(reverse('subscription-resume'))
        self.assertEqual(response.status_code, 200)

    def test_other_shop_is_not_suspended(self) -> None:
        self.assertIsNotNone(_add_member(self._populate('B')['shop']))


class OwnerNoticeTest(ApiMixin, TestCase):
    def _body_of(self, count: int) -> str:
        send_owner_notices()
        sent = self._mails(self.owner.email)
        self.assertEqual(len(sent), count)
        return sent[-1].body if sent else ''

    def test_request_reminder_and_cancellation_once_each(self) -> None:
        request = request_shop_deletion(self.shop.pk, self.owner)
        body = self._body_of(1)
        self.assertIn(self.shop.name, body)
        self.assertIn('/settings/data', body)
        self._body_of(1)
        run_deletions(request.due_at - timedelta(hours=25))
        self._body_of(1)
        for hours in (23, 22):
            run_deletions(request.due_at - timedelta(hours=hours))
            self._body_of(2)
        cancel_shop_deletion(self.shop.pk, self.owner)
        self.assertIn(self.shop.name, self._body_of(3))
        self.assertFalse(self._mails(SUPPORT))

    def test_failed_email_is_sent_again(self) -> None:
        request_shop_deletion(self.shop.pk, self.owner)
        with override_settings(EMAIL_BACKEND='inexistant'):
            self.assertEqual(send_owner_notices(), 0)
        self._body_of(1)

    def test_cancelled_before_its_email_only_sends_the_cancellation(self) -> None:
        request_shop_deletion(self.shop.pk, self.owner)
        cancel_shop_deletion(self.shop.pk, self.owner)
        self._body_of(1)

    def test_languages_and_shop_time(self) -> None:
        for language, words in {'fr': 'programmée', 'ar': 'scheduled'}.items():
            with self.subTest(language):
                mail.outbox.clear()
                type(self.owner).objects.filter(pk=self.owner.pk).update(
                    language=language
                )
                request_shop_deletion(self.shop.pk, self.owner)
                body = self._body_of(1)
                self.assertIn(words, mail.outbox[0].subject)
                self.assertIn(f'({self.shop.timezone})', body)
                self.assertNotIn('{', body)
                cancel_shop_deletion(self.shop.pk, self.owner)
                self._body_of(2)

    def test_cancellation_reminds_that_the_subscription_still_ends(self) -> None:
        end = timezone.now().replace(microsecond=0) + timedelta(days=20)
        self._subscribe(self.data, end)
        request_shop_deletion(self.shop.pk, self.owner, waived_until=end)
        cancel_shop_deletion(self.shop.pk, self.owner)
        self.assertIn('reste résilié', self._body_of(1))

    def test_cancellation_after_the_subscription_was_stopped(self) -> None:
        end = timezone.now().replace(microsecond=0) + timedelta(days=20)
        self._subscribe(self.data, end)
        self._due(self.data, waived_until=end)
        self._stop_then_postpone()
        state = self.client.get(URL).json()['deletion']
        self.assertTrue(state['subscription_stopped'] and state['overdue'])
        response = self.client.post(CANCEL_URL)
        self.assertEqual(response.json(), {'subscription_stopped': True})
        body = self._body_of(1)
        self.assertIn('avait déjà été arrêté', body)
        self.assertNotIn('reste résilié', body)
        run_deletions()
        report = self._mails(SUPPORT)[-1]
        self.assertIn('annulée', report.subject)
        self.assertIn('ATTENTION', report.body)
        self.assertTrue(self._exists(self.data))

    def _stop_then_postpone(self) -> None:
        """Interrupteur coupé entre l'arrêt chez Stripe et la suppression."""
        with mock.patch.object(
            shop_deletion_run, 'is_enabled', side_effect=[True, False, True]
        ):
            self.assertEqual(run_deletions(), 0)
        self.assertEqual(DataRequest.objects.get().status, Status.SCHEDULED)
        mail.outbox.clear()


class RaceTest(ApiMixin, TransactionTestCase):
    """Demande et action suspendue au même instant : jamais les deux."""

    serialized_rollback = True

    def _request(self) -> str:
        try:
            request_shop_deletion(self.shop.pk, self.owner)
        except ShopBusy:
            return 'busy'
        return 'requested'

    def _add(self) -> str:
        try:
            _add_member(self.shop)
        except (ShopBusy, ShopDeletionPending) as exc:
            return exc.default_code
        return 'added'

    def _pay(self) -> str:
        try:
            stripe_billing.create_checkout_session(
                self.shop, self.owner, self.plan.code, 'month'
            )
        except (ShopBusy, ShopDeletionPending) as exc:
            return exc.default_code
        return 'paying'

    def test_member_being_added_refuses_the_request(self) -> None:
        results = run_while_paused(
            (services, 'enforce_member_limit'), self._add, self._request
        )
        self.assertEqual(results, {'held': 'added', 'other': 'busy'})

    def test_request_being_made_refuses_the_member(self) -> None:
        results = run_while_paused(
            (shop_deletion, '_schedule'), self._request, self._add
        )
        self.assertEqual(results, {'held': 'requested', 'other': 'shop_busy'})
        self.assertEqual(self._add(), 'shop_deletion_pending')

    def test_payment_being_opened_refuses_the_request(self) -> None:
        self.plan = SubscriptionPlanFactory(stripe_price_id='price_test')
        results = run_while_paused(
            (stripe_billing, '_checkout_params'), self._pay, self._request
        )
        self.assertEqual(results, {'held': 'paying', 'other': 'busy'})

    def test_request_being_made_refuses_the_payment(self) -> None:
        self.plan = SubscriptionPlanFactory(stripe_price_id='price_test')
        results = run_while_paused(
            (shop_deletion, '_schedule'), self._request, self._pay
        )
        self.assertEqual(results, {'held': 'requested', 'other': 'shop_busy'})
        self.assertEqual(self._pay(), 'shop_deletion_pending')


def _add_member(shop: Any) -> ShopMember:
    return services.create_staff_member(
        shop=shop,
        email=UserFactory.build().email,
        full_name='Nouveau membre',
        phone='',
        password=PASSWORD,
        permissions=[],
    )
