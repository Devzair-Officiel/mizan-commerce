"""API « Télécharger mes données » : droits, mot de passe, cloisonnement."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any
from unittest import mock

import pytest
from django.conf import settings
from django.core.cache import caches
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.factories import UserFactory
from apps.accounts.models import User
from apps.core.models import AuditLog

from . import data_requests, tasks
from .factories import DataRequestFactory, ShopFactory, ShopMemberFactory
from .models import DataRequest, Shop, ShopMember

pytestmark = pytest.mark.django_db
PASSWORD = 'StrongPass123!'
URL = reverse('data-exports')


def _member(shop: Shop, role: str) -> tuple[User, APIClient]:
    user = UserFactory(password=PASSWORD)
    ShopMemberFactory(shop=shop, user=user, role=role)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


def _download(pk: Any) -> str:
    return reverse('data-export-download', args=[pk])


@pytest.fixture(autouse=True)
def environment() -> Iterator[None]:
    caches['throttle'].clear()
    with (
        mock.patch.object(data_requests, 'is_storage_configured', return_value=True),
        mock.patch.object(tasks.run_data_exports, 'delay'),
        mock.patch.object(
            data_requests, 'get_signed_url', return_value='https://bucket.test/x'
        ),
    ):
        yield


@pytest.fixture
def ctx() -> dict[str, Any]:
    shop = ShopFactory()
    owner, client = _member(shop, ShopMember.ROLE_OWNER)
    return {'shop': shop, 'owner': owner, 'client': client}


def _ready(ctx: dict[str, Any], **kwargs: Any) -> DataRequest:
    return DataRequestFactory(
        shop_id=ctx['shop'].pk, requester_id=ctx['owner'].pk, **kwargs
    )


def test_request_then_follow_then_download(ctx: dict) -> None:
    client = ctx['client']
    assert client.get(URL).json() == {'request': None}
    created = client.post(URL, {'password': PASSWORD})
    assert created.status_code == 202
    assert client.get(URL).json() == created.json()
    assert created.json()['request']['status'] == 'pending'
    again = client.post(URL, {'password': PASSWORD})
    assert (again.status_code, again.json()['code']) == (409, 'export_in_progress')

    DataRequest.objects.all().delete()
    ready = _ready(ctx)
    response = client.post(_download(ready.pk))
    assert response.json() == {'url': 'https://bucket.test/x'}
    assert response['Cache-Control'] == 'no-store'
    actions = AuditLog.objects.filter(shop_id=ctx['shop'].pk)
    assert set(actions.values_list('action', flat=True)) == {
        'data_export_requested',
        'data_export_downloaded',
    }


def test_response_never_shows_where_the_archive_is(ctx: dict) -> None:
    ready = _ready(ctx, upload_id='secret-upload')
    content = ctx['client'].get(URL).content.decode()
    for hidden in ('exports/', 'secret-upload', str(ctx['shop'].pk)):
        assert hidden not in content
    assert str(ready.pk) in content


def test_password_is_required(ctx: dict) -> None:
    for body in ({}, {'password': 'mauvais'}):
        response = ctx['client'].post(URL, body)
        assert response.status_code == 400
        assert 'password' in response.json()['errors']
    assert not DataRequest.objects.exists()


def test_too_many_wrong_passwords_are_locked(ctx: dict) -> None:
    for _ in range(settings.AXES_FAILURE_LIMIT):
        response = ctx['client'].post(URL, {'password': 'mauvais'})
    response = ctx['client'].post(URL, {'password': PASSWORD})
    assert response.status_code == 429
    assert response.json()['code'] == 'too_many_attempts'
    assert not DataRequest.objects.exists()


@pytest.mark.parametrize('role', [ShopMember.ROLE_ADMIN, ShopMember.ROLE_STAFF])
def test_other_members_are_refused(ctx: dict, role: str) -> None:
    _, client = _member(ctx['shop'], role)
    ready = _ready(ctx)
    assert client.get(URL).status_code == 403
    assert client.post(URL, {'password': PASSWORD}).status_code == 403
    assert client.post(_download(ready.pk)).status_code in (403, 404)
    assert APIClient().get(URL).status_code == 401
    assert APIClient().post(_download(ready.pk)).status_code == 401


def test_admin_and_other_shop_get_a_404_like_an_unknown_id(ctx: dict) -> None:
    ready = _ready(ctx)
    _, admin = _member(ctx['shop'], ShopMember.ROLE_ADMIN)
    _, stranger = _member(ShopFactory(), ShopMember.ROLE_OWNER)
    assert stranger.get(URL).json() == {'request': None}
    unknown = stranger.post(_download(uuid.uuid4()))
    for client in (admin, stranger):
        response = client.post(_download(ready.pk))
        assert response.status_code == 404
        assert response.json() == unknown.json()


def test_former_owner_and_successor_have_no_access(ctx: dict) -> None:
    ready = _ready(ctx)
    ShopMember.objects.filter(user=ctx['owner']).update(role=ShopMember.ROLE_ADMIN)
    _, successor = _member(ctx['shop'], ShopMember.ROLE_OWNER)
    assert ctx['client'].get(URL).status_code == 403
    assert ctx['client'].post(_download(ready.pk)).status_code == 404
    assert successor.get(URL).json() == {'request': None}
    assert successor.post(_download(ready.pk)).status_code == 404


@pytest.mark.parametrize(
    'state',
    [
        {'status': 'expired'},
        {'status': 'failed'},
        {'status': 'running'},
        {'expires_at': timezone.now() - timedelta(hours=1)},
    ],
)
def test_no_link_without_a_live_archive(ctx: dict, state: dict) -> None:
    assert ctx['client'].post(_download(_ready(ctx, **state).pk)).status_code == 404


def test_archive_past_its_time_is_shown_as_expired(ctx: dict) -> None:
    _ready(ctx, expires_at=timezone.now() - timedelta(seconds=1))
    assert ctx['client'].get(URL).json()['request']['status'] == 'expired'


def test_storage_not_configured(ctx: dict) -> None:
    with mock.patch.object(data_requests, 'is_storage_configured', return_value=False):
        response = ctx['client'].post(URL, {'password': PASSWORD})
    assert (response.status_code, response.json()['code']) == (
        503,
        'storage_unavailable',
    )


def test_requests_are_throttled(ctx: dict) -> None:
    for _ in range(10):
        ctx['client'].post(URL, {})
    assert ctx['client'].post(URL, {'password': PASSWORD}).status_code == 429
    assert ctx['client'].get(URL).status_code == 200
