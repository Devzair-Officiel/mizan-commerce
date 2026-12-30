"""Registre des données d'une boutique : export (`data_export`) et suppression
(`data_removal`) suivent les mêmes étapes, dans cet ordre.

L'ordre est celui de la suppression : enfants avant parents, en respectant les
RESTRICT et DO_NOTHING (avoirs avant factures, formats qui puisent avant leur
stock commun, lignes avant documents). Une étape partielle (`export=False`)
supprime en avance une partie d'un modèle que l'étape suivante exporte en entier.

Tout modèle relié à `Shop` par une clé étrangère, directement ou par une chaîne,
doit figurer ici ou dans `EXCLUDED` : `test_data_registry` échoue sinon.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from django.db.models import Model, Q, QuerySet
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

from apps.accounts.models import User
from apps.accounts.services import axes_username_q
from apps.comms.models import (
    DocumentEmail,
    DocumentShareLink,
    MessageSettings,
    PreparedMessage,
)
from apps.core.models import AuditLog
from apps.customers.models import Customer
from apps.invoices.models import DocumentSequence, Invoice, InvoiceLine
from apps.loyalty.models import LoyaltyCard, LoyaltyProgram, LoyaltyTransaction
from apps.notes.models import Note, Reminder, ReminderSettings
from apps.ocr.models import (
    OcrResult,
    ProductScanUsage,
    SupplierLineMatch,
    UploadedDocument,
)
from apps.orders.models import Order, OrderItem
from apps.products.models import Product, ProductImage, ProductVariant
from apps.public_pages.models import (
    ContactButton,
    PublicCatalogVisibility,
    PublicPage,
    PublicPageSection,
)
from apps.quotes.models import Quote, QuoteLine
from apps.stock.models import StockMovement
from apps.subscriptions.models import Subscription
from apps.zakat.models import ZakatCalculation, ZakatProfile, ZakatReceivableFollowUp

from .models import Shop, ShopMember

# Données globales, partagées par toutes les boutiques : jamais exportées ni
# supprimées avec une boutique.
EXCLUDED: dict[str, str] = {
    'shops.DataRequest': (
        'Preuve des demandes RGPD, gardée 5 ans après la suppression de la '
        'boutique ou du compte : identifiants, dates et nombres. Adresse du '
        "demandeur effacée dès l'envoi du compte rendu."
    ),
    'subscriptions.StripeEvent': 'Journal des webhooks Stripe, sans boutique.',
    'subscriptions.SubscriptionPlan': 'Catalogue des formules, commun à toutes.',
}


@dataclass(frozen=True)
class Scope:
    """Boutique traitée et comptes qui n'appartiennent qu'à elle."""

    shop_id: UUID
    user_ids: tuple[UUID, ...]
    emails: tuple[str, ...]


def _in_shop(scope: Scope) -> Q:
    return Q(shop_id=scope.shop_id)


@dataclass(frozen=True)
class Step:
    model: type[Model]
    queryset: Callable[[Scope], QuerySet]
    # False : étape partielle de suppression, exportée par une étape suivante.
    export: bool = True
    # À qui les lignes doivent appartenir : la suppression le contrôle à part de
    # `queryset`, qu'un filtre oublié rendrait dangereux.
    owned: Callable[[Scope], Q] = _in_shop

    @property
    def label(self) -> str:
        return self.model._meta.label


def _by_shop(model: type[Model]) -> Step:
    return Step(model, lambda scope: model.objects.filter(shop_id=scope.shop_id))


def _by_page(model: type[Model]) -> Step:
    return Step(
        model,
        lambda scope: model.objects.filter(page__shop_id=scope.shop_id),
        owned=lambda scope: Q(page__shop_id=scope.shop_id),
    )


def _usernames(scope: Scope) -> Q:
    query = Q(pk__in=[])
    for email in scope.emails:
        query |= axes_username_q(email)
    return query


def _by_username(model: type[Model]) -> Step:
    """Connexions axes des comptes supprimés (l'identifiant est l'adresse e-mail)."""

    return Step(
        model,
        lambda scope: model.objects.filter(_usernames(scope)),
        export=False,
        owned=_usernames,
    )


def _credit_notes(scope: Scope) -> QuerySet:
    return Invoice.objects.filter(shop_id=scope.shop_id, kind=Invoice.KIND_CREDIT_NOTE)


STEPS: tuple[Step, ...] = (
    _by_shop(QuoteLine),
    _by_shop(Quote),
    # Avoirs avant factures : `credited_invoice` est en DO_NOTHING.
    Step(
        InvoiceLine,
        lambda scope: InvoiceLine.objects.filter(invoice__in=_credit_notes(scope)),
        export=False,
    ),
    Step(Invoice, _credit_notes, export=False),
    _by_shop(InvoiceLine),
    _by_shop(Invoice),
    _by_shop(DocumentSequence),
    _by_shop(DocumentEmail),
    _by_shop(DocumentShareLink),
    _by_shop(PreparedMessage),
    _by_shop(MessageSettings),
    _by_shop(LoyaltyTransaction),
    _by_shop(LoyaltyCard),
    _by_shop(LoyaltyProgram),
    _by_shop(Note),
    _by_shop(Reminder),
    _by_shop(ReminderSettings),
    _by_shop(StockMovement),
    _by_shop(OrderItem),
    _by_shop(Order),
    _by_shop(SupplierLineMatch),
    _by_shop(OcrResult),
    _by_shop(UploadedDocument),
    _by_shop(ProductScanUsage),
    _by_shop(Customer),
    _by_page(PublicCatalogVisibility),
    _by_shop(ProductImage),
    # Formats qui puisent avant leur stock commun : `stock_source` en DO_NOTHING.
    Step(
        ProductVariant,
        lambda scope: ProductVariant.objects.filter(
            shop_id=scope.shop_id, stock_source__isnull=False
        ),
        export=False,
    ),
    _by_shop(ProductVariant),
    _by_shop(Product),
    _by_page(PublicPageSection),
    _by_page(ContactButton),
    _by_shop(PublicPage),
    _by_shop(ZakatReceivableFollowUp),
    _by_shop(ZakatCalculation),
    _by_shop(ZakatProfile),
    _by_shop(Subscription),
    _by_shop(ShopMember),
    Step(
        OutstandingToken,
        lambda scope: OutstandingToken.objects.filter(user_id__in=scope.user_ids),
        export=False,
        owned=lambda scope: Q(user_id__in=scope.user_ids),
    ),
    _by_username(AccessAttempt),
    _by_username(AccessLog),
    _by_username(AccessFailureLog),
    Step(
        User,
        lambda scope: User.objects.filter(pk__in=scope.user_ids),
        owned=lambda scope: Q(pk__in=scope.user_ids),
    ),
    Step(
        Shop,
        lambda scope: Shop.objects.filter(pk=scope.shop_id),
        owned=lambda scope: Q(pk=scope.shop_id),
    ),
    # En dernier : les suppressions ci-dessus en écrivent (`core.signals`).
    Step(AuditLog, lambda scope: AuditLog.objects.filter(shop_id=scope.shop_id)),
)
