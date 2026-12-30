"""Suppression différée d'une boutique : demande, contrôles, exécution, e-mails.

Worker tué et courses entre transactions : `test_shop_deletion_worker`.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from io import StringIO
from types import SimpleNamespace
from typing import Any
from unittest import mock

import stripe
from django.apps import apps
from django.conf import settings
from django.core import mail
from django.core.management import CommandError, call_command
from django.db import DatabaseError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.factories import UserFactory
from apps.accounts.models import User
from apps.core.models import AuditLog
from apps.core.testing import FakeBucket
from apps.core.wal_archiving import ArchiverState
from apps.products.models import ProductImage
from apps.public_pages.factories import PublicCatalogVisibilityFactory
from apps.subscriptions.models import Subscription
from apps.subscriptions.stripe_closure import ClosureRefused
from apps.subscriptions.stripe_fakes import (
    FAKE_KEY,
    FakeStripeClient,
    subscription_data,
)

from . import data_removal, shop_deletion_run
from .data_requests import purge
from .factories import DataRequestFactory, ShopDeletionFactory
from .models import DataRequest, Shop, ShopMember
from .shop_deletion import (
    DeletionDisabled,
    DeletionInProgress,
    NotShopOwner,
    WaiverRequired,
    cancel_shop_deletion,
    request_shop_deletion,
)
from .shop_deletion_notices import support_report
from .shop_deletion_run import run_deletions
from .tasks import run_shop_deletions, send_shop_deletion_notices
from .test_data_removal import populate_shop

Status = DataRequest.Status
WAL = '0000000100000000000000{:02X}'
SUPPORT = settings.SUPPORT_EMAIL


class DeletionMixin:
    """Interrupteur actif, archivage à jour, bucket et Stripe en mémoire."""

    def setUp(self) -> None:
        super().setUp()
        self.bucket = FakeBucket()
        self.stripe = FakeStripeClient()
        self.archiver = ArchiverState(True, WAL.format(5), WAL.format(5), False)
        overrides = override_settings(
            SHOP_DELETION_ENABLED=True,
            AWS_S3_ENDPOINT_URL='https://s3.test',
            AWS_ACCESS_KEY_ID='test',
            STRIPE_SECRET_KEY=FAKE_KEY,
        )
        overrides.enable()
        self.addCleanup(overrides.disable)
        state = 'archiver_state'
        for target, value in {
            'apps.core.storage._get_s3_client': lambda: self.bucket,
            'apps.subscriptions.stripe_closure.get_client': lambda: self.stripe,
            'apps.subscriptions.stripe_billing.get_client': lambda: self.stripe,
            f'apps.shops.shop_deletion_checks.{state}': lambda: self.archiver,
            f'apps.shops.shop_deletion_run.{state}': lambda: self.archiver,
        }.items():
            patcher = mock.patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        # Courtier hors jeu : les e-mails partent au passage de `run_deletions`.
        patcher = mock.patch.object(send_shop_deletion_notices, 'delay')
        patcher.start()
        self.addCleanup(patcher.stop)

    def _populate(self, tag: str) -> dict[str, Any]:
        """Boutique complète, avec ses fichiers et un orphelin dans le bucket."""
        data = populate_shop(tag)
        keys = data_removal.known_files(data['shop'].pk).keys
        for key in [*keys, f'products/{data["shop"].pk}/orphelin.jpg']:
            self.bucket.objects[key] = b'x'
        return data

    def _due(self, data: dict[str, Any], **fields: Any) -> DataRequest:
        """Demande échue, témoin d'archivage déjà vérifiable."""
        defaults = {'wal_witness': WAL.format(4), 'wal_witness_at': timezone.now()}
        return ShopDeletionFactory(
            shop_id=data['shop'].pk,
            requester_id=data['owner'].pk,
            **{**defaults, **fields},
        )

    def _state(self, request: DataRequest) -> tuple[str, str]:
        request.refresh_from_db()
        return request.status, request.error_code

    def _exists(self, data: dict[str, Any]) -> bool:
        return Shop.objects.filter(pk=data['shop'].pk).exists()

    def _subscribe(
        self, data: dict[str, Any], end: datetime, **remote: Any
    ) -> Subscription:
        """Abonnement résilié, payé jusqu'à `end`, chez nous et chez Stripe."""
        Subscription.objects.filter(shop=data['shop']).update(
            stripe_customer_id='cus_1',
            stripe_subscription_id='sub_1',
            current_period_end=end,
            cancel_at_period_end=True,
        )
        fields = {'cancel_at_period_end': True, **remote}
        period = ((int(end.timestamp()) - 86_400, int(end.timestamp())),)
        self.stripe.put_subscription(
            subscription_data('sub_1', 'cus_1', periods=period, **fields)
        )
        return Subscription.objects.get(shop=data['shop'])

    def _mails(self, address: str) -> list[Any]:
        return [message for message in mail.outbox if message.to == [address]]


def snapshot() -> dict[str, list[dict[str, Any]]]:
    """Toutes les lignes de toutes les tables, sauf les demandes."""
    return {
        model._meta.label: list(model._base_manager.order_by('pk').values())
        for model in apps.get_models(include_auto_created=True)
        if model._meta.managed and model is not DataRequest
    }


class RequestTest(DeletionMixin, TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.data = self._populate('A')
        self.shop, self.owner = self.data['shop'], self.data['owner']

    def test_request_is_due_in_seven_days_and_logged(self) -> None:
        request = request_shop_deletion(self.shop.pk, self.owner)
        self.assertEqual(request.status, Status.SCHEDULED)
        delay = request.due_at - request.created_at
        self.assertLess(abs(delay - timedelta(days=7)), timedelta(minutes=1))
        log = AuditLog.objects.get(action='shop_deletion_requested')
        self.assertEqual((log.shop_id, log.user_id), (self.shop.pk, self.owner.pk))
        self.assertEqual(run_deletions(), 0)
        self.assertEqual(self._state(request), (Status.SCHEDULED, ''))

    def test_second_request_is_refused(self) -> None:
        request_shop_deletion(self.shop.pk, self.owner)
        with self.assertRaises(DeletionInProgress):
            request_shop_deletion(self.shop.pk, self.owner)

    def test_only_the_owner_requests_or_cancels(self) -> None:
        other = self._populate('B')
        admin = UserFactory()
        ShopMember.objects.create(shop=self.shop, user=admin, role='admin')
        request = request_shop_deletion(self.shop.pk, self.owner)
        for user in (admin, other['owner']):
            with self.assertRaises(NotShopOwner):
                request_shop_deletion(self.shop.pk, user)
            with self.assertRaises(NotShopOwner):
                cancel_shop_deletion(self.shop.pk, user)
        self.assertFalse(cancel_shop_deletion(other['shop'].pk, other['owner']))
        self.assertEqual(self._state(request)[0], Status.SCHEDULED)

    def test_switched_off_cancels_but_refuses_new_requests(self) -> None:
        request = request_shop_deletion(self.shop.pk, self.owner)
        overrides = override_settings(SHOP_DELETION_ENABLED=False)
        overrides.enable()
        self.addCleanup(overrides.disable)
        self.assertTrue(cancel_shop_deletion(self.shop.pk, self.owner))
        self.assertFalse(cancel_shop_deletion(self.shop.pk, self.owner))
        self.assertEqual(self._state(request)[0], Status.CANCELLED)
        self.assertIsNotNone(request.finished_at)
        self.assertTrue(AuditLog.objects.filter(action='shop_deletion_cancelled'))
        with self.assertRaises(DeletionDisabled):
            request_shop_deletion(self.shop.pk, self.owner)
        self.assertEqual(DataRequest.objects.count(), 1)

    def test_cancelled_request_never_runs(self) -> None:
        request = self._due(self.data)
        self.assertTrue(cancel_shop_deletion(self.shop.pk, self.owner))
        self.assertEqual(run_deletions(), 0)
        self.assertEqual(self._state(request)[0], Status.CANCELLED)
        self.assertTrue(self._exists(self.data))

    def test_running_subscription_refuses_the_request(self) -> None:
        self._subscribe(self.data, timezone.now() + timedelta(days=20))
        Subscription.objects.update(cancel_at_period_end=False)
        with self.assertRaises(ClosureRefused):
            request_shop_deletion(self.shop.pk, self.owner)
        self.assertFalse(DataRequest.objects.exists())

    def test_paid_period_needs_a_dated_waiver(self) -> None:
        end = timezone.now().replace(microsecond=0) + timedelta(days=20)
        self._subscribe(self.data, end)
        with self.assertRaises(WaiverRequired) as caught:
            request_shop_deletion(self.shop.pk, self.owner)
        self.assertEqual(caught.exception.paid_until, end)
        request = request_shop_deletion(
            self.shop.pk, self.owner, waived_until=end
        )
        self.assertEqual(request.waived_until, end)
        self.assertIsNotNone(request.waived_at)

    def test_no_waiver_when_the_period_ends_before(self) -> None:
        end = timezone.now() + timedelta(days=3)
        self._subscribe(self.data, end)
        request = request_shop_deletion(
            self.shop.pk, self.owner, waived_until=end
        )
        self.assertIsNone(request.waived_at)


class RunTest(DeletionMixin, TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.data = self._populate('A')
        self.shop, self.owner = self.data['shop'], self.data['owner']

    def _refused(self, request: DataRequest, code: str) -> None:
        self.assertEqual(run_deletions(), 0)
        self.assertEqual(self._state(request), (Status.FAILED, code))
        self.assertTrue(self._exists(self.data))

    def _postponed(self, request: DataRequest, code: str) -> None:
        self.assertEqual(run_deletions(), 0)
        self.assertEqual(self._state(request), (Status.SCHEDULED, code))
        self.assertIsNotNone(request.postponed_since)
        self.assertTrue(self._exists(self.data))

    def test_deletes_rows_then_files_then_completes(self) -> None:
        page = str(self.data['page'].pk)
        request = self._due(self.data)
        files = len(self.bucket.objects)
        self.assertEqual(run_deletions(), 1)
        self.assertEqual(self._state(request), (Status.CLEANING, ''))
        self.assertFalse(self._exists(self.data))
        self.assertEqual(self.bucket.objects, {})
        self.assertEqual((request.page_ids, request.file_count), ([page], files))
        # Envoi de fichier fini après la suppression : repris.
        self.bucket.objects[f'shops/{self.shop.pk}/tard.png'] = b'x'
        later = timezone.now() + timedelta(minutes=15)
        run_deletions(later)
        self.assertEqual(self._state(request)[0], Status.CLEANING)
        self.assertEqual(self.bucket.objects, {})
        run_deletions(later)
        self.assertEqual(self._state(request)[0], Status.COMPLETED)
        self.assertEqual(request.file_count, files + 1)
        self.assertGreater(request.row_count, 0)
        self.assertEqual(run_deletions(later), 0)

    def test_stubborn_file_keeps_cleaning(self) -> None:
        request = self._due(self.data)
        self.bucket.broken = {'delete_object'}
        run_deletions()
        later = timezone.now() + timedelta(minutes=15)
        run_deletions(later)
        self.assertEqual(self._state(request)[0], Status.CLEANING)
        self.bucket.broken = {'list_objects_v2'}
        run_deletions(later)
        self.assertEqual(self._state(request)[0], Status.CLEANING)
        self.bucket.broken = set()
        run_deletions(later)
        run_deletions(later)
        self.assertEqual(self._state(request)[0], Status.COMPLETED)
        self.assertEqual(self.bucket.objects, {})

    # ── Refus définitifs ────────────────────────────────────────────────────

    def test_former_owner_is_refused(self) -> None:
        request = self._due(self.data)
        new_owner = UserFactory(email='new@example.com')
        self.shop.members.update(role=ShopMember.ROLE_ADMIN)
        ShopMember.objects.create(shop=self.shop, user=new_owner, role='owner')
        self._refused(request, 'not_owner')
        self.assertEqual(len(self._mails('new@example.com')), 1)
        self.assertEqual(self._mails(self.owner.email), [])

    def test_missing_shop_is_refused(self) -> None:
        request = ShopDeletionFactory()
        run_deletions()
        self.assertEqual(self._state(request), (Status.FAILED, 'shop_missing'))

    def test_staff_account_is_refused(self) -> None:
        request = self._due(self.data)
        User.objects.filter(pk=self.owner.pk).update(is_staff=True)
        self._refused(request, 'staff_account')

    def test_file_outside_the_shop_prefixes_is_refused(self) -> None:
        other = self._populate('B')
        foreign = f'products/{other["shop"].pk}/orphelin.jpg'
        ProductImage.objects.filter(shop=self.shop).update(object_key=foreign)
        self._refused(self._due(self.data), 'foreign_file')
        self.assertIn(foreign, self.bucket.objects)

    # ── Reports ─────────────────────────────────────────────────────────────

    def test_running_export_postpones(self) -> None:
        request = self._due(self.data)
        export = DataRequestFactory(shop_id=self.shop.pk, status=Status.RUNNING)
        self._postponed(request, 'export_running')
        DataRequest.objects.filter(pk=export.pk).update(status=Status.FAILED)
        self.assertEqual(run_deletions(), 1)

    def test_unreadable_bucket_postpones(self) -> None:
        self.bucket.broken = {'list_objects_v2'}
        self._postponed(self._due(self.data), 'storage_unavailable')
        with override_settings(AWS_S3_ENDPOINT_URL=''):
            run_deletions()
        self.assertTrue(self._exists(self.data))

    def test_first_pass_notes_a_witness_and_waits_for_its_archive(self) -> None:
        request = self._due(self.data, wal_witness='', wal_witness_at=None)
        self.archiver = ArchiverState(True, WAL.format(6), WAL.format(5), False)
        self._postponed(request, 'archiving_late')
        self.assertEqual(request.wal_witness, WAL.format(6))
        self.archiver = ArchiverState(True, WAL.format(7), WAL.format(6), False)
        self.assertEqual(run_deletions(timezone.now() + timedelta(minutes=15)), 1)

    def test_archiving_problems_postpone(self) -> None:
        request = self._due(self.data)
        cases = {
            'archiving_disabled': ArchiverState(False, WAL.format(5), '', False),
            'archiving_late': ArchiverState(True, WAL.format(5), WAL.format(5), True),
        }
        for code, self.archiver in cases.items():
            with self.subTest(code):
                self._postponed(request, code)

    def test_old_witness_is_replaced(self) -> None:
        old = timezone.now() - timedelta(hours=2)
        request = self._due(self.data, wal_witness_at=old)
        self.archiver = ArchiverState(True, WAL.format(9), WAL.format(8), False)
        self._postponed(request, 'archiving_late')
        self.assertEqual(request.wal_witness, WAL.format(9))

    def test_unexpected_error_postpones_without_personal_data(self) -> None:
        request = self._due(self.data)
        secret = f'Key (email)=({self.owner.email}) already exists'
        with (
            mock.patch.object(
                shop_deletion_run, 'delete_rows', side_effect=DatabaseError(secret)
            ),
            self.assertLogs('apps.shops', 'WARNING') as logs,
        ):
            self._postponed(request, 'unexpected_error')
        text = '\n'.join(logs.output)
        self.assertIn('DatabaseError', text)
        self.assertNotIn(self.owner.email, text)

    def test_blocked_request_does_not_hold_back_the_others(self) -> None:
        other = self._populate('B')
        blocked, ready = self._due(self.data), self._due(other)
        DataRequestFactory(shop_id=self.shop.pk, status=Status.RUNNING)
        self.assertEqual(run_deletions(), 1)
        self.assertEqual(self._state(blocked)[1], 'export_running')
        self.assertEqual(self._state(ready)[0], Status.CLEANING)

    # ── Interrupteur ────────────────────────────────────────────────────────

    def test_switched_off_nothing_runs_and_support_is_told_once_a_day(self) -> None:
        request = self._due(self.data)
        cleaning = ShopDeletionFactory(
            status=Status.CLEANING, deleted_at=timezone.now()
        )
        leftover = f'shops/{cleaning.shop_id}/reste.png'
        self.bucket.objects[leftover] = b'x'
        start = timezone.now()
        with override_settings(SHOP_DELETION_ENABLED=False):
            for minutes in (0, 15, 23 * 60):
                self.assertEqual(run_deletions(start + timedelta(minutes=minutes)), 0)
            self.assertEqual(len(self._mails(SUPPORT)), 1)
            run_deletions(start + timedelta(hours=25))
        self.assertEqual(len(self._mails(SUPPORT)), 2)
        body = self._mails(SUPPORT)[0].body
        self.assertIn('SHOP_DELETION_ENABLED', body)
        self.assertIn(str(request.pk), body)
        self.assertNotIn(self.shop.name, body)
        self.assertEqual(self._state(request), (Status.SCHEDULED, ''))
        self.assertTrue(self._exists(self.data))
        self.assertIn(leftover, self.bucket.objects)

    def test_switched_off_before_due_date_is_silent(self) -> None:
        self._due(self.data, due_at=timezone.now() + timedelta(days=2))
        with override_settings(SHOP_DELETION_ENABLED=False):
            run_deletions()
        self.assertEqual(mail.outbox, [])

    def test_switch_is_read_again_inside_the_transaction(self) -> None:
        request = self._due(self.data)
        with mock.patch.object(
            shop_deletion_run, 'is_enabled', side_effect=[True, False, False]
        ):
            self._postponed(request, 'disabled')

    def test_beat_runs_the_task(self) -> None:
        entry = settings.CELERY_BEAT_SCHEDULE['shops-run-deletions']
        self.assertEqual(entry['task'], run_shop_deletions.name)
        self._due(self.data)
        self.assertEqual(run_shop_deletions.apply().get(), 1)

    def test_only_the_exact_value_true_enables(self) -> None:
        for value in (False, None, 'true', 'false', 1):
            with override_settings(SHOP_DELETION_ENABLED=value):
                self.assertFalse(shop_deletion_run.is_enabled())


class StripeTest(DeletionMixin, TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.data = self._populate('A')
        self.shop, self.owner = self.data['shop'], self.data['owner']
        self.end = timezone.now().replace(microsecond=0) + timedelta(days=20)

    def _waived(self, **fields: Any) -> DataRequest:
        waiver = {'waived_at': timezone.now(), 'waived_until': self.end}
        return self._due(self.data, **{**waiver, **fields})

    def test_waived_subscription_is_stopped_before_deletion(self) -> None:
        self._subscribe(self.data, self.end)
        self.stripe.checkout.sessions.put('cs_1', 'cus_1')
        self.stripe.checkout.sessions.put('cs_autre', 'cus_2')
        request = self._waived()
        self.assertEqual(run_deletions(), 1)
        ((remote, params, options),) = self.stripe.subscriptions.cancel_calls
        self.assertEqual(remote, 'sub_1')
        self.assertEqual(params, {'invoice_now': False, 'prorate': False})
        self.assertIn(str(request.pk), options['idempotency_key'])
        self.assertEqual(self.stripe.checkout.sessions.expired, ['cs_1'])
        self._state(request)
        self.assertIsNotNone(request.subscription_stopped_at)
        self.assertIn('prélevé', self._mails(self.owner.email)[0].body)

    def test_refusals_leave_the_subscription_alone(self) -> None:
        cases: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
            'subscription_active': ({'cancel_at_period_end': False}, {}),
            'waiver_missing': ({}, {'waived_until': None}),
            'period_extended': ({}, {'waived_until': self.end - timedelta(days=1)}),
        }
        for code, (remote, fields) in cases.items():
            with self.subTest(code):
                self._subscribe(self.data, self.end, **remote)
                request = self._waived(**fields)
                self.assertEqual(run_deletions(), 0)
                self.assertEqual(self._state(request), (Status.FAILED, code))
                self.assertIn('Résiliez', self._mails(self.owner.email)[-1].body)
        self.assertEqual(self.stripe.subscriptions.cancels, [])
        self.assertTrue(self._exists(self.data))

    def test_second_unknown_subscription_is_refused(self) -> None:
        self._subscribe(self.data, self.end)
        self.stripe.put_subscription(subscription_data('sub_2', 'cus_1'))
        request = self._waived()
        run_deletions()
        self.assertEqual(self._state(request), (Status.FAILED, 'subscription_active'))
        self.assertEqual(self.stripe.subscriptions.cancels, [])

    def test_unsettled_or_unreachable_postpones(self) -> None:
        self._subscribe(self.data, self.end, status='past_due')
        request = self._waived()
        run_deletions()
        self.assertEqual(self._state(request), (Status.SCHEDULED, 'payment_pending'))
        self.stripe.checkout.sessions.error = stripe.APIConnectionError('panne')
        run_deletions()
        self.assertEqual(self._state(request), (Status.SCHEDULED, 'stripe_unavailable'))

    def test_archiving_is_proven_before_touching_stripe(self) -> None:
        self._subscribe(self.data, self.end)
        self.archiver = ArchiverState(False, WAL.format(5), '', False)
        self._waived()
        run_deletions()
        self.assertEqual(self.stripe.subscriptions.cancels, [])

    def test_failure_after_the_stop_is_told_to_owner_and_support(self) -> None:
        self._subscribe(self.data, self.end)
        request = self._waived()
        refusal = data_removal.ShopRemovalRefused('non', 'row_mismatch')
        with mock.patch.object(shop_deletion_run, 'delete_rows', side_effect=refusal):
            run_deletions()
        self.assertEqual(self._state(request), (Status.FAILED, 'row_mismatch'))
        self.assertTrue(self._exists(self.data))
        owner, support = self._mails(self.owner.email), self._mails(SUPPORT)
        self.assertIn('a déjà été arrêté', owner[0].body)
        self.assertIn('ATTENTION', support[0].body)
        self.assertNotIn(self.owner.email, support[0].body)

    def test_stop_forgotten_by_a_dead_worker_is_found_again(self) -> None:
        self._subscribe(self.data, self.end)
        request = self._waived()
        with mock.patch.object(
            shop_deletion_run, 'stopped_at', side_effect=DatabaseError
        ):
            run_deletions()
        self._state(request)
        self.assertIsNone(request.subscription_stopped_at)
        self.shop.members.update(role=ShopMember.ROLE_ADMIN)
        run_deletions()
        self.assertEqual(self._state(request), (Status.FAILED, 'not_owner'))
        self.assertIsNotNone(request.subscription_stopped_at)


class IsolationTest(DeletionMixin, TestCase):
    """Une suppression rend la base et le bucket tels qu'avant la boutique."""

    def _twin_shops(self) -> tuple[dict[str, Any], dict[str, Any], User]:
        b = self._populate('B')
        shared = UserFactory(email='shared@example.com')
        ShopMember.objects.create(shop=b['shop'], user=shared, role='staff')
        self.before = snapshot(), dict(self.bucket.objects)
        a = self._populate('A')
        ShopMember.objects.create(shop=a['shop'], user=shared, role='staff')
        for key in ('customer', 'product'):
            model = type(a[key])
            model.objects.filter(pk=a[key].pk).update(name=b[key].name)
        Shop.objects.filter(pk=a['shop'].pk).update(name=b['shop'].name)
        return a, b, shared

    def test_every_table_and_file_of_the_other_shop_is_untouched(self) -> None:
        a, _b, _shared = self._twin_shops()
        self.assertNotEqual(snapshot(), self.before[0])
        self._due(a)
        self.assertEqual(run_deletions(), 1)
        after = snapshot()
        for label, rows in self.before[0].items():
            self.assertEqual(after[label], rows, label)
        self.assertEqual(self.bucket.objects, self.before[1])

    def _assert_untouched(self, a: dict[str, Any]) -> None:
        """La suppression de A est refusée, et rien n'a bougé nulle part."""
        full, files = snapshot(), dict(self.bucket.objects)
        request = self._due(a)
        self.assertEqual(run_deletions(), 0)
        self.assertEqual(self._state(request), (Status.FAILED, 'row_mismatch'))
        self.assertEqual(snapshot(), full)
        self.assertEqual(self.bucket.objects, files)

    def test_step_without_shop_filter_cancels_everything(self) -> None:
        a, _b, _shared = self._twin_shops()
        steps = list(data_removal.STEPS)
        index = next(i for i, s in enumerate(steps) if s.label == 'customers.Customer')
        real = steps[index]
        steps[index] = SimpleNamespace(
            label=real.label,
            model=real.model,
            owned=real.owned,
            queryset=lambda _scope: real.model.objects.all(),
        )
        with mock.patch.object(data_removal, 'STEPS', steps):
            self._assert_untouched(a)

    def test_cascade_into_another_shop_cancels_everything(self) -> None:
        a, b, _shared = self._twin_shops()
        PublicCatalogVisibilityFactory(page=b['page'], product=a['product'])
        self._assert_untouched(a)


class NoticeTest(DeletionMixin, TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.data = self._populate('A')
        self.shop, self.owner = self.data['shop'], self.data['owner']

    def test_everyone_is_told_and_no_address_is_kept(self) -> None:
        only_here = UserFactory(email='only@example.com', language='en')
        elsewhere = UserFactory(email='elsewhere@example.com', language='fr')
        other = self._populate('B')
        for user in (only_here, elsewhere):
            ShopMember.objects.create(shop=self.shop, user=user, role='staff')
        ShopMember.objects.create(shop=other['shop'], user=elsewhere, role='staff')
        request = self._due(self.data)
        with self.assertLogs('apps.shops', 'INFO') as logs:
            run_deletions()
            run_deletions(timezone.now() + timedelta(minutes=15))
        self.assertIn('account was deleted', self._mails(only_here.email)[0].body)
        self.assertIn('reste ouvert', self._mails(elsewhere.email)[0].body)
        self.assertEqual(len(self._mails(self.owner.email)), 1)
        self.assertEqual(self._mails(other['owner'].email), [])
        report = self._mails(SUPPORT)
        self.assertEqual(len(report), 1)
        self._state(request)
        self.assertIn(request.page_ids[0], report[0].body)
        self.assertEqual((request.contact_email, request.contact_language), ('', ''))
        row = str(DataRequest.objects.filter(pk=request.pk).values().get())
        texts = [*logs.output, report[0].body, row]
        texts += [m.subject + m.body for m in mail.outbox]
        for secret in ('@example.com', self.shop.name):
            self.assertFalse([t for t in texts if secret in t], secret)

    def test_report_gives_a_time_the_restore_script_accepts(self) -> None:
        moment = datetime(2026, 12, 29, 16, 0, 5, 999_999, tzinfo=UTC)
        request = ShopDeletionFactory(status=Status.COMPLETED, deleted_at=moment)
        _subject, body = support_report(request)
        self.assertIn('Supprimée le : 2026-12-29 16:00:05+00:00 (', body)

    def test_owner_notice_is_retried_then_forgotten_after_seven_days(self) -> None:
        request = self._due(self.data)
        target = 'apps.shops.shop_deletion_notices.EmailMessage.send'
        with (
            mock.patch(target, side_effect=OSError(self.owner.email)),
            self.assertLogs('apps.shops', 'WARNING') as logs,
        ):
            run_deletions()
        self.assertNotIn(self.owner.email, '\n'.join(logs.output))
        self._state(request)
        self.assertEqual(request.contact_email, self.owner.email)
        run_deletions()
        self.assertEqual(len(self._mails(self.owner.email)), 1)
        DataRequest.objects.filter(pk=request.pk).update(
            contact_email='late@example.com'
        )
        run_deletions(timezone.now() + timedelta(days=8))
        self._state(request)
        self.assertEqual(request.contact_email, '')
        self.assertEqual(self._mails('late@example.com'), [])

    def test_support_hears_about_long_postponements_once_a_day(self) -> None:
        self.bucket.broken = {'list_objects_v2'}
        self._due(self.data)
        start = timezone.now()
        for hours in (0, 23, 25, 26):
            run_deletions(start + timedelta(hours=hours))
        self.assertEqual(len(self._mails(SUPPORT)), 1)
        self.assertIn('storage_unavailable', self._mails(SUPPORT)[0].body)
        run_deletions(start + timedelta(hours=50))
        self.assertEqual(len(self._mails(SUPPORT)), 2)

    def test_failed_alert_is_retried(self) -> None:
        self._due(self.data)
        target = 'apps.shops.shop_deletion_notices.EmailMessage.send'
        with override_settings(SHOP_DELETION_ENABLED=False):
            with mock.patch(target, side_effect=OSError):
                run_deletions()
            run_deletions()
        self.assertEqual(len(self._mails(SUPPORT)), 1)

    def test_purge_keeps_active_deletions(self) -> None:
        old = timezone.now() - timedelta(days=365 * 6)
        kept = [
            ShopDeletionFactory(status=status).pk
            for status in DataRequest.DELETION_ACTIVE
        ]
        ShopDeletionFactory(status=Status.COMPLETED)
        DataRequest.objects.update(created_at=old)
        self.assertEqual(purge(), 1)
        self.assertEqual(
            set(DataRequest.objects.values_list('pk', flat=True)), set(kept)
        )


class CheckCommandTest(DeletionMixin, TestCase):
    def _run(self, request_id: Any) -> str:
        out = StringIO()
        call_command('check_shop_deletion', str(request_id), stdout=out)
        return out.getvalue()

    def test_reports_each_check_without_writing(self) -> None:
        data = self._populate('A')
        end = timezone.now() + timedelta(days=20)
        self._subscribe(data, end)
        self.stripe.checkout.sessions.put('cs_1', 'cus_1')
        self.archiver = ArchiverState(True, WAL.format(5), WAL.format(3), False)
        request = self._due(data)
        before = snapshot(), DataRequest.objects.values().get()
        output = self._run(request.pk)
        self.assertIn('Propriétaire : OK', output)
        self.assertIn('Stripe : REFUS (waiver_missing)', output)
        self.assertIn('Archivage de la base : REPORT (archiving_late)', output)
        self.assertNotIn(data['shop'].name, output)
        self.assertEqual((snapshot(), DataRequest.objects.values().get()), before)
        self.assertEqual(self.stripe.checkout.sessions.expired, [])
        self.assertNotIn('delete_object', self.bucket.calls)

    def test_unknown_or_export_request_is_refused(self) -> None:
        with self.assertRaises(CommandError):
            self._run(DataRequestFactory().pk)
