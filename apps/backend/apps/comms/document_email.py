"""E-mail d'une facture ou d'un devis émis (lot 10) : document de la boutique,
formule, quotas atomiques, valeurs proposées et mise en file.

L'envoi lui-même (PDF, SMTP, réessais) est fait par la tâche Celery
`send_document_email` (`document_email_delivery`). L'e-mail ne change aucun
statut du document.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, TypedDict
from uuid import UUID
from zoneinfo import ZoneInfo

from babel.dates import format_date
from babel.numbers import format_currency
from django.db import transaction
from django.db.models import Q, QuerySet
from django.db.models.functions import Lower
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.customers.services import lock_active_customer
from apps.invoices.models import Invoice
from apps.quotes.models import Quote
from apps.shops.models import Shop
from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.permissions import HasPlanForFeature, shop_has_feature

from .document_email_texts import text
from .models import DocumentEmail

if TYPE_CHECKING:
    from apps.accounts.models import User

Document = Invoice | Quote
INVOICE = DocumentEmail.DocumentKind.INVOICE
QUOTE = DocumentEmail.DocumentKind.QUOTE

# Plafonds par boutique (envois par jour local, par mois civil local) : Solo
# (et Découverte, qui ne peut de toute façon pas envoyer), puis Boutique et au-delà.
QUOTAS = {
    SubscriptionPlan.CODE_SOLO: (20, 200),
    SubscriptionPlan.CODE_BOUTIQUE: (100, 1000),
}
# Première semaine d'un compte : plafond quotidien divisé par deux (au moins 5)
# et au plus 5 destinataires distincts par heure.
NEW_ACCOUNT_DAYS = 7
NEW_ACCOUNT_DAILY_MIN = 5
NEW_ACCOUNT_RECIPIENTS_PER_HOUR = 5
# Même document à la même adresse : au plus 3 envois par 24 h.
RECIPIENT_LIMIT = 3
HISTORY_SIZE = 50
# Envois qui occupent le quota : un échec le rend, sauf `interrupted` (tâche
# perdue : le message a pu partir).
COUNTED = (
    DocumentEmail.Status.QUEUED,
    DocumentEmail.Status.SENDING,
    DocumentEmail.Status.SENT,
)
INTERRUPTED = 'interrupted'

ERRORS = {
    'not_issued': "Ce document n'est pas émis : il ne s'envoie pas par e-mail.",
    'customer_erased': "Le client de ce document a été effacé : il ne reçoit plus d'e-mail.",  # noqa: E501
    'idempotency_key_reused': (
        'Cette clé a déjà servi à un autre envoi : rechargez la page.'
    ),
    'email_quota_daily': "Limite d'envois par e-mail du jour atteinte.",
    'email_quota_monthly': "Limite d'envois par e-mail du mois atteinte.",
    'email_recipient_limit': 'Ce document a déjà été envoyé plusieurs fois à cette adresse.',  # noqa: E501
    'email_new_account_limit': (
        'Trop de destinataires différents en une heure pour un compte récent.'
    ),
}


class DocumentEmailError(Exception):
    """Refus métier : `code` (clé de `ERRORS`) ; `limit`, `resets_at` d'un quota."""

    def __init__(
        self, code: str, *, limit: int | None = None, resets_at: datetime | None = None
    ) -> None:
        super().__init__(code)
        self.code = code
        self.limit = limit
        self.resets_at = resets_at


class EmailRequest(TypedDict):
    document_kind: str
    document_id: UUID
    to: str
    reply_to: str
    subject: str
    message: str
    copy_to_self: bool


@dataclass(frozen=True)
class Window:
    limit: int
    used: int
    resets_at: datetime


# ── Document ─────────────────────────────────────────────────────────────────


def check_plan(shop: Shop, kind: str, *, writing: bool) -> None:
    """Facture : formule `invoices`, lecture comprise. Devis : `quotes`, envoi seul."""
    feature = 'invoices' if kind == INVOICE else 'quotes'
    if (kind == INVOICE or writing) and not shop_has_feature(shop, feature):
        raise PermissionDenied(HasPlanForFeature.message)


def load_document(shop: Shop, kind: str, document_id: UUID) -> Document:
    """Document de la boutique ; 404 pour une autre boutique ou un id inconnu."""
    model = Invoice if kind == INVOICE else Quote
    document = model.objects.filter(shop=shop, pk=document_id).first()
    if document is None:
        raise NotFound('Document introuvable.')
    return document


def is_sendable(document: Document) -> bool:
    """Facture émise ou payée (ni avoir, ni annulée) ; devis envoyé, quel que
    soit son état depuis (accepté compris)."""
    if isinstance(document, Invoice):
        return document.kind == Invoice.KIND_INVOICE and document.status in (
            Invoice.STATUS_ISSUED,
            Invoice.STATUS_PAID,
        )
    return document.status != Quote.STATUS_DRAFT


def check_sendable(document: Document) -> None:
    if not is_sendable(document):
        raise DocumentEmailError('not_issued')


# ── Quotas ───────────────────────────────────────────────────────────────────


def _midnight(day: date, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, time(), tzinfo=tz)


def _plan_limits(shop: Shop, now: datetime) -> tuple[int, int]:
    boutique = SubscriptionPlan.TIER_ORDER.index(SubscriptionPlan.CODE_BOUTIQUE)
    code = (
        SubscriptionPlan.CODE_BOUTIQUE
        if shop.effective_plan.tier >= boutique
        else SubscriptionPlan.CODE_SOLO
    )
    daily, monthly = QUOTAS[code]
    if is_new_account(shop, now):
        daily = max(NEW_ACCOUNT_DAILY_MIN, daily // 2)
    return daily, monthly


def is_new_account(shop: Shop, now: datetime) -> bool:
    return shop.created_at > now - timedelta(days=NEW_ACCOUNT_DAYS)


def counted(shop: Shop) -> QuerySet[DocumentEmail]:
    occupied = Q(status__in=COUNTED) | Q(
        status=DocumentEmail.Status.FAILED, error_code=INTERRUPTED
    )
    return DocumentEmail.objects.filter(occupied, shop=shop)


def quota_windows(shop: Shop, now: datetime) -> dict[str, Window]:
    """Jour et mois civil locaux de la boutique : plafond, envois, remise à zéro."""
    tz = ZoneInfo(shop.timezone)
    today = now.astimezone(tz).date()
    day_start = _midnight(today, tz)
    month_start = _midnight(today.replace(day=1), tz)
    next_month = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    daily, monthly = _plan_limits(shop, now)
    rows = counted(shop)
    return {
        'daily': Window(
            daily,
            rows.filter(created_at__gte=day_start).count(),
            _midnight(today + timedelta(days=1), tz),
        ),
        'monthly': Window(
            monthly,
            rows.filter(created_at__gte=month_start).count(),
            _midnight(next_month, tz),
        ),
    }


def _check_windows(shop: Shop, now: datetime) -> None:
    windows = quota_windows(shop, now)
    for name in ('monthly', 'daily'):
        window = windows[name]
        if window.used >= window.limit:
            raise DocumentEmailError(
                f'email_quota_{name}', limit=window.limit, resets_at=window.resets_at
            )


def _check_recipient(shop: Shop, request: EmailRequest, now: datetime) -> None:
    """Même document, même adresse : `RECIPIENT_LIMIT` envois par 24 h."""
    since = now - timedelta(hours=24)
    times = (
        counted(shop)
        .filter(
            document_kind=request['document_kind'],
            document_id=request['document_id'],
            to_email__iexact=request['to'],
            created_at__gte=since,
        )
        .order_by('created_at')
        .values_list('created_at', flat=True)
    )
    if len(times) >= RECIPIENT_LIMIT:
        raise DocumentEmailError(
            'email_recipient_limit',
            limit=RECIPIENT_LIMIT,
            resets_at=times[len(times) - RECIPIENT_LIMIT] + timedelta(hours=24),
        )


def _check_new_account(shop: Shop, request: EmailRequest, now: datetime) -> None:
    """Compte récent : au plus `NEW_ACCOUNT_RECIPIENTS_PER_HOUR` adresses
    distinctes sur l'heure glissante ; une adresse déjà servie reste permise."""
    if not is_new_account(shop, now):
        return
    recent = counted(shop).filter(created_at__gte=now - timedelta(hours=1))
    addresses = set(recent.annotate(to=Lower('to_email')).values_list('to', flat=True))
    if request['to'].lower() in addresses:
        return
    if len(addresses) >= NEW_ACCOUNT_RECIPIENTS_PER_HOUR:
        first = recent.order_by('created_at').values_list('created_at', flat=True)[0]
        raise DocumentEmailError(
            'email_new_account_limit',
            limit=NEW_ACCOUNT_RECIPIENTS_PER_HOUR,
            resets_at=first + timedelta(hours=1),
        )


# ── Valeurs proposées ────────────────────────────────────────────────────────


def document_language(document: Document) -> str:
    """Langue figée du PDF : `en` ou `fr` (le PDF n'existe pas en arabe)."""
    return 'en' if (document.presentation or {}).get('language') == 'en' else 'fr'


def _money(amount: Decimal, currency: str, language: str) -> str:
    return format_currency(amount, currency, locale=language, numbering_system='latn')


def _deadline(document: Document) -> date | None:
    """Échéance d'une facture à régler, ou validité d'un devis."""
    if isinstance(document, Quote):
        return document.valid_until
    return document.due_date if document.status == Invoice.STATUS_ISSUED else None


def default_subject(document: Document, kind: str) -> str:
    return text(
        document_language(document),
        f'subject.{kind}',
        number=document.number,
        shop=document.seller_name,
    )


def default_message(document: Document, kind: str) -> str:
    language = document_language(document)
    client = document.buyer_name.strip()
    greeting = (
        text(language, 'greeting', client=client)
        if client
        else text(language, 'greeting.anonymous')
    )
    total = _money(document.total_ttc, document.currency, language)
    body = text(language, f'body.{kind}', number=document.number, total=total)
    if deadline := _deadline(document):
        when = format_date(deadline, 'long', locale=language)
        body += text(language, f'due.{kind}', date=when)
    closing = text(language, 'closing')
    return f'{greeting}\n\n{body}.\n\n{closing}\n{document.seller_name}'


def _window_data(window: Window) -> dict[str, object]:
    return {
        'limit': window.limit,
        'used': window.used,
        'resets_at': window.resets_at,
    }


def prepare(shop: Shop, user: User, kind: str, document_id: UUID) -> dict[str, object]:
    """Valeurs proposées pour la feuille d'envoi, et quotas restants."""
    document = load_document(shop, kind, document_id)
    check_sendable(document)
    language = document_language(document)
    windows = quota_windows(shop, timezone.now())
    return {
        'to': document.buyer_email,
        'reply_to': user.email,
        'subject': default_subject(document, kind),
        'message': default_message(document, kind),
        'language': language,
        'quota': {name: _window_data(window) for name, window in windows.items()},
    }


# ── Mise en file ─────────────────────────────────────────────────────────────


def history(shop: Shop, kind: str, document_id: UUID) -> QuerySet[DocumentEmail]:
    """Envois d'un document de la boutique, du plus récent au plus ancien."""
    load_document(shop, kind, document_id)
    return DocumentEmail.objects.filter(
        shop=shop, document_kind=kind, document_id=document_id
    ).order_by('-created_at', '-id')[:HISTORY_SIZE]


def _same_request(email: DocumentEmail, request: EmailRequest) -> bool:
    """Même envoi rejoué ? Le message n'est pas comparé : il est vidé en fin d'envoi."""
    return (
        email.document_kind == request['document_kind']
        and email.document_id == request['document_id']
        and email.to_email.lower() == request['to'].lower()
        and email.reply_to.lower() == request['reply_to'].lower()
        and email.subject == request['subject']
        and email.copy_to_self == request['copy_to_self']
    )


def queue_email(
    shop: Shop, user: User, request: EmailRequest, key: UUID | None
) -> DocumentEmail:
    """Crée l'envoi (`queued`) et planifie la tâche après la transaction.

    Ligne `shops` verrouillée avant de compter (comme `subscriptions.limits`) :
    deux envois simultanés passent l'un après l'autre, le second compte le
    premier. Une clé déjà servie au même envoi renvoie cet envoi, sans nouvelle
    tâche ; à un autre envoi : `idempotency_key_reused`.
    """
    from .tasks import send_document_email

    kind = request['document_kind']
    with transaction.atomic():
        document = load_document(shop, kind, request['document_id'])
        # Client verrouillé en premier (ordre de l'effacement) : un envoi
        # concurrent passe avant l'effacement, qui le supprime, ou après, refusé.
        if document.customer_id and not lock_active_customer(
            document.customer_id, shop.pk
        ):
            raise DocumentEmailError('customer_erased')
        Shop.objects.select_for_update().only('pk').get(pk=shop.pk)
        if key is not None:
            replayed = DocumentEmail.objects.filter(shop=shop, idempotency_key=key)
            if (email := replayed.first()) is not None:
                if not _same_request(email, request):
                    raise DocumentEmailError('idempotency_key_reused')
                return email
        check_sendable(document)
        now = timezone.now()
        _check_windows(shop, now)
        _check_recipient(shop, request, now)
        _check_new_account(shop, request, now)
        email = DocumentEmail.objects.create(
            shop=shop,
            document_kind=kind,
            document_id=document.pk,
            document_number=document.number,
            sent_by=user,
            to_email=request['to'],
            reply_to=request['reply_to'],
            copy_to_self=request['copy_to_self'],
            subject=request['subject'],
            message=request['message'],
            idempotency_key=key,
        )
        transaction.on_commit(lambda: send_document_email.delay(str(email.id)))
    return email
