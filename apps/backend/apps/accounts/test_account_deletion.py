"""Suppression différée d'un compte : exécution à l'échéance, revérifications,
délai, e-mails, worker concurrent. Routes et droits : `test_account_deletion_api`."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from unittest import mock

from django.core import mail
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from apps.core.audit import NO_SHOP_ID
from apps.core.models import AuditLog
from apps.core.testing import run_while_paused
from apps.core.wal_archiving import ArchiverState
from apps.shops.data_requests import purge
from apps.shops.factories import ShopDeletionFactory, ShopMemberFactory
from apps.shops.models import DataRequest, Shop, ShopMember
from apps.shops.services import remove_member, update_member_permissions
from apps.shops.shop_deletion import DeletionDisabled, DeletionInProgress
from apps.shops.shop_deletion_run import run_deletions
from apps.shops.test_shop_deletion import SUPPORT, WAL, DeletionMixin, snapshot

from . import account_deletion_run
from .account_deletion import (
    AccountDeletionBlocked,
    cancel_account_deletion,
    request_account_deletion,
)
from .account_removal import remove_member_account
from .factories import UserFactory
from .models import User
from .test_account_removal import _axes, _personal_data

Status = DataRequest.Status
EMAIL = 'membre@example.com'
FULL_NAME = 'Zéphyrine'


class AccountMixin(DeletionMixin):
    """Boutique complète, avec un employé qui a ses propres données."""

    def setUp(self) -> None:
        super().setUp()
        self.data = self._populate('A')
        self.shop, self.owner = self.data['shop'], self.data['owner']
        self.user = UserFactory(email=EMAIL, full_name=FULL_NAME)
        self.member = ShopMemberFactory(
            shop=self.shop, user=self.user, role=ShopMember.ROLE_STAFF
        )
        _personal_data(self.shop, self.user)
        _axes(EMAIL)

    def _account_due(self, user: User | None = None, **fields: Any) -> DataRequest:
        defaults = {'wal_witness': WAL.format(4), 'wal_witness_at': timezone.now()}
        return ShopDeletionFactory(
            kind=DataRequest.Kind.ACCOUNT_DELETION,
            shop_id=self.shop.pk,
            requester_id=(user or self.user).pk,
            **{**defaults, **fields},
        )

    def _account_exists(self) -> bool:
        return User.objects.filter(pk=self.user.pk).exists()


class AccountRequestTest(AccountMixin, TestCase):
    def test_request_is_due_in_seven_days_and_hidden_from_the_shop(self) -> None:
        request = request_account_deletion(self.user)
        delay = request.due_at - request.created_at
        self.assertLess(abs(delay - timedelta(days=7)), timedelta(minutes=1))
        self.assertEqual(request.requester_id, self.user.pk)
        # Journal hors boutique : le propriétaire ne le lit pas dans son export.
        log = AuditLog.objects.get(action='account_deletion_requested')
        self.assertEqual((log.shop_id, log.user_id), (NO_SHOP_ID, self.user.pk))
        with self.assertRaises(DeletionInProgress):
            request_account_deletion(self.user)
        run_deletions()
        self.assertEqual(self._state(request), (Status.SCHEDULED, ''))

    def test_who_cannot_request(self) -> None:
        admin = UserFactory(is_staff=True)
        ShopMemberFactory(shop=self.shop, user=admin, role=ShopMember.ROLE_STAFF)
        for user, code in (
            (self.owner, 'owner_account'),
            (admin, 'staff_account'),
            (UserFactory(), 'no_shop'),
        ):
            with self.subTest(code), self.assertRaises(AccountDeletionBlocked) as got:
                request_account_deletion(user)
            self.assertEqual(got.exception.code, code)
        self.assertFalse(DataRequest.objects.exists())

    def test_switched_off_cancels_but_refuses_new_requests(self) -> None:
        request = request_account_deletion(self.user)
        with override_settings(SHOP_DELETION_ENABLED=False):
            self.assertTrue(cancel_account_deletion(self.user))
            self.assertIsNone(cancel_account_deletion(self.user))
            with self.assertRaises(DeletionDisabled):
                request_account_deletion(self.user)
        self.assertEqual(self._state(request)[0], Status.CANCELLED)

    def test_shop_and_account_requests_do_not_mix(self) -> None:
        mine = self._account_due(due_at=timezone.now() + timedelta(days=3))
        shop = self._due(self.data, due_at=timezone.now() + timedelta(days=3))
        self.assertIsNone(cancel_account_deletion(self.owner))
        self.assertTrue(cancel_account_deletion(self.user))
        self.assertEqual(self._state(shop)[0], Status.SCHEDULED)
        self.assertEqual(self._state(mine)[0], Status.CANCELLED)


class AccountRunTest(AccountMixin, TestCase):
    def test_only_this_account_is_deleted(self) -> None:
        """Lignes perdues : toutes à ce compte. Lignes changées : seul leur auteur
        est vidé. Rien d'autre ne bouge, dans aucune table."""
        self._populate('B')
        request = self._account_due()
        user_id, before = self.user.pk, snapshot()
        self.assertEqual(run_deletions(), 0)
        self.assertEqual(self._state(request), (Status.COMPLETED, ''))
        after, lost_users = snapshot(), []
        for label, rows in before.items():
            kept = {row['id']: row for row in after[label] if 'id' in row}
            self.assertLessEqual(len(after[label]), len(rows), label)
            for row in rows:
                now = kept.get(row.get('id'))
                if 'id' not in row:
                    self.assertIn(row, after[label], label)
                elif now is None:
                    owned = {user_id, EMAIL} & {
                        row['id'],
                        row.get('user_id'),
                        row.get('username'),
                    }
                    self.assertTrue(owned, f'{label} : ligne d’un autre supprimée')
                    lost_users += [row['id']] if label == 'accounts.User' else []
                else:
                    changed = {key for key in row if row[key] != now[key]}
                    for key in changed:
                        self.assertEqual((row[key], now[key]), (user_id, None), label)
        self.assertEqual(lost_users, [user_id])

    def test_postponed_until_the_archive_is_proven(self) -> None:
        self.archiver = ArchiverState(True, WAL.format(5), WAL.format(4), False)
        request = self._account_due(wal_witness='', wal_witness_at=None)
        run_deletions()
        self.assertEqual(self._state(request), (Status.SCHEDULED, 'archiving_late'))
        self.assertTrue(self._account_exists())
        self.archiver = ArchiverState(True, WAL.format(6), WAL.format(5), False)
        run_deletions()
        self.assertEqual(self._state(request), (Status.COMPLETED, ''))
        self.assertIsNone(request.postponed_since)

    def test_turned_owner_or_mizan_staff_is_refused(self) -> None:
        def owner() -> None:
            other = self._populate('B')['shop']
            ShopMember.objects.filter(shop=other).delete()
            ShopMember.objects.filter(pk=self.member.pk).update(
                shop=other, role=ShopMember.ROLE_OWNER
            )

        def staff() -> None:
            ShopMember.objects.filter(pk=self.member.pk).update(role='staff')
            User.objects.filter(pk=self.user.pk).update(is_staff=True)

        for change, code, words in (
            (owner, 'owner_account', 'propriétaire d’une boutique'),
            (staff, 'staff_account', "droits d'administration"),
        ):
            with self.subTest(code):
                mail.outbox.clear()
                change()
                request = self._account_due()
                run_deletions()
                self.assertEqual(self._state(request), (Status.FAILED, code))
                self.assertTrue(self._account_exists())
                (sent,) = self._mails(EMAIL)
                self.assertIn(words, sent.body)
                self.assertIn(code, self._mails(SUPPORT)[0].body)
                self.assertEqual(self._mails(self.owner.email), [])

    def test_turned_owner_between_the_checks_and_the_deletion(self) -> None:
        def promoted(*_args: Any) -> None:
            ShopMember.objects.filter(pk=self.member.pk).update(role='owner')

        request = self._account_due()
        with mock.patch.object(account_deletion_run, '_check', promoted):
            run_deletions()
        self.assertEqual(self._state(request), (Status.FAILED, 'owner_account'))
        self.assertTrue(ShopMember.objects.filter(pk=self.member.pk).exists())

    def test_removed_from_the_team_is_still_deleted_without_telling_the_owner(
        self,
    ) -> None:
        request = self._account_due()
        remove_member(self.member)
        run_deletions()
        self.assertEqual(self._state(request), (Status.COMPLETED, ''))
        self.assertFalse(self._account_exists())
        self.assertEqual(self._mails(self.owner.email), [])
        self.assertEqual(len(self._mails(EMAIL)), 1)

    def test_moved_to_another_shop_tells_its_owner(self) -> None:
        other = self._populate('B')
        request = self._account_due()
        remove_member(self.member)
        ShopMemberFactory(shop=other['shop'], user=self.user, role='staff')
        run_deletions()
        self._state(request)
        self.assertEqual(request.shop_id, other['shop'].pk)
        self.assertEqual(self._mails(self.owner.email), [])
        self.assertEqual(len(self._mails(other['owner'].email)), 1)

    def test_role_and_rights_changes_do_not_matter(self) -> None:
        request = self._account_due()
        update_member_permissions(member=self.member, permissions=['orders'])
        ShopMember.objects.filter(pk=self.member.pk).update(role='admin')
        run_deletions()
        self.assertEqual(self._state(request), (Status.COMPLETED, ''))

    def test_account_already_gone_closes_the_request(self) -> None:
        request = self._account_due()
        remove_member_account(self.user.pk, EMAIL)
        run_deletions()
        self.assertEqual(self._state(request), (Status.COMPLETED, 'already_deleted'))
        self.assertIsNone(request.deleted_at)
        self.assertEqual([m.to for m in mail.outbox], [[SUPPORT]])
        self.assertIn('already_deleted', mail.outbox[0].body)

    def test_shop_deletion_only_scheduled_does_not_block(self) -> None:
        shop = self._due(self.data, due_at=timezone.now() + timedelta(days=3))
        request = self._account_due()
        run_deletions()
        self.assertEqual(self._state(request), (Status.COMPLETED, ''))
        self.assertEqual(self._state(shop)[0], Status.SCHEDULED)
        self.assertTrue(self._exists(self.data))

    def test_shop_and_account_due_together(self) -> None:
        shop, request = self._due(self.data), self._account_due()
        self.assertEqual(run_deletions(), 1)
        self.assertEqual(self._state(request), (Status.COMPLETED, ''))
        self.assertEqual(self._state(shop)[0], Status.CLEANING)
        self.assertFalse(Shop.objects.filter(pk=self.shop.pk).exists())
        # Un seul message chacun : la boutique du propriétaire n'existe plus.
        self.assertEqual(len(self._mails(EMAIL)), 1)
        self.assertEqual(len(self._mails(self.owner.email)), 1)

    def test_shop_deleted_first_takes_the_account(self) -> None:
        request = self._account_due(due_at=timezone.now() + timedelta(days=2))
        self._due(self.data)
        run_deletions()
        self.assertFalse(self._account_exists())
        self.assertEqual(self._state(request)[0], Status.SCHEDULED)
        run_deletions(timezone.now() + timedelta(days=2, minutes=1))
        self.assertEqual(self._state(request), (Status.COMPLETED, 'already_deleted'))

    def test_switched_off_or_cancelled_deletes_nothing(self) -> None:
        request = self._account_due()
        with override_settings(SHOP_DELETION_ENABLED=False):
            run_deletions()
        self.assertEqual(self._state(request), (Status.SCHEDULED, ''))
        with mock.patch.object(account_deletion_run, 'is_enabled', lambda: False):
            run_deletions()
        self.assertEqual(self._state(request), (Status.SCHEDULED, 'disabled'))
        self.assertTrue(cancel_account_deletion(self.user))
        run_deletions()
        self.assertEqual(self._state(request)[0], Status.CANCELLED)
        self.assertTrue(self._account_exists())

    def test_runs_once_and_survives_an_error(self) -> None:
        request = self._account_due()
        target = 'remove_member_account'
        error = RuntimeError(f'ligne de {EMAIL}')
        with (
            mock.patch.object(account_deletion_run, target, side_effect=error),
            self.assertLogs('apps.shops', 'WARNING') as logs,
        ):
            run_deletions()
        self.assertNotIn(EMAIL, ''.join(logs.output))
        self.assertEqual(self._state(request), (Status.SCHEDULED, 'unexpected_error'))
        run_deletions()
        sent = len(mail.outbox)
        run_deletions()
        self.assertEqual(self._state(request), (Status.COMPLETED, ''))
        self.assertEqual(len(mail.outbox), sent)

    def test_dead_worker_is_taken_over(self) -> None:
        request = self._account_due(status=Status.RUNNING, started_at=timezone.now())
        run_deletions()
        self.assertEqual(self._state(request), (Status.COMPLETED, ''))


class AccountNoticeTest(AccountMixin, TestCase):
    def _sent(self, address: str = EMAIL) -> list[Any]:
        run_deletions()
        return self._mails(address)

    def test_member_gets_each_message_once_and_the_owner_only_the_end(self) -> None:
        request = request_account_deletion(self.user)
        self.assertIn('/profile', self._sent()[0].body)
        for hours in (25, 23, 22):
            run_deletions(request.due_at - timedelta(hours=hours))
        self.assertEqual(len(self._mails(EMAIL)), 2)
        self.assertEqual(self._mails(self.owner.email), [])
        cancel_account_deletion(self.user)
        self.assertIn('annulée', self._sent()[2].subject)
        self.assertEqual([m.to for m in mail.outbox], [[EMAIL]] * 3)
        self._account_due()
        self.assertEqual(len(self._sent()), 4)
        (owner,) = self._mails(self.owner.email)
        self.assertIn(self.shop.name, owner.body)
        for message in (owner, *self._mails(SUPPORT)):
            for secret in (EMAIL, FULL_NAME):
                self.assertNotIn(secret, message.subject + message.body)
        run_deletions()
        self.assertEqual(len(mail.outbox), 6)

    def test_failed_emails_are_sent_again_then_the_address_is_erased(self) -> None:
        request = self._account_due()
        with override_settings(EMAIL_BACKEND='inexistant'):
            run_deletions()
        self._state(request)
        self.assertEqual((request.contact_email, request.notice_due), (EMAIL, 'owner'))
        self.assertEqual(len(self._sent()), 1)
        self.assertEqual(len(self._mails(self.owner.email)), 1)
        self._state(request)
        self.assertEqual(
            (request.contact_email, request.contact_language, request.notice_due),
            ('', '', ''),
        )

    def test_address_is_kept_seven_days_at_most(self) -> None:
        request = self._account_due()
        with override_settings(EMAIL_BACKEND='inexistant'):
            run_deletions()
            run_deletions(timezone.now() + timedelta(days=7, minutes=1))
        self._state(request)
        self.assertEqual(request.contact_email, '')

    def test_every_text_in_both_languages(self) -> None:
        for language, word in (('fr', 'compte'), ('ar', 'account')):
            with self.subTest(language):
                mail.outbox.clear()
                User.objects.filter(pk__in=[self.user.pk, self.owner.pk]).update(
                    language=language
                )
                self.user.refresh_from_db()
                request = request_account_deletion(self.user)
                run_deletions()
                run_deletions(request.due_at - timedelta(hours=2))
                cancel_account_deletion(self.user)
                run_deletions()
                self.assertEqual(len(mail.outbox), 3)
                for message in mail.outbox:
                    self.assertIn(word, message.subject)
                    self.assertNotIn('{', message.body)
                self.assertIn(f'({self.shop.timezone})', mail.outbox[0].body)

    def test_new_owner_gets_no_reminder(self) -> None:
        self._account_due(due_at=timezone.now() + timedelta(hours=3))
        ShopMember.objects.filter(pk=self.member.pk).update(role='owner')
        self.assertEqual(self._sent(), [])

    def test_blocked_request_alerts_the_support(self) -> None:
        self.archiver = ArchiverState(False, WAL.format(5), '', False)
        request = self._account_due()
        run_deletions()
        self.assertEqual(self._mails(SUPPORT), [])
        run_deletions(timezone.now() + timedelta(hours=25))
        (alert,) = self._mails(SUPPORT)
        self.assertIn(f"Suppression d'un compte : demande {request.pk}", alert.body)
        self.assertNotIn(EMAIL, alert.body)

    def test_active_request_survives_the_purge(self) -> None:
        request = self._account_due()
        DataRequest.objects.update(created_at=timezone.now() - timedelta(days=3000))
        purge()
        self.assertEqual(self._state(request)[0], Status.SCHEDULED)


class AccountWorkerTest(AccountMixin, TransactionTestCase):
    serialized_rollback = True

    def _cancel(self) -> bool:
        return cancel_account_deletion(self.user) is not None

    def test_cancellation_against_the_run(self) -> None:
        for step, wins in (('_attempt', True), ('_delete_account', False)):
            with self.subTest(step):
                request = self._account_due()
                results = run_while_paused(
                    (account_deletion_run, step), run_deletions, self._cancel
                )
                self.assertEqual(results['other'], wins)
                expected = Status.CANCELLED if wins else Status.COMPLETED
                self.assertEqual(self._state(request)[0], expected)
                self.assertEqual(self._account_exists(), wins)

    def test_second_worker_returns_at_once(self) -> None:
        self._account_due()
        run_while_paused(
            (account_deletion_run, 'remove_member_account'),
            run_deletions,
            run_deletions,
        )
        self.assertEqual(len(self._mails(EMAIL)), 1)
