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

from axes.models import AccessAttempt, AccessFailureLog, AccessLog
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

from .data_registry import STEPS, Scope, Step
from .models import DataRequest, Shop, ShopMember

logger = logging.getLogger(__name__)


class ShopRemovalRefused(Exception):
    """Suppression impossible en l'état ; le message dit quoi faire, `code` sert
    à la suppression différée (`shop_deletion`)."""

    def __init__(self, message: str, code: str = 'refused') -> None:
        super().__init__(message)
        self.code = code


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


MISMATCH = (
    'Étape {label} : des lignes étrangères à cette boutique auraient été '
    'supprimées, ou le compte ne tombe pas juste. Tout a été annulé, rien n’est '
    'supprimé.'
)
# Lignes emportées par une étape sans figurer au registre : elles n'existent que
# rattachées à une ligne déjà contrôlée.
OWNED_CASCADES = frozenset(
    {
        'token_blacklist.BlacklistedToken',
        'accounts.User_groups',
        'accounts.User_user_permissions',
    }
)
# Journaux sans clé étrangère : aucun verrou n'y retient une nouvelle ligne.
JOURNALS = frozenset({AccessAttempt, AccessFailureLog, AccessLog, AuditLog})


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
        raise ShopRemovalRefused(STRIPE_STEPS, 'subscription_active')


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
            "qu'à cette boutique : retirez-le de la boutique d'abord.",
            'staff_account',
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


def file_prefixes(shop_id: UUID, pages: list[UUID]) -> list[str]:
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
class ShopFiles:
    """Lu en base avant suppression des lignes : clés connues, préfixes."""

    keys: set[str]
    prefixes: list[str]
    pages: list[UUID]


def known_files(shop_id: UUID) -> ShopFiles:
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
    return ShopFiles(
        keys=stored_file_keys(shop_id) | set(archives),
        prefixes=file_prefixes(shop_id, pages),
        pages=pages,
    )


def _file_keys(files: ShopFiles, report: RemovalReport) -> set[str]:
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
    _file_keys(known_files(shop_id), report)
    return report


def lock_shop(shop_id: UUID) -> Shop:
    """Boutique, puis articles, puis formats par id (l'ordre des verrous du stock),
    enfin les comptes des membres : aucun n'entre dans une autre boutique, ni ne
    se connecte, pendant la suppression."""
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
    list(
        User.objects.select_for_update()
        .filter(pk__in=ShopMember.objects.filter(shop_id=shop_id).values('user_id'))
        .order_by('pk')
        .values_list('pk')
    )
    return shop


def _delete_step(step: Step, scope: Scope, report: RemovalReport) -> None:
    """Une étape du registre ; refuse, donc annule tout, si elle touche une ligne
    d'une autre boutique, directement ou par cascade."""
    rows = step.queryset(scope)
    expected = rows.count()
    foreign = rows.exclude(step.owned(scope)).exists()
    if foreign:
        raise ShopRemovalRefused(MISMATCH.format(label=step.label), 'row_mismatch')
    _total, per_model = rows.delete()
    unexpected = {label for label, count in per_model.items() if count} - {
        step.label,
        *OWNED_CASCADES,
    }
    short = (
        step.model not in JOURNALS and per_model.get(step.label, 0) != expected
    )
    if unexpected or short:
        raise ShopRemovalRefused(MISMATCH.format(label=step.label), 'row_mismatch')
    for label, count in per_model.items():
        report.counts[label] = report.counts.get(label, 0) + count


def delete_rows(shop_id: UUID, scope: Scope, report: RemovalReport) -> ShopFiles:
    """Supprime les lignes d'une boutique verrouillée (`lock_shop`), dans la
    transaction de l'appelant. Les clés de fichiers sont lues juste avant : un
    logo ou une photo ajouté entre-temps est compris."""
    check_stripe(shop_id)
    files = known_files(shop_id)
    for step in STEPS:
        _delete_step(step, scope, report)
    return files


def delete_files(files: ShopFiles, report: RemovalReport) -> None:
    """Supprime les fichiers, une fois les lignes validées : aucun appel réseau
    sous les verrous."""
    for key in sorted(_file_keys(files, report)):
        if delete_object(key):
            report.files_deleted += 1
        else:
            report.files_failed += 1


def _delete_named_shop(
    shop_id: UUID, confirm_name: str, report: RemovalReport
) -> ShopFiles:
    with transaction.atomic():
        if confirm_name != lock_shop(shop_id).name:
            raise ShopRemovalRefused(
                '--confirm-name ne correspond pas exactement au nom de la boutique.'
            )
        return delete_rows(shop_id, build_scope(shop_id), report)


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
        files = _delete_named_shop(shop_id, confirm_name, report)
    elif already_deleted:
        files = known_files(shop_id)
        _total, per_model = AuditLog.objects.filter(shop_id=shop_id).delete()
        report.counts = dict(per_model)
    else:
        raise ShopRemovalRefused(NOT_FOUND.format(shop_id=shop_id))
    delete_files(files, report)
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
