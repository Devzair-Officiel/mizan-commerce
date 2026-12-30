"""E-mails des suppressions différées : envoi, communs à celle d'une boutique
(`shop_deletion_owner`, `shop_deletion_notices`) et à celle d'un compte
(`accounts.account_deletion_notices`).

Message d'avant l'échéance : noté sur la demande (`notice_due`) dans la transaction
qui la change, réservé par un `UPDATE` avant l'envoi : deux workers n'envoient pas
deux fois le même. Échec d'envoi : remis en attente pour le passage suivant.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.db.models import QuerySet
from django.utils import translation
from django.utils.formats import date_format

from .deletion_engine import all_deletions
from .models import DataRequest, ShopMember

logger = logging.getLogger(__name__)

Notice = DataRequest.Notice
Status = DataRequest.Status
FALLBACK_LANGUAGE = 'en'
SMTP_TIMEOUT = 30
REMINDER_BEFORE = timedelta(hours=24)
DATE_FORMATS = {'fr': r'j F Y à G \h i', 'en': 'j F Y, H:i'}
# État dans lequel chaque message a encore un sens.
EXPECTED = {
    Notice.REQUESTED: Status.SCHEDULED,
    Notice.REMINDER: Status.SCHEDULED,
    Notice.CANCELLED: Status.CANCELLED,
    Notice.OWNER: Status.COMPLETED,
}
# Adresse, sujet, texte.
Message = tuple[str, str, str]


def queue_reminders(now: datetime) -> int:
    """Un seul rappel par demande, dans les 24 heures qui précèdent l'échéance."""
    return (
        all_deletions()
        .filter(
            status=Status.SCHEDULED,
            reminded_at=None,
            due_at__gt=now,
            due_at__lte=now + REMINDER_BEFORE,
        )
        .update(notice_due=Notice.REMINDER, reminded_at=now)
    )


def send_queued(
    requests: QuerySet[DataRequest], build: Callable[[DataRequest], Message | None]
) -> int:
    """Messages en attente (`notice_due`) ; renvoie le nombre d'e-mails partis.
    `build` relit l'adresse à l'envoi, `None` s'il n'y a plus personne à prévenir."""
    return sum(
        _send_one(requests, request, build)
        for request in requests.exclude(notice_due='')
    )


def _send_one(
    requests: QuerySet[DataRequest],
    request: DataRequest,
    build: Callable[[DataRequest], Message | None],
) -> bool:
    notice = request.notice_due
    rows = requests.filter(pk=request.pk, status=request.status)
    if not rows.filter(notice_due=notice).update(notice_due=''):
        return False
    message = build(request) if request.status == EXPECTED[Notice(notice)] else None
    if message is None:
        return False
    sent = send_email(*message, request.pk)
    if not sent:
        rows.filter(notice_due='').update(notice_due=notice)
    return sent


def send_outcomes(
    requests: QuerySet[DataRequest],
    notify: Callable[[DataRequest], bool],
    report: Callable[[DataRequest], tuple[str, str]],
) -> None:
    """Issue d'une suppression : au demandeur, dont l'adresse est effacée une fois
    le message parti, puis au support."""
    for request in requests.exclude(contact_email=''):
        if notify(request):
            requests.filter(pk=request.pk).update(contact_email='', contact_language='')
    for request in requests.filter(support_report_due=True):
        if send_email(settings.SUPPORT_EMAIL, *report(request), request.pk):
            requests.filter(pk=request.pk).update(support_report_due=False)


def shop_owner(shop_id: UUID) -> ShopMember | None:
    """Propriétaire du moment, avec son compte et sa boutique."""
    return (
        ShopMember.objects.filter(shop_id=shop_id, role=ShopMember.ROLE_OWNER)
        .select_related('user', 'shop')
        .first()
    )


def local_date(moment: datetime | None, zone: str, language: str) -> str:
    """Heure de la boutique, fuseau indiqué."""
    if moment is None:
        return ''
    with translation.override(language):
        local = date_format(moment.astimezone(ZoneInfo(zone)), DATE_FORMATS[language])
    return f'{local} ({zone})'


def utc(moment: datetime) -> str:
    """Forme attendue par `restore.sh --time`, qui refuse les fractions : à la
    seconde, arrondie vers le bas, donc avant la suppression."""
    return moment.astimezone(UTC).strftime('%Y-%m-%d %H:%M:%S+00:00')


def send_email(to: str, subject: str, body: str, request_id: UUID) -> bool:
    """Un échec est journalisé sans adresse ni contenu."""
    try:
        EmailMessage(
            subject=subject,
            body=body,
            to=[to],
            connection=get_connection(timeout=SMTP_TIMEOUT),
        ).send()
    except Exception as exc:
        logger.warning(
            'Suppression %s : e-mail non envoyé (%s)', request_id, type(exc).__name__
        )
        return False
    return True
