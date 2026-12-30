"""E-mails de la suppression différée d'un compte. Envoi : `shops.deletion_mail`.

Au membre : demande, veille, annulation, fin ou refus. Au propriétaire de la
boutique : à la fin seulement, sans nommer le membre, dont le nom et l'adresse
viennent d'être supprimés. Au support : compte rendu en français, sans donnée
personnelle.
"""

from __future__ import annotations

from django.conf import settings

from apps.shops.deletion_mail import (
    FALLBACK_LANGUAGE,
    Message,
    local_date,
    send_email,
    send_outcomes,
    send_queued,
    shop_owner,
    utc,
)
from apps.shops.models import DataRequest, Shop

from .account_deletion import account_deletions, blocked_reason
from .models import User

Notice = DataRequest.Notice
Status = DataRequest.Status
PROFILE_PAGE = '/profile'

TEXTS: dict[str, dict[str, str]] = {
    'fr': {
        'greeting': 'Bonjour,',
        'requested_subject': 'Suppression de votre compte Mizan programmée',
        'requested': (
            'La suppression de votre compte Mizan est enregistrée. Elle aura lieu à '
            'partir du {due}.'
        ),
        'effects': (
            'D’ici là, rien ne change pour vous. Ensuite, vous ne pourrez plus vous '
            'connecter, et vos données zakat seront supprimées.'
        ),
        'kept': (
            'Les ventes et documents que vous avez saisis restent à la boutique, sans '
            'votre nom.'
        ),
        'how_to_cancel': 'Vous pouvez annuler jusque-là : {profile_url}',
        'not_you': (
            "Si vous n'êtes pas à l'origine de cette demande, annulez-la et changez "
            'votre mot de passe.'
        ),
        'reminder_subject': 'Votre compte Mizan sera bientôt supprimé',
        'reminder': (
            'Sauf annulation, votre compte Mizan sera supprimé définitivement à '
            'partir du {due}.'
        ),
        'cancelled_subject': 'Suppression de votre compte Mizan annulée',
        'cancelled': (
            "La suppression de votre compte Mizan est annulée. Rien n'a été supprimé."
        ),
        'deleted_subject': 'Votre compte Mizan est supprimé',
        'deleted': (
            'Comme demandé, votre compte Mizan et vos données zakat ont été '
            'supprimés. Vous ne pouvez plus vous connecter.'
        ),
        'retention': 'Les sauvegardes disparaissent au bout de 30 jours.',
        'failed_subject': "Votre compte Mizan n'a pas été supprimé",
        'failed': (
            "La suppression programmée de votre compte n'a pas eu lieu et la demande "
            "est close. Rien n'a été supprimé."
        ),
        'owner_account': (
            'La raison : vous êtes maintenant propriétaire d’une boutique. Pour '
            'supprimer votre compte, supprimez cette boutique depuis Paramètres, '
            'puis Données.'
        ),
        'staff_account': (
            "La raison : ce compte a des droits d'administration de Mizan. "
            'Écrivez-nous pour le supprimer.'
        ),
        'owner_subject': 'Un membre de votre équipe a supprimé son compte Mizan',
        'owner': (
            'Un membre de votre boutique « {shop} » a supprimé son compte Mizan. Il '
            "n'a plus accès à la boutique et ne figure plus dans votre équipe."
        ),
        'owner_kept': (
            "Les ventes et documents qu'il a saisis restent dans votre boutique, sans "
            "son nom. Vous n'avez rien à faire."
        ),
        'support': 'Une question ? Écrivez-nous à {email}.',
    },
    'en': {
        'greeting': 'Hello,',
        'requested_subject': 'Your Mizan account is scheduled for deletion',
        'requested': (
            'The deletion of your Mizan account is scheduled. It will take place from '
            '{due}.'
        ),
        'effects': (
            'Until then, nothing changes for you. After that, you will no longer be '
            'able to sign in, and your zakat data will be deleted.'
        ),
        'kept': (
            'The sales and documents you entered stay with the shop, without your name.'
        ),
        'how_to_cancel': 'You can cancel until then: {profile_url}',
        'not_you': (
            'If you did not make this request, cancel it and change your password.'
        ),
        'reminder_subject': 'Your Mizan account will soon be deleted',
        'reminder': (
            'Unless you cancel, your Mizan account will be permanently deleted from '
            '{due}.'
        ),
        'cancelled_subject': 'The deletion of your Mizan account is cancelled',
        'cancelled': (
            'The deletion of your Mizan account is cancelled. Nothing was deleted.'
        ),
        'deleted_subject': 'Your Mizan account has been deleted',
        'deleted': (
            'As requested, your Mizan account and your zakat data have been deleted. '
            'You can no longer sign in.'
        ),
        'retention': 'Backups disappear after 30 days.',
        'failed_subject': 'Your Mizan account has not been deleted',
        'failed': (
            'The scheduled deletion of your account did not take place and the '
            'request is closed. Nothing was deleted.'
        ),
        'owner_account': (
            'The reason: you now own a shop. To delete your account, delete that shop '
            'from Settings, then Data.'
        ),
        'staff_account': (
            'The reason: this account has Mizan administration rights. Write to us to '
            'delete it.'
        ),
        'owner_subject': 'A member of your team has deleted their Mizan account',
        'owner': (
            'A member of your shop “{shop}” has deleted their Mizan account. They no '
            'longer have access to the shop or appear in your team.'
        ),
        'owner_kept': (
            'The sales and documents they entered stay in your shop, without their '
            'name. You have nothing to do.'
        ),
        'support': 'Any questions? Write to us at {email}.',
    },
}
PARTS = {
    Notice.REQUESTED: ['requested', 'effects', 'kept', 'how_to_cancel', 'not_you'],
    Notice.REMINDER: ['reminder', 'kept', 'how_to_cancel'],
    Notice.CANCELLED: ['cancelled'],
    Notice.OWNER: ['owner', 'owner_kept'],
}


def send_account_notices() -> int:
    """Demande, veille, annulation, et fin au propriétaire ; renvoie le nombre
    d'e-mails partis."""
    return send_queued(account_deletions(), _queued_message)


def send_account_outcomes() -> None:
    """Fin ou refus : au membre, puis compte rendu au support."""
    send_outcomes(account_deletions(), _notify_member, account_report)


def _queued_message(request: DataRequest) -> Message | None:
    notice = Notice(request.notice_due)
    if notice == Notice.OWNER:
        owner = shop_owner(request.shop_id)
        to = owner.user if owner else None
    else:
        to = User.objects.filter(pk=request.requester_id).first()
    if to is None:
        return None
    # Devenu propriétaire ou administrateur : rien ne sera supprimé, le refus le
    # lui dira à l'échéance.
    if notice == Notice.REMINDER and blocked_reason(to) not in ('', 'no_shop'):
        return None
    shop = Shop.objects.filter(pk=request.shop_id).first()
    language = to.language if to.language in TEXTS else FALLBACK_LANGUAGE
    zone = shop.timezone if shop else Shop._meta.get_field('timezone').default
    values = {
        'due': local_date(request.due_at, zone, language),
        'shop': shop.name if shop else '',
        'profile_url': settings.FRONTEND_URL.rstrip('/') + PROFILE_PAGE,
    }
    return (to.email, *_text(language, notice, PARTS[notice], values))


def _notify_member(request: DataRequest) -> bool:
    failed = request.status == Status.FAILED
    parts = ['failed', request.error_code] if failed else ['deleted', 'kept']
    language = request.contact_language
    language = language if language in TEXTS else FALLBACK_LANGUAGE
    subject, body = _text(
        language,
        'failed' if failed else 'deleted',
        parts if failed else [*parts, 'retention'],
        {},
    )
    return send_email(request.contact_email, subject, body, request.pk)


def _text(
    language: str, subject: str, parts: list[str], values: dict[str, str]
) -> tuple[str, str]:
    texts = TEXTS[language]
    values = {**values, 'email': settings.SUPPORT_EMAIL}
    body = [texts[key].format(**values) for key in ('greeting', *parts, 'support')]
    return texts[f'{subject}_subject'], '\n\n'.join(body) + '\n'


def account_report(request: DataRequest) -> tuple[str, str]:
    """Compte rendu à reporter au registre des demandes : ids, dates, nombres."""
    failed = request.status == Status.FAILED
    outcome = 'échec définitif, compte intact' if failed else 'supprimé'
    lines = [
        'À reporter au registre des demandes RGPD (rgpd.md, §2).',
        '',
        "Type : suppression d'un compte de membre, demandée depuis « Mon profil »",
        f'Résultat : {outcome}',
        f'Compte : {request.requester_id}',
        f'Boutique : {request.shop_id}',
        f'Demande : {request.pk}, faite le {utc(request.created_at)}',
    ]
    if failed:
        lines += [
            f'Refusée le : {utc(request.finished_at)}',
            f'Code : {request.error_code}',
        ]
    elif request.deleted_at is None:
        lines += [
            f'Close le : {utc(request.finished_at)}',
            f'Code : {request.error_code} (compte supprimé avant l’échéance, avec '
            'sa boutique ou par le support)',
        ]
    else:
        lines += [
            f'Supprimé le : {utc(request.deleted_at)} (point de restauration)',
            f'Lignes : {request.row_count}',
        ]
    result = 'en échec' if failed else 'faite'
    return f'[Mizan] Suppression de compte {result}', '\n'.join(lines) + '\n'
