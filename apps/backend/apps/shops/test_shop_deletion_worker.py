"""Suppression différée : annulation concurrente, et worker réellement tué
(SIGKILL) à chaque étape. Le passage suivant reprend, sans rien perdre ni doubler."""

from __future__ import annotations

import os
import signal
import time
from datetime import timedelta
from typing import Any
from unittest import mock

from django.db import connection
from django.test import TransactionTestCase
from django.utils import timezone

from apps.core.testing import race_on_lock, run_while_paused

from . import shop_deletion_run
from .models import DataRequest
from .shop_deletion import cancel_shop_deletion
from .shop_deletion_run import run_deletions
from .test_shop_deletion import DeletionMixin

Status = DataRequest.Status


class DeletionWorkerTest(DeletionMixin, TransactionTestCase):
    serialized_rollback = True

    def setUp(self) -> None:
        super().setUp()
        self.data = self._populate('A')
        self.shop, self.owner = self.data['shop'], self.data['owner']
        self.request = self._due(self.data)

    def _cancel(self) -> bool:
        return cancel_shop_deletion(self.shop.pk, self.owner) is not None

    def test_cancel_during_the_checks_comes_too_late(self) -> None:
        results = run_while_paused(
            (shop_deletion_run, '_stop_subscription'), run_deletions, self._cancel
        )
        self.assertEqual(results, {'other': False, 'held': 1})
        self.assertFalse(self._exists(self.data))

    def test_cancel_just_before_the_run_wins(self) -> None:
        results = run_while_paused(
            (shop_deletion_run, '_attempt'), run_deletions, self._cancel
        )
        self.assertEqual(results, {'other': True, 'held': 0})
        self.assertEqual(self._state(self.request)[0], Status.CANCELLED)
        self.assertTrue(self._exists(self.data))

    def test_second_worker_returns_at_once(self) -> None:
        results = run_while_paused(
            (shop_deletion_run, 'delete_rows'), run_deletions, run_deletions
        )
        self.assertEqual(results, {'other': 0, 'held': 1})

    def test_sale_during_the_deletion_waits_and_fails(self) -> None:
        def rename() -> int:
            product = type(self.data['product']).objects
            return product.filter(pk=self.data['product'].pk).update(name='X')

        results = race_on_lock(
            (shop_deletion_run, 'delete_rows'), run_deletions, rename
        )
        self.assertEqual(results, {'save': 1, 'issue': 0})

    def _kill_during(self, step: str) -> None:
        """Processus fils arrêté dans `step`, puis tué."""
        reader, writer = os.pipe()
        pid = os.fork()
        if not pid:
            try:
                # Connexion du père : laissée ouverte, le fils ouvre la sienne.
                connection.connection = None

                def stuck(*_args: Any, **_kwargs: Any) -> None:
                    os.write(writer, b'x')
                    time.sleep(60)

                with mock.patch.object(shop_deletion_run, step, stuck):
                    run_deletions()
            finally:
                os._exit(1)
        os.close(writer)
        try:
            self.assertEqual(os.read(reader, 1), b'x')
            # Tant qu'il vit, personne ne lui prend sa demande.
            self.assertEqual(run_deletions(), 0)
        finally:
            os.close(reader)
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)

    def _finish(self) -> None:
        """Passages suivants, une fois le verrou du mort rendu par PostgreSQL."""
        later = timezone.now() + timedelta(minutes=15)
        for _ in range(100):
            run_deletions(later)
            if self._state(self.request)[0] == Status.COMPLETED:
                break
            time.sleep(0.05)
        self.assertEqual(self._state(self.request), (Status.COMPLETED, ''))
        self.assertFalse(self._exists(self.data))
        self.assertEqual(self.bucket.objects, {})
        self.assertEqual(len(self._mails(self.owner.email)), 1)

    def test_killed_before_the_commit_leaves_the_shop_intact(self) -> None:
        for step in ('_check', '_stop_subscription', '_delete_shop', 'delete_rows'):
            with self.subTest(step):
                self._kill_during(step)
                self.assertTrue(self._exists(self.data))
                self.assertEqual(self._state(self.request)[0], Status.RUNNING)
        self._finish()

    def test_killed_after_the_commit_finishes_files_and_notices(self) -> None:
        self._kill_during('notify_members')
        self.assertFalse(self._exists(self.data))
        self.assertEqual(self._state(self.request)[0], Status.CLEANING)
        self._finish()

    def test_killed_during_the_files_finishes(self) -> None:
        self._kill_during('_clean')
        self.assertEqual(self._state(self.request)[0], Status.CLEANING)
        self._finish()
