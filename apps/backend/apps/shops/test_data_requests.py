"""« Télécharger mes données » : préparation, échecs, expiration, e-mails, purge."""

from __future__ import annotations

import io
import json
import logging
import uuid
import zipfile
from collections.abc import Iterator
from datetime import timedelta
from typing import Any
from unittest import mock

import pytest
from botocore.exceptions import HTTPClientError
from celery.exceptions import SoftTimeLimitExceeded
from django.core import mail
from django.utils import timezone

from apps.accounts.factories import UserFactory
from apps.core.testing import FakeBucket
from apps.products.models import ProductImage
from apps.zakat.factories import ZakatCalculationFactory, ZakatProfileFactory

from . import data_requests, tasks
from .data_export_notices import export_notice
from .data_removal import plan_shop_removal, remove_shop_data
from .data_requests import (
    ArchiveNotFound,
    ExportInProgress,
    StorageUnavailable,
    archive_url,
    expire_archives,
    latest_export,
    purge,
    request_export,
    run_next_export,
)
from .factories import DataRequestFactory, ShopMemberFactory
from .models import DataRequest, ShopMember
from .test_data_removal import populate_shop

pytestmark = pytest.mark.django_db
Status = DataRequest.Status


@pytest.fixture(autouse=True)
def bucket() -> Iterator[FakeBucket]:
    fake = FakeBucket()
    with (
        mock.patch('apps.core.storage._get_s3_client', return_value=fake),
        mock.patch('apps.core.storage.is_storage_configured', return_value=True),
        mock.patch.object(data_requests, 'is_storage_configured', return_value=True),
        mock.patch('apps.shops.data_export.is_storage_configured', return_value=True),
    ):
        yield fake


@pytest.fixture(autouse=True)
def delay() -> Iterator[mock.Mock]:
    """Jamais de tâche envoyée au vrai Redis."""
    with mock.patch.object(tasks.run_data_exports, 'delay') as delay:
        yield delay


@pytest.fixture
def data() -> dict[str, Any]:
    return populate_shop('A')


def _pending(data: dict[str, Any], **kwargs: Any) -> DataRequest:
    values = {
        'shop_id': data['shop'].pk,
        'requester_id': data['owner'].pk,
        'status': Status.PENDING,
        'object_key': '',
        'expires_at': None,
        'finished_at': None,
        **kwargs,
    }
    return DataRequestFactory(**values)


def _archive(bucket: FakeBucket, request: DataRequest) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(bucket.objects[request.object_key]))


# ── Demande ──────────────────────────────────────────────────────────────────


def test_request_starts_the_task_after_commit(
    data: dict, delay: mock.Mock, django_capture_on_commit_callbacks: Any
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        request = request_export(data['shop'].pk, data['owner'])
        delay.assert_not_called()
    delay.assert_called_once_with()
    assert request.status == Status.PENDING
    with pytest.raises(ExportInProgress):
        request_export(data['shop'].pk, data['owner'])
    other = populate_shop('B')
    assert request_export(other['shop'].pk, other['owner'])


def test_no_request_without_storage(data: dict) -> None:
    with (
        mock.patch.object(data_requests, 'is_storage_configured', return_value=False),
        pytest.raises(StorageUnavailable),
    ):
        request_export(data['shop'].pk, data['owner'])
    assert not DataRequest.objects.exists()


def test_a_new_request_replaces_the_previous_archive(
    data: dict, bucket: FakeBucket
) -> None:
    old = DataRequestFactory(shop_id=data['shop'].pk, requester_id=data['owner'].pk)
    bucket.objects[old.object_key] = b'zip'
    request_export(data['shop'].pk, data['owner'])
    old.refresh_from_db()
    assert old.status == Status.EXPIRED
    assert expire_archives() == 1
    assert bucket.objects == {}


# ── Préparation ──────────────────────────────────────────────────────────────


def test_archive_is_ready_for_48_hours(data: dict, bucket: FakeBucket) -> None:
    teammate = UserFactory(email='teammate@example.com')
    ShopMemberFactory(shop=data['shop'], user=teammate, role=ShopMember.ROLE_ADMIN)
    ZakatProfileFactory(shop=data['shop'], user=teammate)
    ZakatCalculationFactory(shop=data['shop'], user=teammate)
    image = ProductImage.objects.filter(shop=data['shop']).first()
    bucket.objects[image.object_key] = b'photo'
    request = _pending(data)
    assert run_next_export()
    request.refresh_from_db()
    assert request.status == Status.COMPLETED
    assert request.expires_at - request.finished_at == timedelta(hours=48)
    assert request.upload_id == '' and bucket.uploads == {}
    assert request.size_bytes == len(bucket.objects[request.object_key])
    # Une photo présente, les autres clés de la base absentes du bucket.
    assert request.file_count == 1 and request.missing_files == 3
    archive = _archive(bucket, request)
    assert archive.testzip() is None
    assert archive.read(f'files/{image.object_key}') == b'photo'
    # Zakat du demandeur seul, même si un collègue tient la sienne.
    for label in ('zakat.ZakatProfile', 'zakat.ZakatCalculation'):
        rows = json.loads(archive.read(f'data/{label}.json'))
        assert {row['user_id'] for row in rows} == {str(data['owner'].pk)}


def test_an_archive_never_contains_another_one(data: dict, bucket: FakeBucket) -> None:
    old = DataRequestFactory(shop_id=data['shop'].pk, requester_id=data['owner'].pk)
    bucket.objects[old.object_key] = b'ancienne archive'
    request = _pending(data)
    run_next_export()
    request.refresh_from_db()
    names = _archive(bucket, request).namelist()
    assert not any('exports/' in name for name in names)


def test_oldest_request_first_then_the_task_starts_again(
    data: dict, delay: mock.Mock
) -> None:
    first = _pending(data)
    other = populate_shop('B')
    second = _pending(other)
    assert tasks.run_data_exports()
    first.refresh_from_db()
    second.refresh_from_db()
    assert (first.status, second.status) == (Status.COMPLETED, Status.PENDING)
    delay.assert_called_once_with()
    assert tasks.run_data_exports()
    assert delay.call_count == 1
    assert not tasks.run_data_exports()


def _wrapped_limit(*_args: Any, **_kwargs: Any) -> None:
    """Ce que fait botocore d'une exception levée pendant un appel réseau."""
    try:
        raise SoftTimeLimitExceeded
    except Exception as exc:
        raise HTTPClientError(error=exc)  # noqa: B904


@pytest.mark.parametrize('operation', ['get_object', 'upload_part'])
def test_time_limit_during_a_bucket_call_stops_the_export(
    data: dict, bucket: FakeBucket, operation: str
) -> None:
    request = _pending(data)
    with mock.patch.object(bucket, operation, side_effect=_wrapped_limit):
        run_next_export()
    request.refresh_from_db()
    assert (request.status, request.error_code) == (Status.FAILED, 'timeout')
    assert request.object_key == '' and bucket.objects == {} == bucket.uploads
    assert mail.outbox[0].to == [data['owner'].email]


def test_a_failed_export_leaves_nothing_and_can_be_asked_again(
    data: dict, bucket: FakeBucket
) -> None:
    request = _pending(data)
    bucket.broken.add('complete_multipart_upload')
    run_next_export()
    request.refresh_from_db()
    assert (request.status, request.error_code) == (Status.FAILED, 'export_error')
    assert bucket.uploads == {}
    assert request_export(data['shop'].pk, data['owner'])


def test_cleanup_is_retried_when_the_bucket_refuses(
    data: dict, bucket: FakeBucket
) -> None:
    request = _pending(data)
    bucket.broken |= {'upload_part', 'abort_multipart_upload'}
    run_next_export()
    request.refresh_from_db()
    assert request.status == Status.FAILED and request.object_key
    assert expire_archives() == 0
    bucket.broken.clear()
    assert expire_archives() == 1
    assert bucket.uploads == {}


def test_requester_no_longer_owner_gets_nothing(data: dict, bucket: FakeBucket) -> None:
    """Avant l'export, puis pendant : archive supprimée, aucun e-mail."""
    members = ShopMember.objects.filter(shop=data['shop'], user=data['owner'])
    before = _pending(data)
    members.update(role=ShopMember.ROLE_ADMIN)
    run_next_export()
    before.refresh_from_db()
    assert (before.status, before.error_code) == (Status.FAILED, 'not_owner')
    assert 'create_multipart_upload' not in bucket.calls

    members.update(role=ShopMember.ROLE_OWNER)
    during = _pending(data)
    original = data_requests.write_shop_export

    def demoted(*args: Any) -> Any:
        members.update(role=ShopMember.ROLE_ADMIN)
        return original(*args)

    with mock.patch.object(data_requests, 'write_shop_export', demoted):
        run_next_export()
    during.refresh_from_db()
    assert (during.status, during.error_code) == (Status.FAILED, 'not_owner')
    assert bucket.objects == {} and mail.outbox == []


# ── Accès à l'archive ────────────────────────────────────────────────────────


def test_only_the_requester_still_owner_reads_the_archive(data: dict) -> None:
    shop, owner = data['shop'], data['owner']
    ready = DataRequestFactory(shop_id=shop.pk, requester_id=owner.pk)
    assert ready.object_key in archive_url(shop.pk, owner, ready.pk)
    assert latest_export(shop.pk, owner) == ready

    successor = UserFactory()
    ShopMemberFactory(shop=shop, user=successor, role=ShopMember.ROLE_OWNER)
    ShopMember.objects.filter(shop=shop, user=owner).update(role='admin')
    for user in (owner, successor):
        assert latest_export(shop.pk, user) is None
        with pytest.raises(ArchiveNotFound):
            archive_url(shop.pk, user, ready.pk)


def test_expired_archive_has_no_link_even_before_the_sweep(data: dict) -> None:
    ready = DataRequestFactory(
        shop_id=data['shop'].pk,
        requester_id=data['owner'].pk,
        expires_at=timezone.now() - timedelta(seconds=1),
    )
    with pytest.raises(ArchiveNotFound):
        archive_url(data['shop'].pk, data['owner'], ready.pk)


# ── Nettoyage ────────────────────────────────────────────────────────────────


def test_sweep_deletes_expired_archives_only(
    bucket: FakeBucket, delay: mock.Mock
) -> None:
    now = timezone.now()
    old = DataRequestFactory(expires_at=now - timedelta(minutes=1))
    fresh = DataRequestFactory()
    bucket.objects = {old.object_key: b'a', fresh.object_key: b'b'}
    assert tasks.tend_data_exports() == 1
    assert set(bucket.objects) == {fresh.object_key}
    old.refresh_from_db()
    assert (old.status, old.object_key) == (Status.EXPIRED, '')
    delay.assert_not_called()


def test_sweep_restarts_a_lost_task(data: dict, delay: mock.Mock) -> None:
    _pending(data)
    tasks.tend_data_exports()
    delay.assert_called_once_with()


def test_purge_after_five_years_except_what_is_left_to_do() -> None:
    old = timezone.now() - timedelta(days=5 * 366 + 1)
    gone = DataRequestFactory(status=Status.EXPIRED, object_key='')
    kept = [
        DataRequestFactory(status=Status.EXPIRED),
        DataRequestFactory(status=Status.PENDING, object_key=''),
    ]
    DataRequest.objects.update(created_at=old)
    kept.append(DataRequestFactory(status=Status.EXPIRED, object_key=''))
    assert purge() == 1
    assert not DataRequest.objects.filter(pk=gone.pk).exists()
    assert DataRequest.objects.count() == len(kept)


def test_purge_on_a_leap_day() -> None:
    assert purge(timezone.now().replace(year=2028, month=2, day=29)) == 0


def test_shop_removal_deletes_archives_and_keeps_the_request(data: dict) -> None:
    ready = DataRequestFactory(shop_id=data['shop'].pk, requester_id=data['owner'].pk)
    orphan = f'exports/{data["shop"].pk}/{uuid.uuid4()}.zip'
    foreign = f'exports/{uuid.uuid4()}/x.zip'
    keys = [orphan, foreign]
    delete = mock.Mock(return_value=True)
    with mock.patch.multiple(
        'apps.shops.data_removal',
        is_storage_configured=mock.Mock(return_value=True),
        list_object_keys=lambda prefix: [k for k in keys if k.startswith(prefix)],
        delete_object=delete,
    ):
        assert plan_shop_removal(data['shop'].pk).file_keys
        remove_shop_data(data['shop'].pk, data['shop'].name)
    deleted = {call.args[0] for call in delete.call_args_list}
    assert {ready.object_key, orphan} <= deleted and foreign not in deleted
    assert DataRequest.objects.filter(pk=ready.pk).exists()


# ── E-mails et journaux ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ('language', 'subject'),
    [('fr', 'prêt'), ('en', 'ready'), ('ar', 'ready')],
)
def test_ready_email_has_no_archive_link(
    data: dict, settings: Any, language: str, subject: str
) -> None:
    settings.FRONTEND_URL = 'https://app.test/'
    data['owner'].language = language
    data['owner'].save(update_fields=['language'])
    request = _pending(data)
    run_next_export()
    request.refresh_from_db()
    (message,) = mail.outbox
    assert message.to == [data['owner'].email]
    assert subject in message.subject
    assert 'https://app.test/settings/data\n' in message.body
    for hidden in ('exports/', 'bucket', str(request.pk), data['shop'].name):
        assert hidden not in message.subject + message.body


def test_email_counts_missing_files() -> None:
    one, many = DataRequestFactory(missing_files=1), DataRequestFactory(missing_files=4)
    assert '1 fichier n' in export_notice(one, 'fr')[1]
    assert '4 files could' in export_notice(many, 'en')[1]
    assert 'could not be added' not in export_notice(DataRequestFactory(), 'en')[1]


def test_email_failure_keeps_the_archive(data: dict) -> None:
    request = _pending(data)
    with mock.patch(
        'apps.shops.data_export_notices.EmailMessage.send', side_effect=OSError
    ):
        run_next_export()
    request.refresh_from_db()
    assert request.status == Status.COMPLETED


def test_logs_carry_no_personal_data(
    data: dict, bucket: FakeBucket, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        _pending(data)
        run_next_export()
        ready = latest_export(data['shop'].pk, data['owner'])
        archive_url(data['shop'].pk, data['owner'], ready.pk)
        bucket.broken.add('upload_part')
        _pending(data)
        run_next_export()
    assert 'Export' in caplog.text
    for hidden in (data['owner'].email, data['shop'].name, 'bucket.test'):
        assert hidden not in caplog.text
