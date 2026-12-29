"""Un seul export à la fois, et un worker réellement tué (SIGKILL) en plein
export : le suivant reprend la main et rien ne reste bloqué."""

from __future__ import annotations

import os
import signal
import time
from typing import Any
from unittest import mock

from django.core import mail
from django.db import connection
from django.test import TransactionTestCase

from apps.accounts.models import User
from apps.core.testing import FakeBucket, run_while_paused

from . import data_requests
from .data_requests import request_export, run_next_export
from .factories import DataRequestFactory
from .models import DataRequest
from .test_data_removal import populate_shop

Status = DataRequest.Status


class ExportWorkerTest(TransactionTestCase):
    serialized_rollback = True

    def setUp(self) -> None:
        self.bucket = FakeBucket()
        for target, value in {
            'apps.core.storage._get_s3_client': self.bucket,
            'apps.shops.data_requests.is_storage_configured': True,
            'apps.shops.data_export.is_storage_configured': True,
        }.items():
            patcher = mock.patch(target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch('apps.shops.tasks.run_data_exports.delay')
        patcher.start()
        self.addCleanup(patcher.stop)

    def _pending(self, tag: str) -> DataRequest:
        data = populate_shop(tag)
        return DataRequestFactory(
            shop_id=data['shop'].pk,
            requester_id=data['owner'].pk,
            status=Status.PENDING,
            object_key='',
            expires_at=None,
            finished_at=None,
        )

    def _status(self, request: DataRequest) -> tuple[str, str]:
        request.refresh_from_db()
        return request.status, request.error_code

    def test_second_worker_returns_at_once(self) -> None:
        first, second = self._pending('A'), self._pending('B')
        results = run_while_paused(
            pause=(data_requests, 'write_shop_export'),
            held=run_next_export,
            other=run_next_export,
        )
        self.assertEqual(results, {'other': False, 'held': True})
        self.assertEqual(self._status(first), (Status.COMPLETED, ''))
        self.assertEqual(self._status(second), (Status.PENDING, ''))

    def _fork_worker(self) -> int:
        """Processus fils bloqué en plein export ; renvoie son pid."""
        reader, writer = os.pipe()
        pid = os.fork()
        if pid:
            os.close(writer)
            self.assertEqual(os.read(reader, 1), b'x')
            os.close(reader)
            return pid
        try:
            # Connexion du père : laissée ouverte, le fils ouvre la sienne.
            connection.connection = None

            def stuck(*_args: Any) -> None:
                os.write(writer, b'x')
                time.sleep(60)

            with mock.patch.object(data_requests, 'write_shop_export', stuck):
                run_next_export()
        finally:
            os._exit(1)

    def test_killed_worker_does_not_block_the_next_requests(self) -> None:
        lost, waiting = self._pending('A'), self._pending('B')
        pid = self._fork_worker()
        try:
            self.assertEqual(self._status(lost)[0], Status.RUNNING)
            # Tant qu'il vit, personne ne lui prend sa demande.
            self.assertFalse(run_next_export())
            self.assertEqual(self._status(lost)[0], Status.RUNNING)
        finally:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        # Les parties envoyées vivent dans la mémoire du fils : le faux bucket du
        # père répond « envoi inconnu », comme S3 après une annulation.
        for _ in range(100):
            if run_next_export():
                break
            time.sleep(0.05)
        self.assertEqual(self._status(lost), (Status.FAILED, 'interrupted'))
        self.assertEqual((lost.object_key, lost.upload_id), ('', ''))
        self.assertIn('abort_multipart_upload', self.bucket.calls)
        self.assertEqual(self._status(waiting), (Status.COMPLETED, ''))
        self.assertEqual(len(mail.outbox), 2)
        request_export(lost.shop_id, User.objects.get(pk=lost.requester_id))
        self.assertTrue(run_next_export())
