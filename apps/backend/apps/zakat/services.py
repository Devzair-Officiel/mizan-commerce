import logging
import uuid
from dataclasses import asdict, dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import (
    DecimalField,
    Exists,
    ExpressionWrapper,
    F,
    OuterRef,
    Q,
    QuerySet,
    Sum,
)
from django.utils import timezone

from apps.core.audit import ZAKAT_LOGS, log_action
from apps.core.models import AuditLog
from apps.orders.models import Order
from apps.products.models import ProductVariant
from apps.shops.models import Shop, ShopMember
from apps.subscriptions.permissions import shop_has_feature
from . import hawl, reminder_texts
from .models import ZakatCalculation, ZakatProfile, ZakatReceivableFollowUp

logger = logging.getLogger(__name__)


# ── Erreurs (traduites en réponses HTTP par les vues) ─────────────────────────

class DuplicateHawlYearError(Exception):
    """Un calcul existe déjà pour cette personne et cette année de hawl (→ 409)."""

    def __init__(self, existing_id: Any, hawl_calendar: str, hawl_year: int):
        self.existing_id = existing_id
        self.hawl_calendar = hawl_calendar
        self.hawl_year = hawl_year
        super().__init__(f'Un calcul existe déjà pour {hawl_label(hawl_calendar, hawl_year)}.')  # noqa: E501


class ZakatConsentRequired(Exception):
    """Pas de consentement daté (RGPD art. 9.2.a) : rien de zakat ne se lit ni ne
    s'écrit (→ 403 `zakat_consent_required`)."""


class VersionConflictError(Exception):
    """La fiche a été modifiée entre-temps : la version envoyée est périmée (→ 409)."""

    def __init__(self, current_version: int):
        self.current_version = current_version
        super().__init__('Le calcul a été modifié entre-temps.')


# ── Constantes ────────────────────────────────────────────────────────────────

ZERO = Decimal('0')
CENT = Decimal('0.01')
FULL_SHARE = Decimal('100')

# Quantités canoniques du seuil (conversion usuelle, référentiel D1).
NISAB_GOLD_GRAMS = Decimal('85')
NISAB_SILVER_GRAMS = Decimal('595')

# Taux selon l'année retenue (référentiel A2 et D6).
ZAKAT_RATES = {
    hawl.CALENDAR_HIJRI: Decimal('0.025'),
    hawl.CALENDAR_GREGORIAN: Decimal('0.025775'),
}

TOTALS_CHOICE_MISSING = 'choice_missing'
TOTALS_NISAB_UNKNOWN = 'nisab_unknown'
TOTALS_BELOW_NISAB = 'below_nisab'
TOTALS_ABOVE_NISAB = 'above_nisab'

# Choix sans lesquels le montant ne peut pas être calculé.
CHOICE_FIELDS = ('calendar', 'stock_valuation', 'receivables_mode', 'debts_mode')

# Plafond de lignes par saisie (créances, autres biens, dettes).
MAX_LINES = 200

# Portée d'une créance ou d'une dette : de la boutique (part appliquée) ou de la
# personne (comptée en entier). Une créance liée à une commande est de la boutique.
SCOPE_SHOP = 'shop'
SCOPE_PERSONAL = 'personal'
TOP_STOCK_LINES = 5

# État d'une commande liée à une créance, comparée à la copie de la fiche.
ORDER_UNCHANGED = 'unchanged'
ORDER_SETTLED = 'settled'
ORDER_CANCELLED = 'cancelled'
ORDER_CHANGED = 'changed'
ORDER_REMOVED = 'removed'

# Options de chaque choix, dans l'ordre fixe du référentiel (aucune recommandée).
CHOICE_OPTIONS: dict[str, tuple[str, ...]] = {
    'calendar': (hawl.CALENDAR_HIJRI, hawl.CALENDAR_GREGORIAN),
    'nisab_method': (ZakatProfile.NISAB_METHOD_SILVER, ZakatProfile.NISAB_METHOD_GOLD),
    'stock_valuation': (
        ZakatProfile.STOCK_VALUATION_SALE, ZakatProfile.STOCK_VALUATION_PURCHASE,
    ),
    'receivables_mode': (
        ZakatProfile.RECEIVABLES_YEARLY, ZakatProfile.RECEIVABLES_ON_COLLECTION,
    ),
    'debts_mode': (
        ZakatProfile.DEBTS_ALL, ZakatProfile.DEBTS_WITHIN_12_MONTHS, ZakatProfile.DEBTS_NONE,  # noqa: E501
    ),
}


def _round(value: Decimal) -> Decimal:
    """Arrondi au centime, au plus proche (0,005 → 0,01)."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _decimal(value: Any, default: Decimal | None = ZERO) -> Decimal | None:
    """Decimal depuis une valeur JSON (str), `default` si absente ou invalide."""
    if value in (None, ''):
        return default
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return default


def hawl_label(hawl_calendar: str, hawl_year: int) -> str:
    """« 1448 H » ou « 2026 » : repère lisible d'une année de hawl, sans montant."""
    return f'{hawl_year} H' if hawl_calendar == hawl.CALENDAR_HIJRI else str(hawl_year)


def shop_today(shop: Shop) -> date:
    """Date du jour dans le fuseau de la boutique."""
    return timezone.localdate(timezone=ZoneInfo(shop.timezone))


# ── Profil ────────────────────────────────────────────────────────────────────

# ── Consentement (RGPD art. 9.2.a) ────────────────────────────────────────────
# Ni le consentement ni son retrait ne sont journalisés : la ligne révélerait à
# elle seule l'usage de la zakat. La preuve est `consented_at`, effacée au retrait.

def consented_profile(shop_id: Any, user_id: Any, *, lock: bool = False) -> ZakatProfile:  # noqa: E501
    """Profil consenti de la personne ; `ZakatConsentRequired` sinon.

    `lock=True` (dans une transaction) : chaque écriture zakat verrouille d'abord la
    ligne du profil, puis la fiche ou le suivi — le même ordre que l'effacement.
    """
    profiles = ZakatProfile.objects.filter(
        shop_id=shop_id, user_id=user_id, consented_at__isnull=False,
    )
    profile = (profiles.select_for_update() if lock else profiles).first()
    if profile is None:
        raise ZakatConsentRequired()
    return profile


def consent_state(shop: Shop, user: Any) -> dict[str, Any]:
    """`consented_at` (ou `None`) ; `pending` : profil d'avant le consentement, en
    attente de l'accord ou de l'effacement. Ne crée rien."""
    profile = ZakatProfile.objects.filter(shop=shop, user=user).only('consented_at').first()  # noqa: E501
    consented_at = profile.consented_at if profile else None
    return {'consented_at': consented_at, 'pending': profile is not None and consented_at is None}  # noqa: E501


@transaction.atomic
def give_consent(shop: Shop, user: Any, *, reminder_email_enabled: bool) -> bool:
    """Consentement daté par le serveur ; `True` si le profil vient d'être créé.

    Profil d'avant le consentement : daté, ses données gardées. Déjà consenti : rien
    ne change (date d'origine, rappel tel quel). `get_or_create` rattrape la
    création concurrente.
    """
    now = timezone.now()
    profile, created = ZakatProfile.objects.select_for_update().get_or_create(
        shop=shop, user=user,
        defaults={'consented_at': now, 'reminder_email_enabled': reminder_email_enabled},  # noqa: E501
    )
    if not created and profile.consented_at is None:
        profile.consented_at = now
        profile.reminder_email_enabled = reminder_email_enabled
        profile.save(update_fields=['consented_at', 'reminder_email_enabled', 'updated_at'])  # noqa: E501
    return created


def update_profile(profile: ZakatProfile, data: dict[str, Any]) -> ZakatProfile:
    """Applique les champs validés ; date la saisie du prix du gramme quand il change.

    `update_fields` limité aux champs reçus : deux onglets qui modifient des champs
    différents ne s'écrasent pas. Profil relu sous verrou : un retrait de
    consentement entre-temps → `ZakatConsentRequired`.
    """
    with transaction.atomic():
        profile = consented_profile(profile.shop_id, profile.user_id, lock=True)
        fields = set(data)
        if 'nisab_unit_price' in data and data['nisab_unit_price'] != profile.nisab_unit_price:  # noqa: E501
            profile.nisab_price_updated_at = timezone.now() if data['nisab_unit_price'] is not None else None  # noqa: E501
            fields.add('nisab_price_updated_at')
        for name, value in data.items():
            setattr(profile, name, value)
        profile.save(update_fields=[*fields, 'updated_at'])
    return profile


def profile_choices(profile: ZakatProfile) -> dict[str, Any]:
    """Copie JSON des choix du profil : point de départ d'une nouvelle fiche."""
    price = profile.nisab_unit_price
    updated_at = profile.nisab_price_updated_at
    return {
        'calendar': profile.calendar,
        'nisab_method': profile.nisab_method,
        'nisab_unit_price': str(price) if price is not None else None,
        'nisab_price_updated_at': updated_at.isoformat() if updated_at else None,
        'stock_valuation': profile.stock_valuation,
        'receivables_mode': profile.receivables_mode,
        'debts_mode': profile.debts_mode,
        'ownership_share': str(profile.ownership_share),
    }


def merge_choices(snapshot: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """Choix de la fiche (JSON) avec les choix modifiés ; date le prix du gramme s'il change."""  # noqa: E501
    merged = {**snapshot}
    for name, value in changes.items():
        merged[name] = str(value) if isinstance(value, Decimal) else value
    if 'nisab_unit_price' in changes and merged['nisab_unit_price'] != snapshot.get('nisab_unit_price'):  # noqa: E501
        stamp = timezone.now() if changes['nisab_unit_price'] is not None else None
        merged['nisab_price_updated_at'] = stamp.isoformat() if stamp else None
    return merged


def _cycle(profile: ZakatProfile, today: date) -> tuple[date, date] | None:
    """(jour J précédent, prochain jour J) ; `None` sans date ni calendrier."""
    if profile.hawl_date is None or profile.calendar is None:
        return None
    try:
        return hawl.hawl_cycle(profile.hawl_date, profile.calendar, today)
    except hawl.HijriRangeError:
        return None


def next_hawl(profile: ZakatProfile) -> dict[str, Any] | None:
    """Prochain jour J : dates grégorienne et hégirienne, jours restants, longueur du
    cycle, année de hawl et fiche déjà ouverte pour cette année (ou `None`).

    `None` tant que la date ou le calendrier n'est pas choisi.
    """
    today = shop_today(profile.shop)
    cycle = _cycle(profile, today)
    if cycle is None:
        return None
    previous, day = cycle
    try:
        year, month, hijri_day = hawl.to_hijri(day)
    except hawl.HijriRangeError:
        return None
    hawl_year = hawl.hawl_year(day, profile.calendar)
    calculation_id = (
        ZakatCalculation.objects.filter(
            shop_id=profile.shop_id, user_id=profile.user_id,
            hawl_calendar=profile.calendar, hawl_year=hawl_year,
        )
        .values_list('pk', flat=True)
        .first()
    )
    return {
        'date': day,
        'hijri': {'year': year, 'month': month, 'day': hijri_day},
        'days_remaining': (day - today).days,
        'cycle_length': (day - previous).days,
        'hawl_calendar': profile.calendar,
        'hawl_year': hawl_year,
        'calculation_id': calculation_id,
    }


# ── Seuil ─────────────────────────────────────────────────────────────────────

def nisab_threshold_for(method: str | None, unit_price: Any) -> Decimal | None:
    """Seuil = prix du gramme × 595 g (argent) ou 85 g (or) ; `None` si non configuré."""  # noqa: E501
    price = _decimal(unit_price, default=None)
    if price is None or method not in (ZakatProfile.NISAB_METHOD_SILVER, ZakatProfile.NISAB_METHOD_GOLD):  # noqa: E501
        return None
    grams = NISAB_SILVER_GRAMS if method == ZakatProfile.NISAB_METHOD_SILVER else NISAB_GOLD_GRAMS  # noqa: E501
    return _round(price * grams)


# ── Stock et sources ──────────────────────────────────────────────────────────

@dataclass(frozen=True)
class StockValues:
    sale: Decimal
    purchase: Decimal


def _stock_variants(shop: Shop) -> QuerySet:
    """Formats actifs d'articles actifs, avec un stock positif.

    Le stock commun est une ligne comme une autre (stock × prix de référence par
    unité, ou × dernier prix d'achat par unité) ; un format qui y puise n'en est
    pas une : le stock commun ne compte qu'une fois.
    """
    return ProductVariant.objects.own_stock().filter(
        shop=shop, is_active=True, product__is_active=True, stock_quantity__gt=0,
    )


def _line_value(price_field: str) -> ExpressionWrapper:
    return ExpressionWrapper(
        F(price_field) * F('stock_quantity'),
        output_field=DecimalField(max_digits=28, decimal_places=5),
    )


def compute_stock_values(shop: Shop) -> StockValues:
    """Σ quantité × prix de vente et Σ quantité × prix d'achat (formats sans prix d'achat exclus de la seconde)."""  # noqa: E501
    totals = _stock_variants(shop).aggregate(
        sale=Sum(_line_value('selling_price')),
        purchase=Sum(_line_value('purchase_price')),
    )
    return StockValues(
        sale=_round(totals['sale'] or ZERO),
        purchase=_round(totals['purchase'] or ZERO),
    )


def _unpaid_orders(shop: Shop) -> QuerySet:
    """Commandes non annulées, non réglées ou partiellement réglées, avec un reste dû."""  # noqa: E501
    return (
        Order.objects.filter(shop=shop, payment_status__in=('unpaid', 'partial'))
        .exclude(status='cancelled')
        .annotate(remaining=F('total_amount') - F('amount_paid'))
        .filter(remaining__gt=0)
        .select_related('customer')
        .order_by('created_at')
    )


def _order_summary(order: Order) -> dict[str, Any]:
    """Repères d'une commande pour l'écran : numéro, client, date, reste dû."""
    return {
        'order_id': order.pk,
        'order_number': order.order_number,
        'customer_name': order.customer.display_name if order.customer else None,
        'customer_is_erased': order.customer is not None and order.customer.is_erased,
        'created_at': order.created_at,
        'remaining': max(ZERO, order.remaining),
    }


def _order_receivable(order: Order) -> dict[str, Any]:
    """Créance copiée d'une commande non réglée (reste dû du jour)."""
    return {
        'id': str(uuid.uuid4()),
        'order_id': str(order.pk),
        'label': order.customer.display_name if order.customer else order.order_number,
        'amount': str(order.remaining),
        'doubtful': False,
        'scope': SCOPE_SHOP,
    }


def _top_stock_lines(variants: QuerySet, value_field: str) -> list[dict[str, Any]]:
    """Les formats qui pèsent le plus dans le stock, selon la valeur de vente ou d'achat."""  # noqa: E501
    rows = (
        variants.select_related('product')
        .annotate(
            sale_value=_line_value('selling_price'),
            purchase_value=_line_value('purchase_price'),
        )
        .filter(**{f'{value_field}__isnull': False})
        .order_by(F(value_field).desc(), 'product__name', 'packaging_name')[:TOP_STOCK_LINES]  # noqa: E501
    )
    return [
        {
            'variant_id': v.pk,
            'product_id': v.product_id,
            'product_name': v.product.name,
            'packaging_name': v.display_packaging_name,
            'unit': v.unit,
            'is_stock_pool': v.is_stock_pool,
            'quantity': v.stock_quantity,
            'sale_price': v.selling_price,
            'purchase_price': v.purchase_price,
            'sale_value': _round(v.sale_value),
            'purchase_value': _round(v.purchase_value) if v.purchase_value is not None else None,  # noqa: E501
        }
        for v in rows
    ]


def build_sources(shop: Shop) -> dict[str, Any]:
    """Ce que Mizan pré-remplit : valeurs du stock et créances clients de la boutique.

    Montants de la boutique entière : la part de la personne s'applique au calcul.
    """
    values = compute_stock_values(shop)
    variants = _stock_variants(shop)
    without_price = (
        variants.filter(purchase_price__isnull=True)
        .select_related('product')
        .order_by('product__name', 'packaging_name')
    )
    orders = list(_unpaid_orders(shop))
    return {
        'currency': shop.currency,
        'stock_sale_value': values.sale,
        'stock_purchase_value': values.purchase,
        'active_formats_count': variants.count(),
        'formats_without_purchase_price': [
            {
                'variant_id': v.pk, 'product_id': v.product_id,
                'product_name': v.product.name,
                'packaging_name': v.display_packaging_name,
                'unit': v.unit, 'is_stock_pool': v.is_stock_pool,
            }
            for v in without_price
        ],
        'top_stock_lines': {
            'sale': _top_stock_lines(variants, 'sale_value'),
            'purchase': _top_stock_lines(variants, 'purchase_value'),
        },
        'unpaid_orders': [_order_summary(o) for o in orders],
        'unpaid_total': sum((o.remaining for o in orders), ZERO),
    }


# ── Moteur ────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Amounts:
    """Montants de la fiche, part de la personne appliquée aux montants de la
    boutique ; autres biens et lignes personnelles comptés en entier.

    `*_personal` : ce qui, dans le montant voisin, vient de lignes personnelles.
    `None` : une ligne de la liste attend sa portée (`missing_scopes`)."""
    cash: Decimal
    stock_at_sale_price: Decimal
    stock_at_purchase_price: Decimal
    receivables_sure: Decimal | None
    receivables_sure_personal: Decimal
    receivables_doubtful: Decimal | None
    other_assets: Decimal
    debts_total: Decimal | None
    debts_total_personal: Decimal
    debts_within_12_months: Decimal | None
    debts_within_12_months_personal: Decimal
    # Lignes dont la portée reste à choisir (part < 100 %), par liste.
    missing_scopes: dict[str, list[str]]


@dataclass(frozen=True)
class _Outcome:
    """Résultat selon les choix : `None` quand un choix nécessaire manque."""
    stock: Decimal | None
    receivables_in_base: Decimal | None
    receivables_on_collection: Decimal | None
    debts_deducted: Decimal | None
    base: Decimal | None
    nisab_threshold: Decimal | None
    nisab_compared_amount: Decimal | None
    nisab_ratio: Decimal | None
    rate: Decimal | None
    zakat_now: Decimal | None
    zakat_on_collection: Decimal | None
    zakat_total: Decimal | None
    missing_choices: tuple[str, ...]
    status: str


@dataclass(frozen=True)
class ZakatTotals:
    """Bloc `totals` (lecture seule) : tout ce que l'écran et le justificatif affichent."""  # noqa: E501
    status: str
    missing_choices: tuple[str, ...]
    missing_scopes: dict[str, list[str]]
    ownership_share: Decimal
    cash: Decimal
    stock: Decimal | None
    stock_at_sale_price: Decimal
    stock_at_purchase_price: Decimal
    receivables_sure: Decimal | None
    receivables_sure_personal: Decimal
    receivables_doubtful: Decimal | None
    receivables_in_base: Decimal | None
    receivables_on_collection: Decimal | None
    other_assets: Decimal
    debts_total: Decimal | None
    debts_total_personal: Decimal
    debts_within_12_months: Decimal | None
    debts_within_12_months_personal: Decimal
    debts_deducted: Decimal | None
    # Montant déduit pour chaque dette (`id` → montant) ; leur somme vaut
    # `debts_deducted`. `None` tant que le choix des dettes ou la portée manque.
    debt_deducted: dict[str, Decimal | None]
    base: Decimal | None
    nisab_threshold: Decimal | None
    nisab_compared_amount: Decimal | None
    # Plus petit / plus grand de (net, seuil) pour la jauge : rien à calculer à l'écran.
    nisab_ratio: Decimal | None
    rate: Decimal | None
    zakat_now: Decimal | None
    zakat_on_collection: Decimal | None
    zakat_total: Decimal | None
    # Montant total de zakat pour chaque option de chaque choix, les autres choix
    # restant ceux de la fiche (`None` si incalculable).
    option_effects: dict[str, dict[str, Decimal | None]]


def _sum_items(items: Iterable[dict], key: str = 'amount') -> Decimal:
    return sum((_decimal(item.get(key)) for item in items), ZERO)


def _apply_share(amount: Decimal, share: Decimal) -> Decimal:
    return _round(amount * share / FULL_SHARE)


def choices_share(choices: dict[str, Any]) -> Decimal:
    """Part de la personne dans la boutique (copie JSON des choix), 100 % à défaut."""
    return _decimal(choices.get('ownership_share'), default=FULL_SHARE)


def is_personal(item: dict[str, Any]) -> bool:
    """Ligne de la personne : comptée en entier."""
    return item.get('scope') == SCOPE_PERSONAL


def _scope_missing(item: dict[str, Any], share: Decimal) -> bool:
    """Portée jamais choisie : vaut « boutique » à 100 %, à préciser en dessous.
    Une commande est toujours de la boutique."""
    return share < FULL_SHARE and not item.get('scope') and not item.get('order_id')


def line_counted(item: dict[str, Any], share: Decimal, key: str = 'amount') -> Decimal | None:  # noqa: E501
    """Montant compté pour une ligne : entier si personnelle, part appliquée (arrondie
    ligne par ligne) si de la boutique, `None` si sa portée reste à choisir."""
    if _scope_missing(item, share):
        return None
    amount = _decimal(item.get(key))
    return _round(amount) if is_personal(item) else _apply_share(amount, share)


def _scoped(items: list[dict], share: Decimal, key: str = 'amount') -> tuple[Decimal | None, Decimal]:  # noqa: E501
    """(somme des montants comptés ligne par ligne, lignes personnelles).

    Somme `None` si une ligne attend sa portée."""
    personal = _round(_sum_items((i for i in items if is_personal(i)), key))
    counted = [line_counted(i, share, key) for i in items]
    if any(value is None for value in counted):
        return None, personal
    return sum(counted, ZERO), personal


def _amounts(calc: ZakatCalculation, share: Decimal) -> _Amounts:
    receivables = calc.receivable_items or []
    debt_items = calc.debt_items or []
    sure, sure_personal = _scoped([r for r in receivables if not r.get('doubtful')], share)  # noqa: E501
    doubtful, _ = _scoped([r for r in receivables if r.get('doubtful')], share)
    debts, debts_personal = _scoped(debt_items, share)
    within, within_personal = _scoped(debt_items, share, 'amount_within_12_months')
    counted_assets = [a for a in calc.other_assets or [] if a.get('counted')]
    missing = {
        name: [str(i.get('id')) for i in items if _scope_missing(i, share)]
        for name, items in (('receivables', receivables), ('debts', debt_items))
    }
    return _Amounts(
        cash=_apply_share(calc.cash_amount, share),
        stock_at_sale_price=_apply_share(calc.stock_sale_value + calc.stock_extra, share),  # noqa: E501
        stock_at_purchase_price=_apply_share(calc.stock_purchase_value + calc.stock_extra, share),  # noqa: E501
        receivables_sure=sure,
        receivables_sure_personal=sure_personal,
        receivables_doubtful=doubtful,
        other_assets=_round(_sum_items(counted_assets)),
        debts_total=debts,
        debts_total_personal=debts_personal,
        debts_within_12_months=within,
        debts_within_12_months_personal=within_personal,
        missing_scopes={name: ids for name, ids in missing.items() if ids},
    )


def _status(missing: bool, threshold: Decimal | None, below: bool) -> str:
    if missing:
        return TOTALS_CHOICE_MISSING
    if threshold is None:
        return TOTALS_NISAB_UNKNOWN
    return TOTALS_BELOW_NISAB if below else TOTALS_ABOVE_NISAB


def _nisab_ratio(net: Decimal | None, threshold: Decimal | None) -> Decimal | None:
    if net is None or threshold is None or max(net, threshold) == ZERO:
        return None
    return (min(net, threshold) / max(net, threshold)).quantize(Decimal('0.001'))


def _evaluate(amounts: _Amounts, choices: dict[str, Any]) -> _Outcome:
    """Applique les choix d'avis aux montants : base, seuil, zakat maintenant / à l'encaissement."""  # noqa: E501
    stock = {
        ZakatProfile.STOCK_VALUATION_SALE: amounts.stock_at_sale_price,
        ZakatProfile.STOCK_VALUATION_PURCHASE: amounts.stock_at_purchase_price,
    }.get(choices.get('stock_valuation'))
    mode = choices.get('receivables_mode')
    in_base = {
        ZakatProfile.RECEIVABLES_YEARLY: amounts.receivables_sure,
        ZakatProfile.RECEIVABLES_ON_COLLECTION: ZERO,
    }.get(mode)
    debts = {
        ZakatProfile.DEBTS_ALL: amounts.debts_total,
        ZakatProfile.DEBTS_WITHIN_12_MONTHS: amounts.debts_within_12_months,
        ZakatProfile.DEBTS_NONE: ZERO,
    }.get(choices.get('debts_mode'))
    base = deferred = net = None
    known = not amounts.missing_scopes
    if known and stock is not None and in_base is not None and debts is not None:
        others = amounts.cash + stock + amounts.other_assets
        net = max(ZERO, others + amounts.receivables_sure - debts)
        # « À l'encaissement » : l'excédent de dettes s'impute sur les créances sûres.
        # Même net dans les deux modes ; seul le moment du versement change.
        base = net if mode == ZakatProfile.RECEIVABLES_YEARLY else max(ZERO, others - debts)  # noqa: E501
        deferred = net - base
    threshold = nisab_threshold_for(choices.get('nisab_method'), choices.get('nisab_unit_price'))  # noqa: E501
    below = threshold is not None and net is not None and net < threshold
    rate = ZAKAT_RATES.get(choices.get('calendar'))
    zakat_now = zakat_later = total = None
    if net is not None and rate is not None:
        # Le total est arrondi une fois, sur le net : identique dans les deux modes.
        total = ZERO if below else _round(net * rate)
        zakat_now = ZERO if below else _round(base * rate)
        zakat_later = total - zakat_now
    missing = tuple(name for name in CHOICE_FIELDS if not choices.get(name))
    return _Outcome(
        stock=stock, receivables_in_base=in_base, receivables_on_collection=deferred,
        debts_deducted=debts if known else None, base=base, nisab_threshold=threshold,
        nisab_compared_amount=net, nisab_ratio=_nisab_ratio(net, threshold),
        rate=rate, zakat_now=zakat_now,
        zakat_on_collection=zakat_later, zakat_total=total,
        missing_choices=missing,
        status=_status(bool(missing or amounts.missing_scopes), threshold, below),
    )


def _option_effects(amounts: _Amounts, choices: dict[str, Any]) -> dict[str, dict[str, Decimal | None]]:  # noqa: E501
    return {
        name: {
            option: _evaluate(amounts, {**choices, name: option}).zakat_total
            for option in options
        }
        for name, options in CHOICE_OPTIONS.items()
    }


def _debt_deducted(items: list[dict], share: Decimal, mode: str | None, known: bool) -> dict[str, Decimal | None]:  # noqa: E501
    """Montant déduit pour chaque dette selon le choix des dettes : le détail de
    `debts_deducted` (même arrondi, ligne par ligne). `None` partout tant que ce
    total est inconnu (choix des dettes ou portée à préciser)."""
    key = {
        ZakatProfile.DEBTS_ALL: 'amount',
        ZakatProfile.DEBTS_WITHIN_12_MONTHS: 'amount_within_12_months',
    }.get(mode)

    def deducted(item: dict[str, Any]) -> Decimal | None:
        if not known:
            return None
        return line_counted(item, share, key) if key else ZERO
    return {str(item.get('id')): deducted(item) for item in items}


def compute_totals(calc: ZakatCalculation) -> ZakatTotals:
    """Moteur unique du calcul. Pur : lit la fiche et sa copie des choix, sans requête.

    Part de la personne appliquée à la trésorerie, au stock (catalogue + hors Mizan),
    aux créances et aux dettes de la boutique ; pas aux autres biens ni aux créances
    et dettes personnelles (comptées en entier).
    Net = actifs + créances sûres − dettes, comparé au seuil ; sous le seuil, rien à
    verser. « À l'encaissement » ne change que le moment : maintenant sur
    (actifs − dettes), le reste du net à l'encaissement.
    """
    choices = calc.choices_snapshot or {}
    share = choices_share(choices)
    amounts = _amounts(calc, share)
    outcome = _evaluate(amounts, choices)
    known = outcome.debts_deducted is not None
    return ZakatTotals(
        ownership_share=share,
        **asdict(amounts),
        **asdict(outcome),
        debt_deducted=_debt_deducted(calc.debt_items or [], share, choices.get('debts_mode'), known),  # noqa: E501
        option_effects=_option_effects(amounts, choices),
    )


# ── Écritures ─────────────────────────────────────────────────────────────────

def _is_live(calc: ZakatCalculation) -> bool:
    """Jusqu'au jour J inclus, la fiche suit la boutique (stock, commandes) ; ensuite figée."""  # noqa: E501
    return shop_today(calc.shop) <= calc.reference_date


def _refresh_derived(calc: ZakatCalculation, *, refresh_stock: bool) -> None:
    """Recalcule ce que le serveur dérive : année du hawl (calendrier choisi dans la
    fiche, grégorien à défaut) et stock."""
    calc.hawl_calendar = (calc.choices_snapshot or {}).get('calendar') or hawl.CALENDAR_GREGORIAN  # noqa: E501
    calc.hawl_year = hawl.hawl_year(calc.reference_date, calc.hawl_calendar)
    if refresh_stock:
        values = compute_stock_values(calc.shop)
        calc.stock_sale_value = values.sale
        calc.stock_purchase_value = values.purchase


DERIVED_FIELDS = (
    'hawl_calendar', 'hawl_year', 'choices_snapshot',
    'stock_sale_value', 'stock_purchase_value',
)


def _duplicate_error(calc: ZakatCalculation, exc: IntegrityError) -> DuplicateHawlYearError:  # noqa: E501
    """Traduit la violation d'unicité (personne, année) en erreur métier ; sinon relance."""  # noqa: E501
    existing = (
        ZakatCalculation.objects.filter(
            shop_id=calc.shop_id, user_id=calc.user_id,
            hawl_calendar=calc.hawl_calendar, hawl_year=calc.hawl_year,
        )
        .exclude(pk=calc.pk)
        .values_list('pk', flat=True)
        .first()
    )
    if existing is None:
        raise exc
    return DuplicateHawlYearError(existing, calc.hawl_calendar, calc.hawl_year)


def _write_refused(calc: ZakatCalculation) -> Exception:
    """Pourquoi l'écriture conditionnelle n'a touché aucune ligne : fiche supprimée ou
    version périmée."""
    version = (
        ZakatCalculation.objects.filter(pk=calc.pk, shop_id=calc.shop_id, user_id=calc.user_id)  # noqa: E501
        .values_list('version', flat=True)
        .first()
    )
    if version is None:
        return ZakatCalculation.DoesNotExist()
    return VersionConflictError(version)


def _conditional_write(
    calc: ZakatCalculation, fields: dict[str, Any], *, expected_version: int,
) -> ZakatCalculation:
    """UPDATE … WHERE pk, boutique, personne, version ; sans verrou.

    0 ligne → 404 ou 409 selon l'état relu ; unicité violée → 409.
    """
    condition = Q(pk=calc.pk, shop_id=calc.shop_id, user_id=calc.user_id, version=expected_version)  # noqa: E501
    try:
        with transaction.atomic():
            updated = ZakatCalculation.objects.filter(condition).update(
                **fields, version=F('version') + 1, updated_at=timezone.now(),
            )
    except IntegrityError as exc:
        raise _duplicate_error(calc, exc) from exc
    if not updated:
        raise _write_refused(calc)
    calc.refresh_from_db()
    return calc


def _newer_calculations(calc: ZakatCalculation) -> QuerySet:
    """Fiches de la même personne dont le jour J est postérieur."""
    return ZakatCalculation.objects.filter(
        shop_id=calc.shop_id, user_id=calc.user_id, reference_date__gt=calc.reference_date,  # noqa: E501
    )


def _sync_latest_profile(calc: ZakatCalculation, changes: dict[str, Any]) -> None:
    """Le profil (point de départ des prochaines fiches) reprend les choix modifiés de
    la fiche la plus récente ; jamais le jour J.

    Condition portée par l'UPDATE (aucune fiche plus récente), pas par une lecture
    préalable : à appeler dans la transaction qui écrit la fiche.
    """
    fields = dict(changes)
    if 'nisab_unit_price' in changes:
        stamp = calc.choices_snapshot.get('nisab_price_updated_at')
        fields['nisab_price_updated_at'] = datetime.fromisoformat(stamp) if stamp else None  # noqa: E501
    (
        ZakatProfile.objects.filter(shop_id=calc.shop_id, user_id=calc.user_id)
        .filter(~Exists(_newer_calculations(calc)))
        .update(**fields, updated_at=timezone.now())
    )


def get_calculation(shop: Shop, user: Any, pk: Any) -> ZakatCalculation:
    """Fiche de la personne dans sa boutique ; `DoesNotExist` (→ 404) sinon."""
    return ZakatCalculation.objects.select_related('shop').get(pk=pk, shop=shop, user=user)  # noqa: E501


def create_calculation(shop: Shop, user: Any, data: dict[str, Any]) -> ZakatCalculation:
    """Crée la fiche de la personne ; doublon d'année → 409.

    Jour J : celui reçu, sinon le prochain du profil, sinon aujourd'hui. Choix copiés
    du profil. Sans créances reçues, les commandes non réglées sont recopiées.
    Profil consenti exigé, verrouillé jusqu'à l'enregistrement.
    """
    with transaction.atomic():
        profile = consented_profile(shop.pk, user.pk, lock=True)
        data = dict(data)
        changes = data.pop('choices_snapshot', None) or {}
        if data.get('reference_date') is None:
            cycle = _cycle(profile, shop_today(shop))
            data['reference_date'] = cycle[1] if cycle else shop_today(shop)
        calc = ZakatCalculation(shop=shop, user=user, currency=shop.currency, **data)
        calc.choices_snapshot = merge_choices(profile_choices(profile), changes)
        if 'receivable_items' not in data:
            calc.receivable_items = [_order_receivable(o) for o in _unpaid_orders(shop)[:MAX_LINES]]  # noqa: E501
        _refresh_derived(calc, refresh_stock=True)
        try:
            with transaction.atomic():
                calc.save(force_insert=True)
                log_action(
                    shop_id=shop.pk, user=user, action='zakat_created',
                    model_name='ZakatCalculation', obj_id=calc.pk,
                    obj_repr=f'Zakat {hawl_label(calc.hawl_calendar, calc.hawl_year)}',  # noqa: E501
                )
        except IntegrityError as exc:
            raise _duplicate_error(calc, exc) from exc
    return calc


def update_calculation(
    calc: ZakatCalculation,
    data: dict[str, Any],
    *,
    expected_version: int,
    refresh_stock: bool = False,
) -> ZakatCalculation:
    """Enregistre une modification ; version périmée → 409.

    Les choix appartiennent à la fiche : un changement de calendrier recalcule l'année
    (409 si elle est prise, rien n'est écrit). Si la fiche est la plus récente de la
    personne, son profil reprend les choix modifiés dans la même transaction.
    """
    if expected_version != calc.version:
        raise VersionConflictError(calc.version)
    data = dict(data)
    changes = data.pop('choices_snapshot', None) or {}
    for name, value in data.items():
        setattr(calc, name, value)
    fields = set(data) | set(DERIVED_FIELDS)
    calc.choices_snapshot = merge_choices(calc.choices_snapshot or {}, changes)
    _refresh_derived(calc, refresh_stock=refresh_stock or _is_live(calc))
    with transaction.atomic():
        consented_profile(calc.shop_id, calc.user_id, lock=True)
        calc = _conditional_write(
            calc, {name: getattr(calc, name) for name in fields},
            expected_version=expected_version,
        )
        if changes:
            _sync_latest_profile(calc, changes)
    return calc


def delete_calculation(calc: ZakatCalculation, user: Any) -> None:
    with transaction.atomic():
        consented_profile(calc.shop_id, calc.user_id, lock=True)
        log_action(
            shop_id=calc.shop_id, user=user, action='zakat_deleted',
            model_name='ZakatCalculation', obj_id=calc.pk,
            obj_repr=f'Zakat {hawl_label(calc.hawl_calendar, calc.hawl_year)}',
        )
        calc.delete()


def record_pdf_download(calc: ZakatCalculation, user: Any) -> None:
    """Journal du téléchargement ; aucune ligne après un retrait de consentement."""
    with transaction.atomic():
        consented_profile(calc.shop_id, calc.user_id, lock=True)
        log_action(
            shop_id=calc.shop_id, user=user, action='zakat_pdf_download',
            model_name='ZakatCalculation', obj_id=calc.pk,
            obj_repr=f'Zakat {hawl_label(calc.hawl_calendar, calc.hawl_year)}',
        )


def _write_payment(
    calc: ZakatCalculation, user: Any, action: str, fields: dict[str, Any], *,
    expected_version: int,
) -> ZakatCalculation:
    """Écriture conditionnelle du versement et journal (sans montant) ensemble."""
    with transaction.atomic():
        consented_profile(calc.shop_id, calc.user_id, lock=True)
        calc = _conditional_write(calc, fields, expected_version=expected_version)
        log_action(
            shop_id=calc.shop_id, user=user, action=action,
            model_name='ZakatCalculation', obj_id=calc.pk,
            obj_repr=f'Zakat {hawl_label(calc.hawl_calendar, calc.hawl_year)}',
        )
    return calc


def set_payment(
    calc: ZakatCalculation, user: Any, *, paid_on: date, paid_amount: Decimal,
    expected_version: int,
) -> ZakatCalculation:
    """« Marquer comme versée », ou modification de la date et du montant versés.

    Le montant versé reste tel quel si la fiche change ensuite : l'historique montre
    alors les deux montants. Version périmée → 409 (une seule de deux demandes passe).
    """
    action = 'zakat_paid_changed' if calc.paid_on else 'zakat_paid'
    return _write_payment(
        calc, user, action, {'paid_on': paid_on, 'paid_amount': paid_amount},
        expected_version=expected_version,
    )


def clear_payment(calc: ZakatCalculation, user: Any, *, expected_version: int) -> ZakatCalculation:  # noqa: E501
    """« Versée par erreur ? Revenir » : retire le versement de la fiche."""
    return _write_payment(
        calc, user, 'zakat_paid_reverted', {'paid_on': None, 'paid_amount': None},
        expected_version=expected_version,
    )


# ── Repères de l'écran ────────────────────────────────────────────────────────

def _order_state(order: Order | None, amount: Decimal) -> str:
    if order is None:
        return ORDER_REMOVED
    if order.status == 'cancelled':
        return ORDER_CANCELLED
    if order.remaining <= ZERO:
        return ORDER_SETTLED
    return ORDER_CHANGED if order.remaining != amount else ORDER_UNCHANGED


def _linked_order(item: dict[str, Any], order: Order | None, live: bool) -> dict[str, Any]:  # noqa: E501
    state = _order_state(order, _decimal(item.get('amount'))) if live else ORDER_UNCHANGED  # noqa: E501
    if order is None:
        summary = {
            'order_id': item['order_id'], 'order_number': None, 'customer_name': None,
            'customer_is_erased': False, 'created_at': None, 'remaining': None,
        }
    else:
        summary = _order_summary(order)
    return {**summary, 'state': state}


def receivable_review(calc: ZakatCalculation) -> dict[str, list[dict[str, Any]]]:
    """Créances liées à une commande, comparées à la commande aujourd'hui (réglée,
    annulée, supprimée, reste dû changé), et commandes non réglées absentes de la fiche.

    Jour J passé : la fiche est figée, rien n'est signalé ni proposé.
    """
    lines = [item for item in calc.receivable_items or [] if item.get('order_id')]
    ids = [item['order_id'] for item in lines]
    orders = {
        str(o.pk): o
        for o in Order.objects.filter(shop_id=calc.shop_id, pk__in=ids)
        .annotate(remaining=F('total_amount') - F('amount_paid'))
        .select_related('customer')
    }
    live = _is_live(calc)
    new = _unpaid_orders(calc.shop).exclude(pk__in=ids)[:MAX_LINES] if live else []
    return {
        'linked': [_linked_order(item, orders.get(item['order_id']), live) for item in lines],  # noqa: E501
        'new': [_order_summary(o) for o in new],
    }


def _differs_from_profile_hawl(calc: ZakatCalculation) -> bool:
    """Le jour J de la fiche ne tombe pas sur le jour J du profil (ou il n'y en a pas)."""  # noqa: E501
    hawl_date = (
        ZakatProfile.objects.filter(shop_id=calc.shop_id, user_id=calc.user_id)
        .values_list('hawl_date', flat=True)
        .first()
    )
    if hawl_date is None:
        return True
    try:
        anniversary = hawl.next_hawl_date(hawl_date, calc.hawl_calendar, calc.reference_date)  # noqa: E501
    except hawl.HijriRangeError:
        return False
    return anniversary != calc.reference_date


def calculation_review(calc: ZakatCalculation) -> dict[str, Any]:
    """Repères de l'écran de la fiche : la plus récente de la personne ? encore vivante
    (jour J pas passé) ? jour J du profil différent (proposé seulement sur la plus
    récente) ? état des commandes liées."""
    is_latest = not _newer_calculations(calc).exists()
    return {
        'is_latest': is_latest,
        'is_live': _is_live(calc),
        'hawl_date_differs': is_latest and _differs_from_profile_hawl(calc),
        'receivable_orders': receivable_review(calc),
    }


@transaction.atomic
def delete_member_zakat_data(shop: Shop, user: Any) -> None:
    """Supprime profil (consentement compris), fiches, suivi et lignes zakat du
    journal d'une personne dans une boutique.

    Retrait du consentement, retrait du membre (`shops.services.remove_member`, dans
    sa transaction) et purge des profils jamais consentis. Ligne du profil
    verrouillée d'abord, comme chaque écriture zakat. Rien n'est journalisé.
    """
    list(ZakatProfile.objects.select_for_update().filter(shop=shop, user=user))
    ZakatReceivableFollowUp.objects.filter(shop=shop, user=user).delete()
    ZakatCalculation.objects.filter(shop=shop, user=user).delete()
    ZakatProfile.objects.filter(shop=shop, user=user).delete()
    AuditLog.objects.filter(ZAKAT_LOGS, shop_id=shop.pk, user=user).delete()


# Délai laissé aux profils d'avant le consentement (lot 12e) pour accepter ou
# effacer, compté depuis la mise en production : `purge_unconsented_zakat`.
PURGE_DELAY_DAYS = 90


def unconsented_profiles() -> QuerySet:
    """Profils d'avant le consentement, jamais acceptés ni effacés."""
    return ZakatProfile.objects.filter(consented_at__isnull=True).order_by('shop_id', 'user_id')  # noqa: E501


def zakat_data_counts(shop_id: Any, user_id: Any) -> dict[str, int]:
    """Lignes zakat d'une personne dans une boutique, par libellé (`app.Model`)."""
    scope = {'shop_id': shop_id, 'user_id': user_id}
    return {
        'zakat.ZakatCalculation': ZakatCalculation.objects.filter(**scope).count(),
        'zakat.ZakatReceivableFollowUp': ZakatReceivableFollowUp.objects.filter(**scope).count(),  # noqa: E501
        'core.AuditLog (zakat)': AuditLog.objects.filter(ZAKAT_LOGS, **scope).count(),
    }


@transaction.atomic
def purge_unconsented_profile(profile_id: Any) -> bool:
    """Efface les données zakat d'un profil resté sans accord. False : accepté ou
    effacé entre-temps, rien n'est touché."""
    profile = (
        ZakatProfile.objects.select_for_update(of=('self',)).select_related('shop', 'user')  # noqa: E501
        .filter(pk=profile_id, consented_at__isnull=True).first()
    )
    if profile is None:
        return False
    delete_member_zakat_data(profile.shop, profile.user)
    return True


def orphan_zakat_logs() -> QuerySet:
    """Lignes zakat du journal sans profil pour leur boutique et leur compte, toutes
    d'avant le lot 12e : profil vierge supprimé par `zakat.0019`, membre retiré ou
    compte supprimé quand l'effacement n'emportait pas encore le journal. Après le
    lot, une ligne zakat suppose un profil avec accord, et chaque effacement
    emporte ses lignes."""
    profiles = ZakatProfile.objects.filter(
        shop_id=OuterRef('shop_id'), user_id=OuterRef('user_id'),
    )
    return AuditLog.objects.filter(ZAKAT_LOGS).filter(~Exists(profiles))


def purge_orphan_zakat_logs() -> int:
    """Efface les lignes de `orphan_zakat_logs` en une requête ; renvoie leur nombre."""
    deleted, _ = orphan_zakat_logs().delete()
    return deleted


# ── Rappel du jour J ──────────────────────────────────────────────────────────

REMINDER_DAYS_BEFORE = 7


def hawl_reminder_profiles() -> QuerySet:
    """Profils à prévenir : consentement donné, réglage activé, jour J et calendrier
    choisis, personne active et encore admin (propriétaire ou admin) de la boutique."""
    admin = ShopMember.objects.filter(
        shop_id=OuterRef('shop_id'), user_id=OuterRef('user_id'),
        role__in=(ShopMember.ROLE_OWNER, ShopMember.ROLE_ADMIN),
    )
    return (
        ZakatProfile.objects.filter(
            Exists(admin), consented_at__isnull=False, reminder_email_enabled=True,
            hawl_date__isnull=False, calendar__isnull=False, user__is_active=True,
        )
        .select_related('shop', 'user')
        .order_by('pk')
    )


def _reminder_day(profile: ZakatProfile, today: date) -> date | None:
    """Prochain jour J s'il tombe dans 1 à 7 jours (J-7 à J-1), sinon `None`."""
    cycle = _cycle(profile, today)
    if cycle is None:
        return None
    day = cycle[1]
    return day if 1 <= (day - today).days <= REMINDER_DAYS_BEFORE else None


def send_hawl_reminder(profile: ZakatProfile, today: date) -> bool:
    """E-mail à la personne, de J-7 à J-1, une seule fois par année de hawl.

    La réservation (update conditionnel, jamais une lecture préalable) et l'envoi
    partagent la transaction : un envoi en échec annule la réservation et le rappel
    repart à l'exécution suivante. Une tâche simultanée attend le verrou de la ligne,
    puis ne trouve plus rien à réserver.
    """
    day = _reminder_day(profile, today)
    if day is None:
        return False
    calendar = profile.calendar
    year = hawl.hawl_year(day, calendar)
    with transaction.atomic():
        claimed = (
            ZakatProfile.objects.filter(
                pk=profile.pk, consented_at__isnull=False, reminder_email_enabled=True,
            )
            .exclude(reminder_sent_calendar=calendar, reminder_sent_year=year)
            .update(reminder_sent_calendar=calendar, reminder_sent_year=year)
        )
        if not claimed:
            return False
        subject, body = reminder_texts.build_email(profile.user, day)
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [profile.user.email])
    return True


def send_hawl_reminders(now: datetime | None = None) -> int:
    """Tâche quotidienne : rappel de chaque profil, au jour du fuseau de sa boutique.

    Seulement les boutiques dont la formule comprend la zakat. Un profil en erreur
    n'empêche pas les autres.
    """
    now = now or timezone.now()
    sent = 0
    for profile in hawl_reminder_profiles().iterator():
        if not shop_has_feature(profile.shop, 'zakat'):
            continue
        today = now.astimezone(ZoneInfo(profile.shop.timezone)).date()
        try:
            sent += send_hawl_reminder(profile, today)
        except Exception:
            logger.exception('Rappel zakat en échec pour le profil %s', profile.pk)
    return sent
