"""Purge des connexions enregistrées par django-axes (AccessLog) au-delà de 90 jours."""

from datetime import timedelta

from axes.models import AccessLog
from django.conf import settings
from django.test import TestCase
from django.utils import timezone

from apps.accounts.tasks import purge_access_logs


def _access_log(age: timedelta) -> AccessLog:
    log = AccessLog.objects.create(
        username='client@example.com',
        ip_address='203.0.113.7',
        user_agent='Navigateur de test',
        http_accept='*/*',
        path_info='/api/auth/login/',
    )
    AccessLog.objects.filter(pk=log.pk).update(attempt_time=timezone.now() - age)
    return log


class PurgeAccessLogsTest(TestCase):
    def test_deletes_logs_older_than_ninety_days(self) -> None:
        _access_log(timedelta(days=91))
        kept = _access_log(timedelta(days=89))
        purge_access_logs()
        self.assertEqual(
            list(AccessLog.objects.values_list('pk', flat=True)), [kept.pk]
        )

    def test_scheduled_daily(self) -> None:
        tasks = {entry['task'] for entry in settings.CELERY_BEAT_SCHEDULE.values()}
        self.assertIn('apps.accounts.tasks.purge_access_logs', tasks)
