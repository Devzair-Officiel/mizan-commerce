"""Envoi d'un `DocumentEmail` par la tâche `send_document_email` : réservation
atomique, PDF du document, SMTP, réessais, journal d'audit ; purge et reprise
des envois interrompus.

`sent` = remis au serveur de messagerie, ni reçu ni lu. Le corps est vidé dès
que l'envoi est terminé (`sent` ou `failed`) ; le PDF n'est jamais conservé.
"""

from __future__ import annotations

import logging
import re
import smtplib
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.utils import formataddr, parseaddr
from uuid import UUID

from celery.exceptions import SoftTimeLimitExceeded
from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.db.models import F
from django.utils import timezone

from apps.core.models import AuditLog
from apps.invoices.listing import with_relations
from apps.invoices.models import Invoice
from apps.invoices.pdf import build_invoice_pdf, invoice_pdf_filename
from apps.quotes.models import Quote
from apps.quotes.pdf import build_quote_pdf, quote_pdf_filename
from apps.shops.models import Shop

from .document_email import (
    INTERRUPTED,
    INVOICE,
    Document,
    document_language,
    is_sendable,
)
from .document_email_texts import text
from .models import DocumentEmail

logger = logging.getLogger(__name__)

Status = DocumentEmail.Status
# Issues de `deliver`.
SENT, FAILED, RETRY, SKIPPED = 'sent', 'failed', 'retry', 'skipped'
# Réessais après un échec temporaire (réseau, SMTP 4xx) : 1 min, 5 min, 30 min.
RETRY_DELAYS = (60, 300, 1800)
MAX_PDF_BYTES = 10 * 1024 * 1024
SMTP_TIMEOUT = 30
# Une tentative : au-delà de 90 s, échec temporaire (réessai) ; à 120 s, le
# worker tue la tâche et l'envoi reste `sending` jusqu'à `fail_stalled`.
SOFT_TIME_LIMIT = 90
TIME_LIMIT = 120
SENDER_NAME_MAX = 60
# Au-delà, un envoi encore `queued` ou `sending` a perdu sa tâche (worker
# arrêté) : réessais compris, un envoi dure moins de 45 minutes.
STALLED_AFTER = timedelta(hours=2)
RETENTION_MONTHS = 12
_UNSAFE_NAME = re.compile(r'[<>"\\]')


@dataclass(frozen=True)
class Attachment:
    document: Document
    filename: str
    pdf: bytes


def _clean_name(raw: str) -> str:
    """Sans caractère de contrôle (sauts de ligne compris) ni `<>"\\`, espaces
    resserrés, 60 caractères au plus."""
    visible = ''.join(c for c in raw if unicodedata.category(c)[0] != 'C')
    return ' '.join(_UNSAFE_NAME.sub('', visible).split())[:SENDER_NAME_MAX].strip()


def sender_name(shop_name: str, account_name: str, language: str) -> str:
    """Nom du commerce seul ; vide une fois nettoyé : nom du compte qui envoie,
    puis « Facturation » (« Billing » en anglais). Jamais le nom de Mizan."""
    return (
        _clean_name(shop_name)
        or _clean_name(account_name)
        or text(language, 'sender.fallback')
    )


def from_address(name: str) -> str:
    """Toujours l'adresse de Mizan, jamais celle du commerçant (SPF, DKIM) ; nom
    non ASCII encodé par `formataddr` (RFC 2047)."""
    address = parseaddr(settings.DEFAULT_FROM_EMAIL)[1]
    return formataddr((name, address))


def load_document(email: DocumentEmail) -> Document | None:
    """Le document dans son état actuel ; `None` s'il n'existe plus dans la
    boutique."""
    return current_document(email.shop, email.document_kind, email.document_id)


def current_document(shop: Shop, kind: str, document_id: UUID) -> Document | None:
    """Document de `shop`, relations du PDF chargées ; `None` sinon. Sert aussi
    au lien de partage (`document_link`)."""
    rows = {'shop_id': shop.pk, 'pk': document_id}
    if kind == INVOICE:
        qs = with_relations(Invoice.objects.select_related('shop'), shop)
        return qs.filter(**rows).first()
    qs = Quote.objects.select_related('shop', 'customer', 'invoice')
    return qs.filter(**rows).first()


def render_attachment(document: Document) -> Attachment:
    """PDF du document, mêmes octets et même nom que `GET …/<id>/pdf/`."""
    if isinstance(document, Invoice):
        pdf, filename = build_invoice_pdf(document), invoice_pdf_filename(document)
    else:
        pdf, filename = build_quote_pdf(document), quote_pdf_filename(document)
    return Attachment(document, filename, pdf)


def build_message(email: DocumentEmail, attachment: Attachment) -> EmailMessage:
    """Texte brut, exactement le message saisi ; `Reply-To` validé, copie
    cachée à cette adresse sur demande. `X-Mizan-Email-Id` : identifiant de la
    ligne, sans donnée personnelle (retrouver un envoi signalé)."""
    account = email.sent_by.full_name if email.sent_by else ''
    name = sender_name(email.shop.name, account, document_language(attachment.document))
    message = EmailMessage(
        subject=email.subject,
        body=email.message,
        from_email=from_address(name),
        to=[email.to_email],
        bcc=[email.reply_to] if email.copy_to_self else [],
        reply_to=[email.reply_to],
        connection=get_connection(timeout=SMTP_TIMEOUT),
        headers={'X-Mizan-Email-Id': str(email.pk)},
    )
    message.attach(attachment.filename, attachment.pdf, 'application/pdf')
    return message


def smtp_failure(exc: Exception) -> str | None:
    """Code d'un échec définitif ; `None` pour un échec temporaire (réseau,
    déconnexion, SMTP 4xx, limite de temps de la tâche), qui sera réessayé."""
    if isinstance(exc, SoftTimeLimitExceeded):
        return None
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        codes = [code for code, _ in exc.recipients.values()]
        temporary = bool(codes) and all(400 <= code < 500 for code in codes)
        return None if temporary else 'smtp_refused'
    if isinstance(exc, smtplib.SMTPResponseException):
        return None if 400 <= exc.smtp_code < 500 else 'smtp_refused'
    if isinstance(exc, smtplib.SMTPException | OSError):
        return None
    return 'send_error'


def _reserve(email_id: str) -> bool:
    """`queued` → `sending` en une requête : deux tâches simultanées pour le même
    envoi, une seule le réserve (et l'envoie)."""
    reserved = DocumentEmail.objects.filter(pk=email_id, status=Status.QUEUED).update(
        status=Status.SENDING, attempts=F('attempts') + 1
    )
    return reserved == 1


def finish(
    email: DocumentEmail,
    status: str,
    error_code: str = '',
    *,
    current: tuple[str, ...] = (Status.SENDING,),
) -> bool:
    """Fin de course : statut, corps vidé, audit (type, numéro, statut,
    tentatives, code ; jamais l'adresse ni le contenu). Seulement si l'envoi
    est encore dans l'un des états `current`."""
    now = timezone.now()
    done = DocumentEmail.objects.filter(pk=email.pk, status__in=current).update(
        status=status,
        error_code=error_code,
        message='',
        sent_at=now if status == Status.SENT else None,
    )
    if not done:
        return False
    AuditLog.objects.create(
        shop_id=email.shop_id,
        user_id=email.sent_by_id,
        action=f'document_email_{status}',
        model_name='Invoice' if email.document_kind == INVOICE else 'Quote',
        object_id=str(email.document_id),
        object_repr=email.document_number,
        changes={
            'document_kind': email.document_kind,
            'document_number': email.document_number,
            'status': status,
            'attempts': email.attempts,
            'error_code': error_code,
        },
    )
    return True


def _fail(email: DocumentEmail, code: str) -> str:
    extra = {'email_id': str(email.pk), 'code': code}
    logger.warning('Document email failed', extra=extra)
    finish(email, Status.FAILED, code)
    return FAILED


def _attachment_or_failure(email: DocumentEmail) -> Attachment | str:
    """Pièce jointe, ou code d'échec définitif. Le statut du document est relu :
    annulé ou plus émis depuis la mise en file, il ne part pas. Une
    erreur de rendu est journalisée sans trace (le message d'une exception peut
    citer le client)."""
    try:
        document = load_document(email)
        if document is None:
            return 'document_missing'
        if not is_sendable(document):
            return 'not_issued'
        attachment = render_attachment(document)
    except SoftTimeLimitExceeded:
        raise
    except Exception as exc:  # noqa: BLE001 — échec définitif `pdf_error`.
        extra = {'email_id': str(email.pk), 'error': type(exc).__name__}
        logger.warning('Document email PDF failed', extra=extra)
        return 'pdf_error'
    if len(attachment.pdf) > MAX_PDF_BYTES:
        return 'pdf_too_large'
    return attachment


def deliver(email_id: str, *, last_attempt: bool) -> str:
    """Une tentative d'envoi. Échec temporaire (limite de temps de la tâche
    comprise) : l'envoi repasse `queued` et `RETRY` est renvoyé, sauf à la
    dernière tentative (`smtp_temporary_exhausted`)."""
    if not _reserve(email_id):
        return SKIPPED
    email = DocumentEmail.objects.select_related('shop', 'sent_by').get(pk=email_id)
    try:
        attachment = _attachment_or_failure(email)
        if not isinstance(attachment, str):
            build_message(email, attachment).send()
    except Exception as exc:  # noqa: BLE001 — classé ci-dessous, jamais relancé.
        code = smtp_failure(exc)
        if code is None and not last_attempt:
            DocumentEmail.objects.filter(pk=email.pk, status=Status.SENDING).update(
                status=Status.QUEUED
            )
            return RETRY
        return _fail(email, code or 'smtp_temporary_exhausted')
    if isinstance(attachment, str):
        return _fail(email, attachment)
    finish(email, Status.SENT)
    return SENT


def fail_stalled(now: datetime | None = None) -> int:
    """Envois restés `queued` ou `sending` (tâche perdue) : `failed`, code
    `interrupted`. Le message a pu partir : l'historique ne dit pas « remis »."""
    limit = (now or timezone.now()) - STALLED_AFTER
    stalled = DocumentEmail.objects.filter(
        status__in=(Status.QUEUED, Status.SENDING), created_at__lt=limit
    )
    current = (Status.QUEUED, Status.SENDING)
    return sum(
        finish(email, Status.FAILED, INTERRUPTED, current=current) for email in stalled
    )


def purge(now: datetime | None = None) -> int:
    """Supprime les envois de plus de 12 mois."""
    now = now or timezone.now()
    try:
        limit = now.replace(year=now.year - RETENTION_MONTHS // 12)
    except ValueError:  # 29 février
        limit = now.replace(year=now.year - RETENTION_MONTHS // 12, day=28)
    deleted, _ = DocumentEmail.objects.filter(created_at__lt=limit).delete()
    return deleted
