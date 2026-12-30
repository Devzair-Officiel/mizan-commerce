"""E-mails au propriétaire tant que la boutique existe : demande enregistrée,
rappel de la veille, annulation.

Envoi : `deletion_mail`. L'adresse est relue à l'envoi, celle du propriétaire du
moment.
"""

from __future__ import annotations

from datetime import datetime

from django.conf import settings

from apps.subscriptions.models import Subscription

from .deletion_mail import (
    FALLBACK_LANGUAGE,
    Message,
    local_date,
    send_queued,
    shop_owner,
)
from .models import DataRequest, ShopMember
from .shop_deletion import deletions

Notice = DataRequest.Notice
DATA_PAGE = '/settings/data'
SUBSCRIPTION_PAGE = '/settings/subscription'

TEXTS: dict[str, dict[str, str]] = {
    'fr': {
        'greeting': 'Bonjour,',
        'requested_subject': 'Suppression de votre boutique Mizan programmée',
        'requested': (
            'La suppression de votre boutique « {shop} » est enregistrée. Elle aura '
            'lieu à partir du {due}.'
        ),
        'requested_effects': (
            'Votre boutique fonctionne normalement d’ici là. Seuls le paiement et la '
            "modification d'un abonnement, et l'ajout de membres, sont suspendus."
        ),
        'waived': (
            'Comme vous l’avez accepté, le temps d’abonnement payé après la '
            'suppression (jusqu’au {paid_until}) est perdu, sans remboursement.'
        ),
        'reminder_subject': 'Votre boutique Mizan sera bientôt supprimée',
        'reminder': (
            'Sauf annulation, votre boutique « {shop} » et ses données seront '
            'supprimées définitivement à partir du {due}.'
        ),
        'export': 'Pour en garder une copie, téléchargez vos données : {data_url}',
        'how_to_cancel': 'Vous pouvez annuler jusque-là : {data_url}',
        'not_you': (
            "Si vous n'êtes pas à l'origine de cette demande, annulez-la et changez "
            'votre mot de passe.'
        ),
        'cancelled_subject': 'Suppression de votre boutique Mizan annulée',
        'cancelled': (
            'La suppression de votre boutique « {shop} » est annulée. Aucune donnée '
            "n'a été supprimée."
        ),
        'cancelled_ending': (
            'Votre abonnement reste résilié : il prendra fin le {paid_until}. Pour le '
            'garder, reprenez-le avant cette date : {subscription_url}'
        ),
        'cancelled_stopped': (
            'Votre abonnement payant, lui, avait déjà été arrêté le {stopped} pour '
            'préparer la suppression : plus rien ne sera prélevé et votre boutique '
            'est passée à la formule Découverte. Annuler la suppression ne le '
            'rétablit pas.'
        ),
        'cancelled_restore': (
            'Pour reprendre une formule payante : {subscription_url}. Avant de payer '
            'de nouveau, écrivez-nous au sujet du temps déjà payé, qui allait '
            'jusqu’au {waived_until}.'
        ),
        'support': 'Une question ? Écrivez-nous à {email}.',
    },
    'en': {
        'greeting': 'Hello,',
        'requested_subject': 'Your Mizan shop is scheduled for deletion',
        'requested': (
            'The deletion of your shop “{shop}” is scheduled. It will take place from '
            '{due}.'
        ),
        'requested_effects': (
            'Your shop works normally until then. Only paying for or changing a '
            'subscription, and adding members, are suspended.'
        ),
        'waived': (
            'As you agreed, the subscription time paid for beyond the deletion (until '
            '{paid_until}) is lost, without a refund.'
        ),
        'reminder_subject': 'Your Mizan shop will soon be deleted',
        'reminder': (
            'Unless you cancel, your shop “{shop}” and its data will be permanently '
            'deleted from {due}.'
        ),
        'export': 'To keep a copy, download your data: {data_url}',
        'how_to_cancel': 'You can cancel until then: {data_url}',
        'not_you': (
            'If you did not make this request, cancel it and change your password.'
        ),
        'cancelled_subject': 'The deletion of your Mizan shop is cancelled',
        'cancelled': (
            'The deletion of your shop “{shop}” is cancelled. No data was deleted.'
        ),
        'cancelled_ending': (
            'Your subscription is still cancelled: it will end on {paid_until}. To '
            'keep it, resume it before that date: {subscription_url}'
        ),
        'cancelled_stopped': (
            'Your paid subscription, however, had already been stopped on {stopped} to '
            'prepare the deletion: you will not be charged again and your shop is now '
            'on the Discovery plan. Cancelling the deletion does not restore it.'
        ),
        'cancelled_restore': (
            'To go back to a paid plan: {subscription_url}. Before paying again, write '
            'to us about the time you had already paid for, which ran until '
            '{waived_until}.'
        ),
        'support': 'Any questions? Write to us at {email}.',
    },
}


def send_owner_notices() -> int:
    """Messages en attente ; renvoie le nombre d'e-mails partis."""
    return send_queued(deletions(), _owner_message)


def _owner_message(request: DataRequest) -> Message | None:
    owner = shop_owner(request.shop_id)
    return (owner.user.email, *_message(request, owner)) if owner else None


def _message(request: DataRequest, owner: ShopMember) -> tuple[str, str]:
    language = owner.user.language
    language = language if language in TEXTS else FALLBACK_LANGUAGE
    texts, notice = TEXTS[language], request.notice_due
    subscription = Subscription.objects.filter(shop_id=request.shop_id).first()
    ending = _ends_at(subscription)
    parts = {
        Notice.REQUESTED: _requested_parts(request),
        Notice.REMINDER: ['reminder', 'how_to_cancel', 'export'],
        Notice.CANCELLED: _cancelled_parts(request, ending),
    }[Notice(notice)]
    base = settings.FRONTEND_URL.rstrip('/')
    zone = owner.shop.timezone
    values = {
        'shop': owner.shop.name,
        'due': local_date(request.due_at, zone, language),
        'paid_until': local_date(
            ending if notice == Notice.CANCELLED else request.waived_until,
            zone,
            language,
        ),
        'waived_until': local_date(request.waived_until, zone, language),
        'stopped': local_date(request.subscription_stopped_at, zone, language),
        'data_url': base + DATA_PAGE,
        'subscription_url': base + SUBSCRIPTION_PAGE,
        'email': settings.SUPPORT_EMAIL,
    }
    body = [texts[key].format(**values) for key in ('greeting', *parts, 'support')]
    return texts[f'{notice}_subject'], '\n\n'.join(body) + '\n'


def _requested_parts(request: DataRequest) -> list[str]:
    waived = ['waived'] if request.waived_until else []
    return ['requested', *waived, 'requested_effects', 'how_to_cancel', 'not_you']


def _cancelled_parts(request: DataRequest, ending: datetime | None) -> list[str]:
    if request.subscription_stopped_at is None:
        return ['cancelled', *(['cancelled_ending'] if ending else [])]
    restore = ['cancelled_restore'] if request.waived_until else []
    return ['cancelled', 'cancelled_stopped', *restore]


def _ends_at(subscription: Subscription | None) -> datetime | None:
    """Fin d'un abonnement résilié mais encore en cours."""
    if (
        subscription is None
        or not subscription.stripe_subscription_id
        or not subscription.cancel_at_period_end
        or subscription.status == Subscription.STATUS_CANCELLED
    ):
        return None
    return subscription.current_period_end
