"""Lien de partage d'une facture ou d'un devis émis (lot 11) : création,
désactivation, remise du PDF sans connexion et purge.

Le jeton (`secrets.token_urlsafe(32)`) n'est rendu qu'une fois, à la création :
seule son empreinte SHA-256 est gardée, et ni le jeton ni l'adresse du lien
n'entrent dans le journal d'audit ou les logs (les chemins `/d/<jeton>` et
`/api/public/documents/<jeton>/` sont masqués par `core.redaction`). Aucune
ouverture n'est enregistrée.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.core.models import AuditLog
from apps.customers.services import (
    InvalidPhoneNumber,
    lock_active_customer,
    normalize_phone,
)
from apps.shops.models import Shop

from .document_email import (
    INVOICE,
    Document,
    _money,
    document_language,
    is_sendable,
    load_document,
)
from .document_email_delivery import Attachment, current_document, render_attachment
from .document_email_texts import text
from .models import DocumentShareLink
from .services import _first_name

if TYPE_CHECKING:
    from apps.accounts.models import User

VALIDITY = timedelta(days=90)
MAX_ACTIVE_LINKS = 10
# Liens expirés ou désactivés : supprimés 30 jours après.
RETENTION = timedelta(days=30)
PUBLIC_PATH = '/d/'

ERRORS = {
    'not_issued': "Ce document n'est pas émis : il ne se partage pas par lien.",
    'customer_erased': (
        'Le client de ce document a été effacé : le document ne se partage plus.'
    ),
    'share_link_limit': (
        f'Ce document a déjà {MAX_ACTIVE_LINKS} liens actifs : désactivez '
        "les anciens liens avant d'en créer un autre."
    ),
}


class DocumentLinkError(Exception):
    """Refus métier : `code`, clé de `ERRORS`."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class CreatedLink:
    url: str
    expires_at: datetime
    message: str
    phone: str


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def link_url(token: str) -> str:
    return f'{settings.FRONTEND_URL.rstrip("/")}{PUBLIC_PATH}{token}'


def _active(now: datetime) -> Q:
    return Q(revoked_at__isnull=True, expires_at__gt=now)


def _links(shop: Shop, kind: str, document_id: UUID) -> QuerySet[DocumentShareLink]:
    return DocumentShareLink.objects.filter(
        shop=shop, document_kind=kind, document_id=document_id
    )


def active_count(shop: Shop, kind: str, document_id: UUID) -> int:
    """Liens encore valides d'un document de la boutique (404 sinon)."""
    load_document(shop, kind, document_id)
    return _links(shop, kind, document_id).filter(_active(timezone.now())).count()


# ── Message préparé ──────────────────────────────────────────────────────────


def _client(document: Document) -> str:
    """Prénom du client lié au document, sinon le nom de l'acheteur."""
    if document.customer is not None and (first := _first_name(document.customer)):
        return first
    return document.buyer_name.strip()


def share_message(document: Document, kind: str, url: str) -> str:
    """Texte proposé pour WhatsApp, dans la langue du document ; modifiable."""
    language = document_language(document)
    client = _client(document)
    greeting = (
        text(language, 'greeting', client=client)
        if client
        else text(language, 'greeting.anonymous')
    )
    body = text(
        language,
        f'share.{kind}',
        number=document.number,
        total=_money(document.total_ttc, document.currency, language),
        shop=document.seller_name,
        url=url,
    )
    return f'{greeting} {body}'


def buyer_phone(document: Document, shop: Shop) -> str:
    """Numéro de l'acheteur en E.164 (`normalize_phone`), vide s'il est
    absent ou illisible : `buyer_phone` est copié du client (E.164) ou saisi
    librement sur le brouillon."""
    try:
        return normalize_phone(
            document.buyer_phone, document.buyer_country or shop.country
        )
    except InvalidPhoneNumber:
        return ''


# ── Création et désactivation ────────────────────────────────────────────────


def _audit(
    shop: Shop, user: User, action: str, document: Document, kind: str, **extra: object
) -> None:
    AuditLog.objects.create(
        shop_id=shop.pk,
        user=user,
        action=action,
        model_name='Invoice' if kind == INVOICE else 'Quote',
        object_id=str(document.pk),
        object_repr=document.number,
        changes={'document_kind': kind, 'document_number': document.number, **extra},
    )


def create_link(shop: Shop, user: User, kind: str, document_id: UUID) -> CreatedLink:
    """Nouveau lien de 90 jours, à chaque geste (un jeton émis ne se relit pas).

    Ligne `shops` verrouillée avant de compter, comme `queue_email` : deux
    créations simultanées ne dépassent pas `MAX_ACTIVE_LINKS`.
    """
    with transaction.atomic():
        document = load_document(shop, kind, document_id)
        # Client verrouillé en premier (ordre de l'effacement) : un lien créé
        # pendant l'effacement est désactivé par lui, ou refusé après.
        if document.customer_id and not lock_active_customer(
            document.customer_id, shop.pk
        ):
            raise DocumentLinkError('customer_erased')
        Shop.objects.select_for_update().only('pk').get(pk=shop.pk)
        if not is_sendable(document):
            raise DocumentLinkError('not_issued')
        now = timezone.now()
        if _links(shop, kind, document.pk).filter(_active(now)).count() >= (
            MAX_ACTIVE_LINKS
        ):
            raise DocumentLinkError('share_link_limit')
        token = secrets.token_urlsafe(32)
        link = DocumentShareLink.objects.create(
            shop=shop,
            document_kind=kind,
            document_id=document.pk,
            token_hash=hash_token(token),
            created_by=user,
            expires_at=now + VALIDITY,
        )
        expires_at = link.expires_at.isoformat()
        _audit(
            shop, user, 'document_link_created', document, kind, expires_at=expires_at
        )
    url = link_url(token)
    return CreatedLink(
        url=url,
        expires_at=link.expires_at,
        message=share_message(document, kind, url),
        phone=buyer_phone(document, shop),
    )


def revoke_links(shop: Shop, user: User, kind: str, document_id: UUID) -> int:
    """Désactive en une requête les liens actifs du document ; deux appels
    simultanés ne comptent chaque lien qu'une fois."""
    document = load_document(shop, kind, document_id)
    with transaction.atomic():
        revoked = (
            _links(shop, kind, document.pk)
            .filter(_active(timezone.now()))
            .update(revoked_at=timezone.now())
        )
        if revoked:
            _audit(shop, user, 'document_link_revoked', document, kind, revoked=revoked)
    return revoked


# ── Remise publique et purge ─────────────────────────────────────────────────


def shared_pdf(token: str) -> Attachment | None:
    """PDF d'un lien valide, mêmes octets et même nom que le téléchargement ;
    `None` pour toute impossibilité (jeton inconnu, expiré ou désactivé,
    document supprimé ou plus « envoyable »). Rien n'est enregistré."""
    link = (
        DocumentShareLink.objects.select_related('shop')
        .filter(_active(timezone.now()), token_hash=hash_token(token))
        .first()
    )
    if link is None:
        return None
    document = current_document(link.shop, link.document_kind, link.document_id)
    if document is None or not is_sendable(document):
        return None
    return render_attachment(document)


def purge(now: datetime | None = None) -> int:
    """Supprime les liens expirés ou désactivés depuis plus de 30 jours."""
    limit = (now or timezone.now()) - RETENTION
    stale = Q(expires_at__lt=limit) | Q(revoked_at__lt=limit)
    deleted, _ = DocumentShareLink.objects.filter(stale).delete()
    return deleted
