"""Suppression des données d'une boutique (`data_registry`, `data_removal`,
`delete_shop_data`).

Les contraintes de clé étrangère sont vérifiées tout de suite
(`SET CONSTRAINTS ALL IMMEDIATE`) : sans cela, PostgreSQL les reporte au commit,
qu'un test n'atteint jamais, et un ordre de suppression faux passerait.
"""

from __future__ import annotations

from io import StringIO
from typing import Any
from unittest import mock

import pytest
from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from django.apps import apps
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction
from django.db.models import Model, Q
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.factories import UserFactory
from apps.accounts.models import User
from apps.comms.factories import (
    DocumentEmailFactory,
    DocumentShareLinkFactory,
    MessageSettingsFactory,
    PreparedMessageFactory,
)
from apps.core.audit import NO_SHOP_ID
from apps.core.models import AuditLog
from apps.core.storage import StorageListError
from apps.customers.factories import CustomerFactory
from apps.invoices.factories import (
    DocumentSequenceFactory,
    InvoiceFactory,
    InvoiceLineFactory,
)
from apps.invoices.models import Invoice
from apps.loyalty.factories import (
    LoyaltyCardFactory,
    LoyaltyProgramFactory,
    LoyaltyTransactionFactory,
)
from apps.notes.factories import NoteFactory, ReminderFactory, ReminderSettingsFactory
from apps.ocr.factories import (
    OcrResultFactory,
    ProductScanUsageFactory,
    SupplierLineMatchFactory,
    UploadedDocumentFactory,
)
from apps.orders.factories import OrderFactory, OrderItemFactory
from apps.products.factories import (
    ProductFactory,
    ProductImageFactory,
    ProductVariantFactory,
)
from apps.products.models import ProductVariant
from apps.public_pages.factories import (
    ContactButtonFactory,
    PublicCatalogVisibilityFactory,
    PublicPageFactory,
    PublicPageSectionFactory,
)
from apps.quotes.factories import QuoteFactory, QuoteLineFactory
from apps.quotes.models import Quote
from apps.stock.factories import StockMovementFactory
from apps.subscriptions.factories import SubscriptionFactory
from apps.subscriptions.models import Subscription, SubscriptionPlan
from apps.zakat.factories import (
    ZakatCalculationFactory,
    ZakatProfileFactory,
    ZakatReceivableFollowUpFactory,
)

from .data_registry import EXCLUDED, STEPS, Scope
from . import data_removal
from .data_removal import (
    ShopRemovalRefused,
    build_scope,
    plan_shop_removal,
    remove_shop_data,
    stored_file_keys,
)
from .factories import ShopFactory, ShopMemberFactory
from .models import Shop, ShopMember

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def immediate_constraints() -> None:
    with connection.cursor() as cursor:
        cursor.execute('SET CONSTRAINTS ALL IMMEDIATE')


def _axes(email: str) -> None:
    request = {
        'user_agent': 'test',
        'ip_address': '10.0.0.1',
        'username': email,
        'http_accept': '*/*',
        'path_info': '/api/auth/login/',
    }
    AccessAttempt.objects.create(
        **request, get_data='', post_data='', failures_since_start=1
    )
    AccessLog.objects.create(**request)
    AccessFailureLog.objects.create(**request)


def populate_shop(tag: str) -> dict[str, Any]:
    """Une ligne de chaque modèle relié à la boutique ; noms marqués par `tag`."""
    shop = ShopFactory(name=f'Boutique {tag}')
    owner = UserFactory(email=f'owner-{tag.lower()}@example.com')
    member = ShopMemberFactory(shop=shop, user=owner, role=ShopMember.ROLE_OWNER)
    customer = CustomerFactory(shop=shop, name=f'Client{tag}', email=f'c-{tag}@ex.fr')
    product = ProductFactory(shop=shop, name=f'Article{tag}')
    pool = ProductVariantFactory(product=product, is_stock_pool=True)
    ProductVariant.objects.filter(product=product, is_stock_pool=False).update(
        stock_source=pool
    )
    StockMovementFactory(variant=pool, created_by=owner)
    order = OrderFactory(shop=shop, customer=customer)
    OrderItemFactory(order=order, variant=pool)
    NoteFactory(shop=shop, author=owner, customer=customer, order=order)
    ReminderFactory(shop=shop, author=owner, customer=customer, assigned_to=member)
    ReminderSettingsFactory(shop=shop)
    invoice = InvoiceFactory(shop=shop, customer=customer, order=order, issued=True)
    InvoiceLineFactory(invoice=invoice)
    credit = InvoiceFactory(shop=shop, credit_note=True, credited_invoice=invoice)
    InvoiceLineFactory(invoice=credit)
    DocumentSequenceFactory(shop=shop)
    quote = QuoteFactory(shop=shop, customer=customer, invoiced=True)
    QuoteLineFactory(quote=quote)
    PreparedMessageFactory(shop=shop, customer=customer)
    MessageSettingsFactory(shop=shop)
    DocumentEmailFactory(shop=shop, document=invoice)
    DocumentShareLinkFactory(shop=shop, document=invoice)
    LoyaltyProgramFactory(shop=shop)
    card = LoyaltyCardFactory(shop=shop, customer=customer)
    LoyaltyTransactionFactory(card=card, order=order, created_by=owner)
    ZakatProfileFactory(shop=shop, user=owner)
    ZakatReceivableFollowUpFactory(
        calculation=ZakatCalculationFactory(shop=shop, user=owner)
    )
    document = UploadedDocumentFactory(
        shop=shop,
        uploaded_by_user=owner,
        object_key=f'ocr/{shop.pk}/supplier-invoices/{tag}.pdf',
    )
    OcrResultFactory(shop=shop, uploaded_document=document)
    SupplierLineMatchFactory(variant=pool, created_by=owner)
    ProductScanUsageFactory(shop=shop)
    page = PublicPageFactory(shop=shop, slug=f'page-{tag.lower()}')
    page.logo_object_key = f'public_pages/{page.pk}/logo-{tag}.png'
    page.save(update_fields=['logo_object_key'])
    PublicPageSectionFactory(page=page)
    PublicCatalogVisibilityFactory(page=page, product=product)
    ContactButtonFactory(page=page)
    ProductImageFactory(
        product=product, object_key=f'products/{shop.pk}/{product.pk}/{tag}.jpg'
    )
    shop.logo_object_key = f'shops/{shop.pk}/logo-{tag}.png'
    shop.save(update_fields=['logo_object_key'])
    SubscriptionFactory(shop=shop, plan=SubscriptionPlan.objects.get(code='boutique'))
    RefreshToken.for_user(owner)
    _axes(owner.email)
    AuditLog.objects.create(
        shop_id=shop.pk,
        user=owner,
        action='customer_activity_export',
        model_name='Customer',
        object_id=str(customer.pk),
        object_repr=customer.display_name,
        changes={'rows': 1},
    )
    return {
        'shop': shop,
        'owner': owner,
        'customer': customer,
        'product': product,
        'page': page,
    }


def _counts(shop: Shop) -> dict[str, int]:
    """Lignes par étape pour une boutique existante (comptes compris)."""
    scope = Scope(
        shop_id=shop.pk,
        user_ids=tuple(shop.members.values_list('user_id', flat=True)),
        emails=tuple(shop.members.values_list('user__email', flat=True)),
    )
    return {
        f'{index}:{step.label}': step.queryset(scope).count()
        for index, step in enumerate(STEPS)
    }


def _remove(shop: Shop) -> Any:
    with mock.patch(
        'apps.shops.data_removal.is_storage_configured', return_value=False
    ):
        return remove_shop_data(shop.pk, shop.name)


# ── Registre ──────────────────────────────────────────────────────────────────


def _reaches_shop(model: type[Model], seen: frozenset[type[Model]]) -> bool:
    for field in model._meta.concrete_fields:
        target = field.related_model if field.is_relation else None
        if target is None or target in seen:
            continue
        if target is Shop or _reaches_shop(target, seen | {model}):
            return True
    return False


def test_registry_covers_every_model_linked_to_shop() -> None:
    linked = {
        model._meta.label
        for model in apps.get_models()
        if model is Shop or _reaches_shop(model, frozenset())
    }
    covered = {step.label for step in STEPS} | set(EXCLUDED)
    assert linked - covered == set(), (
        'Modèles reliés à Shop absents de data_registry (STEPS ou EXCLUDED)'
    )
    for label in EXCLUDED:
        assert apps.get_model(label)


def test_registry_deletes_credit_notes_before_invoices() -> None:
    labels = [(step.label, step.export) for step in STEPS]
    assert labels.index(('invoices.Invoice', False)) < labels.index(
        ('invoices.Invoice', True)
    )


def test_invoices_before_credit_notes_would_fail() -> None:
    """Garde-fou du test : sans l'étape des avoirs, la contrainte casse."""
    data = populate_shop('Z')
    with pytest.raises(IntegrityError), transaction.atomic():
        Invoice.objects.filter(shop=data['shop'], kind=Invoice.KIND_INVOICE).delete()


# ── Simulation et suppression ─────────────────────────────────────────────────


def test_dry_run_changes_nothing() -> None:
    data = populate_shop('A')
    before = _counts(data['shop'])
    with mock.patch('apps.shops.data_removal.delete_object') as delete:
        report = plan_shop_removal(data['shop'].pk)
        out = StringIO()
        call_command('delete_shop_data', str(data['shop'].pk), stdout=out)
    assert _counts(data['shop']) == before
    delete.assert_not_called()
    assert report.counts['customers.Customer'] == 1
    assert 'Simulation' in out.getvalue()


def test_delete_removes_shop_and_keeps_other_shop_intact() -> None:
    a, b = populate_shop('A'), populate_shop('B')
    before_b = _counts(b['shop'])
    report = _remove(a['shop'])
    assert not Shop.objects.filter(pk=a['shop'].pk).exists()
    assert not User.objects.filter(pk=a['owner'].pk).exists()
    assert not AccessLog.objects.filter(username=a['owner'].email).exists()
    assert report.counts['invoices.Invoice'] == 3
    assert _counts(b['shop']) == before_b


def test_audit_log_keeps_no_trace_of_deleted_shop() -> None:
    data = populate_shop('A')
    names = [data['customer'].display_name, data['product'].name]
    _remove(data['shop'])
    assert not AuditLog.objects.filter(shop_id=data['shop'].pk).exists()
    for name in names:
        assert not AuditLog.objects.filter(
            Q(object_repr__icontains=name) | Q(changes__icontains=name)
        ).exists()


def test_member_of_another_shop_is_kept() -> None:
    a, b = populate_shop('A'), populate_shop('B')
    shared = UserFactory(email='shared@example.com')
    ShopMember.objects.create(shop=a['shop'], user=shared, role=ShopMember.ROLE_STAFF)
    ShopMember.objects.create(shop=b['shop'], user=shared, role=ShopMember.ROLE_STAFF)
    RefreshToken.for_user(shared)
    _axes(shared.email)
    assert shared.pk not in build_scope(a['shop'].pk).user_ids
    _remove(a['shop'])
    assert User.objects.filter(pk=shared.pk).exists()
    assert ShopMember.objects.filter(shop=b['shop'], user=shared).exists()
    assert shared.outstandingtoken_set.exists()
    assert AccessLog.objects.filter(username=shared.email).exists()


def test_staff_account_blocks_removal() -> None:
    data = populate_shop('A')
    User.objects.filter(pk=data['owner'].pk).update(is_staff=True)
    with pytest.raises(ShopRemovalRefused):
        plan_shop_removal(data['shop'].pk)


@pytest.mark.parametrize(
    'status', [Subscription.STATUS_ACTIVE, Subscription.STATUS_PAST_DUE]
)
def test_live_stripe_subscription_refuses(status: str) -> None:
    data = populate_shop('A')
    Subscription.objects.filter(shop=data['shop']).update(
        stripe_subscription_id='sub_123', status=status
    )
    with pytest.raises(ShopRemovalRefused, match='webhook'):
        plan_shop_removal(data['shop'].pk)
    with pytest.raises(CommandError, match='Relancez'):
        call_command(
            'delete_shop_data',
            str(data['shop'].pk),
            '--execute',
            '--confirm-name',
            data['shop'].name,
        )
    assert Shop.objects.filter(pk=data['shop'].pk).exists()


def test_cancelled_stripe_subscription_allows_removal() -> None:
    data = populate_shop('A')
    Subscription.objects.filter(shop=data['shop']).update(
        stripe_subscription_id='sub_123', status=Subscription.STATUS_CANCELLED
    )
    _remove(data['shop'])
    assert not Shop.objects.filter(pk=data['shop'].pk).exists()


def test_execute_requires_the_exact_name() -> None:
    data = populate_shop('A')
    shop_id = str(data['shop'].pk)
    with pytest.raises(CommandError, match='--execute exige --confirm-name'):
        call_command('delete_shop_data', shop_id, '--execute')
    with pytest.raises(ShopRemovalRefused, match='obligatoire'):
        remove_shop_data(data['shop'].pk, None)
    with pytest.raises(CommandError, match='ne correspond pas'):
        call_command(
            'delete_shop_data', shop_id, '--execute', '--confirm-name', 'boutique a'
        )
    assert Shop.objects.filter(pk=shop_id).exists()


def test_rerun_requires_already_deleted() -> None:
    data = populate_shop('A')
    shop_id = data['shop'].pk
    _remove(data['shop'])
    AuditLog.objects.create(shop_id=shop_id, action='x', model_name='Shop')
    with pytest.raises(CommandError, match='--already-deleted'):
        call_command('delete_shop_data', str(shop_id), '--execute')
    with pytest.raises(ShopRemovalRefused, match='--already-deleted'):
        _remove(data['shop'])
    assert AuditLog.objects.filter(shop_id=shop_id).exists()
    out = StringIO()
    with mock.patch(
        'apps.shops.data_removal.is_storage_configured', return_value=False
    ):
        call_command('delete_shop_data', str(shop_id), stdout=out)
        call_command(
            'delete_shop_data',
            str(shop_id),
            '--execute',
            '--already-deleted',
            stdout=out,
        )
    text = out.getvalue()
    assert 'Aucune boutique' in text and '--already-deleted' in text
    assert 'déjà supprimée' in text
    assert not AuditLog.objects.filter(shop_id=shop_id).exists()


def test_already_deleted_is_refused_for_an_existing_shop() -> None:
    data = populate_shop('A')
    with pytest.raises(CommandError, match='La boutique existe'):
        call_command(
            'delete_shop_data', str(data['shop'].pk), '--execute', '--already-deleted'
        )
    with pytest.raises(CommandError, match='avec --execute'):
        call_command('delete_shop_data', str(data['shop'].pk), '--already-deleted')
    assert Shop.objects.filter(pk=data['shop'].pk).exists()


def test_no_shop_id_is_refused() -> None:
    """Le journal des comptes sans boutique n'est jamais repris pour une boutique."""
    row = AuditLog.objects.create(
        shop_id=NO_SHOP_ID, action='user_deactivated', model_name='User'
    )
    for extra in ([], ['--execute', '--already-deleted']):
        with pytest.raises(CommandError, match='comptes sans boutique'):
            call_command('delete_shop_data', str(NO_SHOP_ID), *extra)
    with pytest.raises(ShopRemovalRefused):
        remove_shop_data(NO_SHOP_ID, None, already_deleted=True)
    assert AuditLog.objects.filter(pk=row.pk).exists()


def test_file_keys_are_read_under_the_locks() -> None:
    data = populate_shop('A')
    known = data_removal._known_files

    def under_locks(shop_id: Any) -> Any:
        assert connection.in_atomic_block
        assert Shop.objects.filter(pk=shop_id).exists()
        return known(shop_id)

    with mock.patch.object(
        data_removal, '_known_files', side_effect=under_locks
    ) as spy:
        _remove(data['shop'])
    spy.assert_called_once()


def test_logs_carry_no_name(caplog: pytest.LogCaptureFixture) -> None:
    data = populate_shop('A')
    with caplog.at_level('INFO', logger='apps.shops.data_removal'):
        _remove(data['shop'])
    text = caplog.text
    assert str(data['shop'].pk) in text
    for name in (data['shop'].name, data['customer'].display_name, data['owner'].email):
        assert name not in text


# ── Fichiers du bucket ────────────────────────────────────────────────────────


def _bucket(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    """Clés connues de la base pour A et B, plus un orphelin sous chaque préfixe."""
    keys = []
    for data in (a, b):
        shop, page = data['shop'], data['page']
        keys += [
            shop.logo_object_key,
            page.logo_object_key,
            f'ocr/{shop.pk}/supplier-invoices/orphan.pdf',
            f'products/{shop.pk}/orphan.jpg',
            f'shops/{shop.pk}/old-logo.png',
            f'public_pages/{page.pk}/old-cover.jpg',
        ]
        keys += list(shop.product_images.values_list('object_key', flat=True))
        keys += list(shop.uploaded_documents.values_list('object_key', flat=True))
    return keys


def _storage(bucket: list[str], **overrides: Any) -> Any:
    patches = {
        'is_storage_configured': mock.Mock(return_value=True),
        'list_object_keys': mock.Mock(
            side_effect=lambda prefix: [k for k in bucket if k.startswith(prefix)]
        ),
        'delete_object': mock.Mock(return_value=True),
        **overrides,
    }
    return mock.patch.multiple('apps.shops.data_removal', **patches), patches


def test_files_of_the_shop_only_are_deleted_after_the_rows() -> None:
    a, b = populate_shop('A'), populate_shop('B')
    bucket = _bucket(a, b)
    a_keys = {k for k in bucket if str(a['shop'].pk) in k or str(a['page'].pk) in k}
    patcher, patches = _storage(bucket)
    with patcher:
        plan = plan_shop_removal(a['shop'].pk)
        assert plan.file_keys == len(a_keys)
        patches['delete_object'].assert_not_called()

        def delete(key: str) -> bool:
            assert not Shop.objects.filter(pk=a['shop'].pk).exists()
            return True

        patches['delete_object'].side_effect = delete
        report = remove_shop_data(a['shop'].pk, a['shop'].name)
    deleted = {c.args[0] for c in patches['delete_object'].call_args_list}
    assert deleted == a_keys
    assert report.files_deleted == len(a_keys)
    prefixes = {c.args[0] for c in patches['list_object_keys'].call_args_list}
    assert f'products/{a["shop"].pk}/' in prefixes
    assert all(p.endswith('/') for p in prefixes)


def test_logos_frozen_on_documents_are_known_keys() -> None:
    a, b = populate_shop('A'), populate_shop('B')
    frozen = {}
    for data, model in ((a, Invoice), (b, Quote)):
        key = f'shops/{data["shop"].pk}/frozen-{model.__name__}.png'
        model.objects.filter(shop=data['shop']).update(
            presentation={'logo_object_key': key, 'siret': '1'}
        )
        frozen[model] = key
    assert frozen[Invoice] in stored_file_keys(a['shop'].pk)
    assert frozen[Quote] in stored_file_keys(b['shop'].pk)
    assert frozen[Quote] not in stored_file_keys(a['shop'].pk)
    # Sans droit de lister, la clé figée est supprimée quand même.
    patcher, patches = _storage(
        _bucket(a, b), list_object_keys=mock.Mock(side_effect=StorageListError('x'))
    )
    with patcher:
        remove_shop_data(a['shop'].pk, a['shop'].name)
    deleted = {c.args[0] for c in patches['delete_object'].call_args_list}
    assert frozen[Invoice] in deleted and frozen[Quote] not in deleted


def test_missing_list_permission_skips_the_sweep() -> None:
    a, b = populate_shop('A'), populate_shop('B')
    patcher, patches = _storage(
        _bucket(a, b), list_object_keys=mock.Mock(side_effect=StorageListError('x'))
    )
    out = StringIO()
    with patcher:
        call_command(
            'delete_shop_data',
            str(a['shop'].pk),
            '--execute',
            '--confirm-name',
            a['shop'].name,
            stdout=out,
        )
    deleted = {c.args[0] for c in patches['delete_object'].call_args_list}
    assert a['shop'].logo_object_key in deleted
    assert not any('orphan' in key for key in deleted)
    assert 'ne peut pas être listé' in out.getvalue()
    assert not Shop.objects.filter(pk=a['shop'].pk).exists()


def test_file_failure_does_not_interrupt() -> None:
    a, b = populate_shop('A'), populate_shop('B')
    patcher, patches = _storage(
        _bucket(a, b), delete_object=mock.Mock(side_effect=[False] + [True] * 20)
    )
    with patcher:
        report = remove_shop_data(a['shop'].pk, a['shop'].name)
    assert report.files_failed == 1
    assert report.files_deleted == report.file_keys - 1
    assert not Shop.objects.filter(pk=a['shop'].pk).exists()


def test_public_pages_are_listed_for_the_registry() -> None:
    a, b = populate_shop('A'), populate_shop('B')
    patcher, _ = _storage(_bucket(a, b))
    outs = []
    with patcher:
        for extra in ((), ('--execute', '--confirm-name', a['shop'].name)):
            out = StringIO()
            call_command('delete_shop_data', str(a['shop'].pk), *extra, stdout=out)
            outs.append(out.getvalue())
    for text in outs:
        assert f'Pages publiques traitées (ids à recopier dans le registre) : {a["page"].pk}' in text  # noqa: E501
        assert str(b['page'].pk) not in text
