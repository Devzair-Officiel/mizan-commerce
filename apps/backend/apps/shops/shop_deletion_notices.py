"""E-mails de la suppression différée d'une boutique, une fois décidée :
propriétaire, membres, support. Demande, rappel et annulation :
`shop_deletion_owner`.

Ni nom de boutique ni donnée supprimée. Propriétaire et membres en français ou en
anglais (repli), support en français. L'adresse d'un membre n'est jamais écrite en
base ; celle du propriétaire l'est le temps de l'envoi (`contact_email`), réessayé
à chaque passage de `shop_deletion_run`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.db.models import Max, Q

from apps.accounts.models import User

from .models import DataRequest
from .shop_deletion import deletions

logger = logging.getLogger(__name__)

Status = DataRequest.Status
FALLBACK_LANGUAGE = 'en'
SMTP_TIMEOUT = 30
ALERT_INTERVAL = timedelta(hours=24)
# Au-delà, un report ou un nettoyage ne se règle plus tout seul.
STUCK_AFTER = timedelta(hours=24)
SUBSCRIPTION_CODES = frozenset(
    {'subscription_active', 'waiver_missing', 'period_extended'}
)

TEXTS: dict[str, dict[str, str]] = {
    'fr': {
        'greeting': 'Bonjour,',
        'deleted_subject': 'Votre boutique Mizan est supprimée',
        'deleted': (
            'Comme demandé, votre boutique et ses données ont été supprimées. Ses '
            'photos, logos et documents importés sont effacés juste après.'
        ),
        'member_subject': 'Une boutique Mizan dont vous étiez membre est supprimée',
        'member': (
            "Le propriétaire d'une boutique Mizan dont vous étiez membre l'a "
            'supprimée. Vous ne pouvez plus y accéder.'
        ),
        'account_deleted': (
            "Votre compte a été supprimé avec elle, car il n'était rattaché à "
            'aucune autre boutique.'
        ),
        'account_kept': (
            'Votre compte reste ouvert : il est rattaché à une autre boutique.'
        ),
        'stopped_deleted': (
            "Votre abonnement s'est arrêté avant la fin de la période payée, comme "
            'vous l’aviez accepté. Plus rien ne sera prélevé.'
        ),
        'retention': (
            'Les sauvegardes disparaissent au bout de 30 jours. Vos factures '
            "d'abonnement, s'il y en a, sont conservées par obligation comptable."
        ),
        'failed_subject': "Votre boutique Mizan n'a pas été supprimée",
        'failed': (
            "La suppression programmée de votre boutique n'a pas eu lieu et la "
            'demande est close. Vos données ne sont pas touchées.'
        ),
        'failed_subscription': (
            'La raison : un abonnement est encore en cours. Résiliez-le, puis '
            'refaites la demande.'
        ),
        'stopped_failed': (
            'Votre abonnement payant, lui, a déjà été arrêté : plus rien ne sera '
            'prélevé et votre boutique est passée à la formule Découverte. '
            'Écrivez-nous pour le rétablir.'
        ),
        'support': 'Une question ? Écrivez-nous à {email}.',
    },
    'en': {
        'greeting': 'Hello,',
        'deleted_subject': 'Your Mizan shop has been deleted',
        'deleted': (
            'As requested, your shop and its data have been deleted. Its photos, '
            'logos and imported documents are erased right after.'
        ),
        'member_subject': 'A Mizan shop you belonged to has been deleted',
        'member': (
            'The owner of a Mizan shop you belonged to has deleted it. You can no '
            'longer access it.'
        ),
        'account_deleted': (
            'Your account was deleted with it, as it belonged to no other shop.'
        ),
        'account_kept': 'Your account stays open: it belongs to another shop.',
        'stopped_deleted': (
            'Your subscription ended before the end of the paid period, as you had '
            'agreed. You will not be charged again.'
        ),
        'retention': (
            'Backups disappear after 30 days. Your subscription invoices, if any, '
            'are kept to meet accounting obligations.'
        ),
        'failed_subject': 'Your Mizan shop has not been deleted',
        'failed': (
            'The scheduled deletion of your shop did not take place and the request '
            'is closed. Your data is not affected.'
        ),
        'failed_subscription': (
            'The reason: a subscription is still running. Cancel it, then make the '
            'request again.'
        ),
        'stopped_failed': (
            'Your paid subscription, however, has already been stopped: you will '
            'not be charged again and your shop is now on the free plan. Write to '
            'us to restore it.'
        ),
        'support': 'Any questions? Write to us at {email}.',
    },
}


@dataclass(frozen=True)
class Recipient:
    """Membre à prévenir, lu avant la suppression ; en mémoire seulement."""

    email: str
    language: str
    account_deleted: bool


# ── Propriétaire et membres ──────────────────────────────────────────────────


def notify_members(request: DataRequest, members: list[Recipient]) -> None:
    """Un seul essai : les adresses ne sont pas gardées."""
    for member in members:
        account = 'account_deleted' if member.account_deleted else 'account_kept'
        _send_texts(request, member, 'member_subject', ['member', account])


def send_pending_notices() -> None:
    """Messages pas encore partis : propriétaire, puis compte rendu au support."""
    for request in deletions().exclude(contact_email=''):
        if _notify_owner(request):
            deletions().filter(pk=request.pk).update(
                contact_email='', contact_language=''
            )
    for request in deletions().filter(support_report_due=True):
        if send_email(settings.SUPPORT_EMAIL, *support_report(request), request.pk):
            deletions().filter(pk=request.pk).update(support_report_due=False)


def _notify_owner(request: DataRequest) -> bool:
    kept = User.objects.filter(pk=request.requester_id).exists()
    owner = Recipient(request.contact_email, request.contact_language, not kept)
    stopped = request.subscription_stopped_at is not None
    if request.status == Status.FAILED:
        parts = ['failed']
        if request.error_code in SUBSCRIPTION_CODES:
            parts.append('failed_subscription')
        if stopped:
            parts.append('stopped_failed')
        return _send_texts(request, owner, 'failed_subject', parts)
    parts = ['deleted', 'account_kept' if kept else 'account_deleted']
    if stopped:
        parts.append('stopped_deleted')
    return _send_texts(request, owner, 'deleted_subject', [*parts, 'retention'])


def _send_texts(
    request: DataRequest, to: Recipient, subject: str, parts: list[str]
) -> bool:
    texts = TEXTS.get(to.language, TEXTS[FALLBACK_LANGUAGE])
    body = [texts[key] for key in ('greeting', *parts)]
    body.append(texts['support'].format(email=settings.SUPPORT_EMAIL))
    return send_email(to.email, texts[subject], '\n\n'.join(body) + '\n', request.pk)


# ── Support ──────────────────────────────────────────────────────────────────


def support_report(request: DataRequest) -> tuple[str, str]:
    """Compte rendu à reporter au registre des demandes : ids, dates, nombres."""
    done = request.status == Status.COMPLETED
    cancelled = request.status == Status.CANCELLED
    outcome = (
        'supprimée'
        if done
        else 'annulée par le propriétaire, boutique intacte'
        if cancelled
        else 'échec définitif, boutique intacte'
    )
    stopped = request.subscription_stopped_at
    lines = [
        'À reporter au registre des demandes RGPD (rgpd.md, §2).',
        '',
        'Type : suppression de boutique, demandée depuis les Paramètres',
        f'Résultat : {outcome}',
        f'Boutique : {request.shop_id}',
        f'Demande : {request.pk}, faite le {_utc(request.created_at)}',
    ]
    if done:
        pages = ', '.join(request.page_ids) or 'aucune'
        lines += [
            f'Supprimée le : {_utc(request.deleted_at)} (point de restauration)',
            f'Lignes : {request.row_count} ; fichiers : {request.file_count}',
            f'Pages publiques : {pages}',
        ]
    elif cancelled:
        lines.append(f'Annulée le : {_utc(request.finished_at)}')
    else:
        lines += [
            f'Refusée le : {_utc(request.finished_at)}',
            f'Code : {request.error_code}',
        ]
    lines.append(
        f'Abonnement Stripe arrêté par la suppression : '
        f'{_utc(stopped) if stopped else "non"}'
    )
    if stopped and not done:
        lines += [
            '',
            "ATTENTION : l'abonnement est arrêté alors que la boutique existe "
            'toujours. Voir avec le propriétaire : le rétablir ou rembourser.',
        ]
    result = 'faite' if done else 'annulée' if cancelled else 'en échec'
    return f'[Mizan] Suppression de boutique {result}', '\n'.join(lines) + '\n'


def warn_support(now: datetime, *, enabled: bool) -> bool:
    """Un seul message pour toutes les demandes bloquées, une fois par 24 h au
    plus ; vrai s'il est parti."""
    blocked = Q(status=Status.SCHEDULED, postponed_since__lte=now - STUCK_AFTER) | Q(
        status=Status.CLEANING, deleted_at__lte=now - STUCK_AFTER
    )
    if not enabled:
        blocked |= Q(status=Status.SCHEDULED, due_at__lte=now)
    stuck = list(deletions().filter(blocked).order_by('due_at'))
    last = deletions().aggregate(last=Max('support_alerted_at'))['last']
    if not stuck or (last is not None and last > now - ALERT_INTERVAL):
        return False
    rows = deletions().filter(pk__in=[request.pk for request in stuck])
    # Noté avant l'envoi : un worker tué ici saute un jour, sans doubler l'alerte.
    rows.update(support_alerted_at=now)
    sent = send_email(settings.SUPPORT_EMAIL, *_alert(stuck, enabled), stuck[0].pk)
    if not sent:
        rows.update(support_alerted_at=None)
    return sent


def _alert(stuck: list[DataRequest], enabled: bool) -> tuple[str, str]:
    lines = ['Suppressions de boutique qui n’avancent pas (rgpd.md, §5) :', '']
    if not enabled:
        lines[:0] = [
            "L'interrupteur SHOP_DELETION_ENABLED est coupé : aucune suppression "
            "ne s'exécute.",
            '',
        ]
    for request in stuck:
        state = (
            'fichiers restants'
            if request.status == Status.CLEANING
            else f'reportée, code {request.error_code or "-"}'
        )
        lines.append(
            f'- demande {request.pk}, boutique {request.shop_id}, échue le '
            f'{_utc(request.due_at)} : {state}'
        )
    return '[Mizan] Suppressions de boutique en attente', '\n'.join(lines) + '\n'


def _utc(moment: datetime) -> str:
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
