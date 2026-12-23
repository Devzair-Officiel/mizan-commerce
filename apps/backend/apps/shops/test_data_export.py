"""Export des données d'une boutique (`data_export`, `export_shop_data`)."""

from __future__ import annotations

import io
import json
import zipfile
from typing import Any
from unittest import mock

import pytest
from axes.models import AccessAttempt, AccessLog
from django.core.management import CommandError, call_command
from django.test import TransactionTestCase

from apps.accounts.factories import UserFactory
from apps.core.models import AuditLog
from apps.core.testing import run_while_paused
from apps.subscriptions.models import Subscription
from apps.zakat.factories import ZakatCalculationFactory, ZakatProfileFactory

from . import data_export
from .data_export import RequesterNotMember, resolve_requester, write_shop_export
from .data_registry import STEPS
from .models import ShopMember
from .test_data_removal import populate_shop

pytestmark = pytest.mark.django_db


class _Unseekable(io.RawIOBase):
    """La sortie standard d'un `exec -T` : écriture seule, pas de `seek`."""

    def __init__(self) -> None:
        self.buffer = bytearray()

    def writable(self) -> bool:
        return True

    def write(self, data: Any) -> int:
        self.buffer += data
        return len(data)


def _export(
    shop_id: Any, requester: Any, **storage: Any
) -> tuple[zipfile.ZipFile, Any]:
    out = _Unseekable()
    patches = {'is_storage_configured': mock.Mock(return_value=False), **storage}
    with mock.patch.multiple('apps.shops.data_export', **patches):
        summary = write_shop_export(shop_id, requester, out)
    return zipfile.ZipFile(io.BytesIO(bytes(out.buffer))), summary


def _rows(archive: zipfile.ZipFile, label: str) -> list[dict[str, Any]]:
    return json.loads(archive.read(f'data/{label}.json'))


@pytest.fixture
def shop_data() -> dict[str, Any]:
    data = populate_shop('A')
    teammate = UserFactory(email='teammate@example.com')
    ShopMember.objects.create(
        shop=data['shop'], user=teammate, role=ShopMember.ROLE_STAFF
    )
    ZakatProfileFactory(shop=data['shop'], user=teammate)
    ZakatCalculationFactory(shop=data['shop'], user=teammate)
    for user in (data['owner'], teammate):
        AuditLog.objects.create(
            shop_id=data['shop'].pk,
            user=user,
            action='zakat_created',
            model_name='ZakatCalculation',
            object_id='x',
            object_repr='Zakat',
        )
    Subscription.objects.filter(shop=data['shop']).update(
        stripe_subscription_id='sub_secret', stripe_customer_id='cus_secret'
    )
    data['teammate'] = teammate
    populate_shop('B')
    return data


def test_archive_has_one_json_per_model_and_a_readme(shop_data: dict) -> None:
    archive, summary = _export(shop_data['shop'].pk, shop_data['owner'])
    assert archive.testzip() is None
    names = set(archive.namelist())
    assert 'README.txt' in names
    exported = {step.label for step in STEPS if step.export}
    assert {f'data/{label}.json' for label in exported} <= names
    assert _rows(archive, 'customers.Customer')[0]['name'] == 'ClientA'
    assert summary.rows['orders.Order'] == 1
    readme = archive.read('README.txt').decode()
    assert str(shop_data['shop'].pk) in readme


def test_other_shop_is_not_exported(shop_data: dict) -> None:
    archive, _ = _export(shop_data['shop'].pk, shop_data['owner'])
    content = b''.join(archive.read(name) for name in archive.namelist())
    assert b'ClientB' not in content
    assert b'ArticleB' not in content


def test_secrets_are_never_exported(shop_data: dict) -> None:
    archive, _ = _export(shop_data['shop'].pk, shop_data['owner'])
    content = b''.join(archive.read(name) for name in archive.namelist())
    for secret in (
        b'sub_secret',
        b'cus_secret',
        b'pbkdf2',
        b'token_hash',
        b'idempotency_key',
        b'"password"',
    ):
        assert secret not in content
    names = archive.namelist()
    assert not any('OutstandingToken' in name for name in names)
    assert [name for name in names if 'axes.' in name] == ['data/axes.AccessLog.json']
    users = {row['email']: row for row in _rows(archive, 'accounts.User')}
    assert 'is_superuser' not in users[shop_data['owner'].email]
    assert set(users['teammate@example.com']) == {'id', 'email', 'full_name'}


def test_only_the_requester_zakat_is_exported(shop_data: dict) -> None:
    owner, teammate = shop_data['owner'], shop_data['teammate']
    archive, _ = _export(shop_data['shop'].pk, owner)
    for label in ('zakat.ZakatProfile', 'zakat.ZakatCalculation'):
        assert {row['user_id'] for row in _rows(archive, label)} == {str(owner.pk)}
    # Date de l'accord (art. 9.2.a) : exportée avec le profil.
    assert _rows(archive, 'zakat.ZakatProfile')[0]['consented_at']
    zakat_logs = [
        row
        for row in _rows(archive, 'core.AuditLog')
        if row['action'].startswith('zakat_')
    ]
    assert {row['user_id'] for row in zakat_logs} == {str(owner.pk)}

    archive, _ = _export(shop_data['shop'].pk, teammate)
    rows = _rows(archive, 'zakat.ZakatCalculation')
    assert {row['user_id'] for row in rows} == {str(teammate.pk)}


def _access_log(username: str, ip: str) -> None:
    AccessLog.objects.create(
        username=username,
        ip_address=ip,
        user_agent=f'Navigateur {ip}',
        http_accept='text/html',
        path_info='/api/auth/login/',
        session_hash='hash-secret',
    )


def test_only_the_requester_connections_are_exported(shop_data: dict) -> None:
    owner = shop_data['owner']
    _access_log(owner.email.upper(), '192.0.2.1')
    _access_log('teammate@example.com', '192.0.2.2')
    _access_log('owner-b@example.com', '192.0.2.3')
    AccessAttempt.objects.create(
        username=owner.email,
        ip_address='192.0.2.4',
        user_agent='x',
        http_accept='x',
        path_info='x',
        failures_since_start=1,
    )
    archive, summary = _export(shop_data['shop'].pk, owner)
    rows = _rows(archive, 'axes.AccessLog')
    # `populate_shop` a déjà une connexion du propriétaire (10.0.0.1).
    assert len(rows) == summary.rows['axes.AccessLog'] == 2
    assert {row['ip_address'] for row in rows} == {'10.0.0.1', '192.0.2.1'}
    for row in rows:
        assert set(row) == {'attempt_time', 'logout_time', 'ip_address', 'user_agent'}
    content = b''.join(archive.read(name) for name in archive.namelist())
    for other in (b'192.0.2.2', b'192.0.2.3', b'192.0.2.4', b'hash-secret'):
        assert other not in content

    archive, _ = _export(shop_data['shop'].pk, shop_data['teammate'])
    assert [row['ip_address'] for row in _rows(archive, 'axes.AccessLog')] == [
        '192.0.2.2'
    ]


def test_files_are_included_and_unreadable_ones_counted(shop_data: dict) -> None:
    shop = shop_data['shop']

    def download(key: str) -> bytes:
        if key == shop.logo_object_key:
            raise OSError('absent')
        return f'contenu {key}'.encode()

    archive, summary = _export(
        shop.pk,
        shop_data['owner'],
        is_storage_configured=mock.Mock(return_value=True),
        download_bytes=mock.Mock(side_effect=download),
    )
    files = [name for name in archive.namelist() if name.startswith('files/')]
    assert f'files/{shop_data["page"].logo_object_key}' in files
    assert f'files/{shop.logo_object_key}' not in files
    assert summary.files == len(files) == 3
    assert summary.missing_files == 1


def test_resolve_requester() -> None:
    data = populate_shop('A')
    assert resolve_requester(data['shop'].pk, None) == data['owner']
    assert resolve_requester(data['shop'].pk, 'OWNER-A@example.com') == data['owner']
    populate_shop('B')
    with pytest.raises(RequesterNotMember):
        resolve_requester(data['shop'].pk, 'owner-b@example.com')


def test_command_writes_the_archive_to_a_file(tmp_path: Any) -> None:
    data = populate_shop('A')
    target = tmp_path / 'export.zip'
    err = io.StringIO()
    with mock.patch('apps.shops.data_export.is_storage_configured', return_value=False):
        call_command(
            'export_shop_data',
            str(data['shop'].pk),
            '--output',
            str(target),
            stderr=err,
        )
    assert zipfile.ZipFile(target).testzip() is None
    assert 'lignes' in err.getvalue()
    with pytest.raises(CommandError, match='pas membre'):
        call_command(
            'export_shop_data',
            str(data['shop'].pk),
            '--requester-email',
            'inconnu@example.com',
        )


def test_case_variant_accounts_keep_their_own_connections() -> None:
    """Deux comptes à la même adresse à la casse près : chacun ses connexions, et
    le demandeur désigné par son adresse exacte."""
    data = populate_shop('A')
    twin = UserFactory(email=data['owner'].email.upper())
    ShopMember.objects.create(shop=data['shop'], user=twin, role=ShopMember.ROLE_STAFF)
    _access_log(twin.email, '192.0.2.9')
    assert resolve_requester(data['shop'].pk, twin.email) == twin
    assert resolve_requester(data['shop'].pk, data['owner'].email) == data['owner']
    with pytest.raises(RequesterNotMember):
        resolve_requester(data['shop'].pk, 'Owner-A@example.com')
    archive, _ = _export(data['shop'].pk, data['owner'])
    assert [row['ip_address'] for row in _rows(archive, 'axes.AccessLog')] == [
        '10.0.0.1'
    ]
    archive, _ = _export(data['shop'].pk, twin)
    assert [row['ip_address'] for row in _rows(archive, 'axes.AccessLog')] == [
        '192.0.2.9'
    ]


class ExportSnapshotTest(TransactionTestCase):
    """L'archive est une seule image de la base : ce qui est validé pendant
    l'export n'y entre pas."""

    serialized_rollback = True

    def test_rows_committed_during_the_export_are_left_out(self) -> None:
        data = populate_shop('A')
        owner = data['owner']
        out = _Unseekable()

        def export() -> object:
            with mock.patch(
                'apps.shops.data_export.is_storage_configured', return_value=False
            ):
                return write_shop_export(data['shop'].pk, owner, out)

        results = run_while_paused(
            # Modèles écrits, connexions pas encore lues.
            pause=(data_export, '_write_access_log'),
            held=export,
            other=lambda: _access_log(owner.email, '192.0.2.77'),
        )
        self.assertNotIsInstance(results['held'], BaseException)
        archive = zipfile.ZipFile(io.BytesIO(bytes(out.buffer)))
        ips = [row['ip_address'] for row in _rows(archive, 'axes.AccessLog')]
        self.assertEqual(ips, ['10.0.0.1'])
        self.assertTrue(AccessLog.objects.filter(ip_address='192.0.2.77').exists())
