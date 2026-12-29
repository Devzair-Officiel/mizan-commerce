"""Suppression de toutes les données d'une boutique (`delete_shop_data`).

Base de données en une transaction, dans l'ordre de `data_registry.STEPS`, puis
fichiers du bucket une fois la transaction validée : un fichier qui résiste est
journalisé (clé seule) sans interrompre. Le journal ne porte ni nom ni contenu :
id de la boutique, nombres et date.

Une boutique déjà supprimée se reprend explicitement (`already_deleted`) : les
fichiers restés sous ses préfixes et ses lignes de journal. Jamais `NO_SHOP_ID`,
qui regroupe les lignes de journal des comptes sans boutique.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.core.audit import NO_SHOP_ID
from apps.core.models import AuditLog
from apps.core.storage import (
    StorageListError,
    delete_object,
    is_storage_configured,
    list_object_keys,
)
from apps.invoices.models import Invoice
from apps.ocr.models import UploadedDocument
from apps.products.models import Product, ProductImage, ProductVariant
from apps.public_pages.models import PublicPage
from apps.quotes.models import Quote
from apps.subscriptions.models import Subscription

from .data_registry import STEPS, Scope
from .models import DataRequest, Shop, ShopMember

logger = logging.getLogger(__name__)


class ShopRemovalRefused(Exception):
    """Suppression impossible en l'état ; le message dit quoi faire."""


@dataclass
class RemovalReport:
    shop_id: UUID
    shop_found: bool
    # Lignes par modèle (`app.Model`) : à supprimer (simulation) ou supprimées.
    counts: dict[str, int] = field(default_factory=dict)
    file_keys: int = 0
    # None : stockage non configuré ; False : le bucket n'a pas pu être listé.
    listing_ok: bool | None = None
    files_deleted: int = 0
    files_failed: int = 0
    executed: bool = False
    # Pages publiques dont le préfixe `public_pages/<id>/` est traité : ids à
    # recopier dans le registre (introuvables une fois les lignes supprimées).
    public_pages: list[UUID] = field(default_factory=list)


STRIPE_STEPS = (
    "L'abonnement Stripe de cette boutique est encore actif.\n"
    '1. Dans le tableau de bord Stripe, annulez-le immédiatement '
    '(pas en fin de période).\n'
    "2. Attendez le webhook : le statut de l'abonnement passe à « cancelled ».\n"
    '3. Relancez cette commande.'
)


NOT_FOUND = (
    'Aucune boutique {shop_id}. Si elle a déjà été supprimée, relancez avec '
    '--already-deleted pour reprendre ses restes (journal, fichiers).'
)


def check_target(shop_id: UUID, *, already_deleted: bool) -> bool:
    """Refuse `NO_SHOP_ID` et un `already_deleted` qui ne correspond pas à la
    base ; renvoie l'existence de la boutique."""
    if shop_id == NO_SHOP_ID:
        raise ShopRemovalRefused(
            "Cet id regroupe le journal des comptes sans boutique : ce n'est pas "
            'une boutique.'
        )
    found = Shop.objects.filter(pk=shop_id).exists()
    if found and already_deleted:
        raise ShopRemovalRefused(
            'La boutique existe : --already-deleted ne s’applique pas. Relancez '
            'avec --confirm-name "<nom exact>".'
        )
    return found


def check_stripe(shop_id: UUID) -> None:
    """Refus tant qu'un abonnement Stripe n'est pas résilié."""
    if (
        Subscription.objects.filter(shop_id=shop_id)
        .exclude(stripe_subscription_id='')
        .exclude(status=Subscription.STATUS_CANCELLED)
        .exists()
    ):
        raise ShopRemovalRefused(STRIPE_STEPS)


def build_scope(shop_id: UUID) -> Scope:
    """Comptes membres de cette seule boutique, supprimés avec elle ; un compte
    membre d'une autre boutique est gardé (seule son adhésion part)."""
    others = ShopMember.objects.exclude(shop_id=shop_id).values('user_id')
    users = User.objects.filter(shop_memberships__shop_id=shop_id).exclude(
        pk__in=others
    )
    if users.filter(is_staff=True).exists() or users.filter(is_superuser=True).exists():
        raise ShopRemovalRefused(
            "Un compte d'administration de Mizan (is_staff ou is_superuser) "
            "n'appartient "
            "qu'à cette boutique : retirez-le de la boutique d'abord."
        )
    rows = list(users.values_list('pk', 'email'))
    return Scope(
        shop_id=shop_id,
        user_ids=tuple(pk for pk, _ in rows),
        emails=tuple(email for _, email in rows),
    )


def stored_file_keys(shop_id: UUID) -> set[str]:
    """Clés connues de la base : logos (boutique, page publique, figés sur les
    factures, avoirs et devis), photos, documents importés."""
    keys = set(
        Shop.objects.filter(pk=shop_id).values_list('logo_object_key', flat=True)
    )
    for model in (Invoice, Quote):
        keys |= set(
            model.objects.filter(shop_id=shop_id).values_list(
                'presentation__logo_object_key', flat=True
            )
        )
    keys |= set(
        ProductImage.objects.filter(shop_id=shop_id).values_list(
            'object_key', flat=True
        )
    )
    keys |= set(
        UploadedDocument.objects.filter(shop_id=shop_id).values_list(
            'object_key', flat=True
        )
    )
    for logo, cover in PublicPage.objects.filter(shop_id=shop_id).values_list(
        'logo_object_key', 'cover_object_key'
    ):
        keys |= {logo, cover}
    return {key for key in keys if isinstance(key, str) and key}


def _prefixes(shop_id: UUID, pages: list[UUID]) -> list[str]:
    """Préfixes d'upload, id complet et barre finale : jamais celui d'une autre
    boutique dont l'id commencerait pareil."""
    return [
        f'exports/{shop_id}/',
        f'ocr/{shop_id}/',
        f'products/{shop_id}/',
        f'shops/{shop_id}/',
        *(f'public_pages/{page_id}/' for page_id in pages),
    ]


@dataclass
class _Files:
    """Lu en base avant suppression des lignes : clés connues, préfixes."""

    keys: set[str]
    prefixes: list[str]
    pages: list[UUID]


def _known_files(shop_id: UUID) -> _Files:
    pages = list(
        PublicPage.objects.filter(shop_id=shop_id)
        .order_by('pk')
        .values_list('pk', flat=True)
    )
    # Hors de `stored_file_keys`, qui sert aussi à l'export : une archive n'en
    # contient jamais une autre.
    archives = (
        DataRequest.objects.filter(shop_id=shop_id)
        .exclude(object_key='')
        .values_list('object_key', flat=True)
    )
    return _Files(
        keys=stored_file_keys(shop_id) | set(archives),
        prefixes=_prefixes(shop_id, pages),
        pages=pages,
    )


def _file_keys(files: _Files, report: RemovalReport) -> set[str]:
    """Clés de la base et, si le bucket se liste, fichiers orphelins des préfixes."""
    report.public_pages = list(files.pages)
    if not is_storage_configured():
        report.listing_ok = None
        return set()
    keys = set(files.keys)
    try:
        for prefix in files.prefixes:
            keys |= set(list_object_keys(prefix))
        report.listing_ok = True
    except StorageListError:
        report.listing_ok = False
    report.file_keys = len(keys)
    return keys


def _counts(scope: Scope) -> dict[str, int]:
    """Simulation : une étape partielle est comptée par l'étape complète qui suit."""
    full = {step.label for step in STEPS if step.export}
    return {
        step.label: step.queryset(scope).count()
        for step in STEPS
        if step.export or step.label not in full
    }


def plan_shop_removal(shop_id: UUID) -> RemovalReport:
    """Ce que `remove_shop_data` supprimerait ; refus Stripe compris."""
    report = RemovalReport(
        shop_id=shop_id,
        shop_found=check_target(shop_id, already_deleted=False),
    )
    if report.shop_found:
        check_stripe(shop_id)
        report.counts = _counts(build_scope(shop_id))
    else:
        report.counts = {
            'core.AuditLog': AuditLog.objects.filter(shop_id=shop_id).count()
        }
    _file_keys(_known_files(shop_id), report)
    return report


def _lock(shop_id: UUID) -> Shop:
    """Boutique, puis articles, puis formats par id : l'ordre des verrous du stock."""
    shop = Shop.objects.select_for_update().get(pk=shop_id)
    list(
        Product.objects.select_for_update()
        .filter(shop_id=shop_id)
        .order_by('pk')
        .values_list('pk')
    )
    list(
        ProductVariant.objects.select_for_update()
        .filter(shop_id=shop_id)
        .order_by('pk')
        .values_list('pk')
    )
    return shop


def _delete_rows(shop_id: UUID, confirm_name: str, report: RemovalReport) -> _Files:
    """Supprime les lignes ; les clés de fichiers sont lues sous les verrous,
    juste avant : un logo ou une photo ajouté entre-temps est compris."""
    with transaction.atomic():
        shop = _lock(shop_id)
        if confirm_name != shop.name:
            raise ShopRemovalRefused(
                '--confirm-name ne correspond pas exactement au nom de la boutique.'
            )
        check_stripe(shop_id)
        scope = build_scope(shop_id)
        files = _known_files(shop_id)
        for step in STEPS:
            _total, per_model = step.queryset(scope).delete()
            for label, count in per_model.items():
                report.counts[label] = report.counts.get(label, 0) + count
    return files


def remove_shop_data(
    shop_id: UUID, confirm_name: str | None, *, already_deleted: bool = False
) -> RemovalReport:
    """Supprime la boutique, ses comptes propres et ses fichiers.

    `confirm_name` : nom exact de la boutique, exigé tant qu'elle existe.
    `already_deleted` : boutique déjà supprimée, restes seulement ; exigé quand
    l'id ne correspond à aucune boutique (faute de frappe, mauvais id).
    """
    report = RemovalReport(
        shop_id=shop_id,
        shop_found=check_target(shop_id, already_deleted=already_deleted),
        executed=True,
    )
    if report.shop_found:
        if not confirm_name:
            raise ShopRemovalRefused(
                '--confirm-name "<nom exact>" est obligatoire avec --execute.'
            )
        files = _delete_rows(shop_id, confirm_name, report)
    elif already_deleted:
        files = _known_files(shop_id)
        _total, per_model = AuditLog.objects.filter(shop_id=shop_id).delete()
        report.counts = dict(per_model)
    else:
        raise ShopRemovalRefused(NOT_FOUND.format(shop_id=shop_id))
    # Bucket listé après validation : aucun appel réseau sous les verrous.
    keys = _file_keys(files, report)
    for key in sorted(keys):
        if delete_object(key):
            report.files_deleted += 1
        else:
            report.files_failed += 1
    logger.info(
        'Données de la boutique %s supprimées le %s : '
        '%s lignes, %s fichiers, %s échecs',
        shop_id,
        timezone.now().isoformat(),
        sum(report.counts.values()),
        report.files_deleted,
        report.files_failed,
    )
    return report
