"""E-mail « export prêt » ou « export échoué » au propriétaire qui l'a demandé.

Ni lien de téléchargement (il se crée au clic, une fois connecté), ni nom de
boutique, ni donnée exportée. Français et anglais ; toute autre langue reçoit
l'anglais, comme les messages de facturation.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.core.mail import EmailMessage, get_connection

from apps.accounts.models import User

from .models import DataRequest

logger = logging.getLogger(__name__)

FALLBACK_LANGUAGE = 'en'
DATA_PATH = '/settings/data'
SMTP_TIMEOUT = 30

TEXTS: dict[str, dict[str, str]] = {
    'fr': {
        'greeting': 'Bonjour,',
        'ready_subject': 'Votre export de données est prêt',
        'ready': (
            "L'archive de vos données Mizan est prête. Connectez-vous pour la "
            'télécharger :\n{url}\n\n'
            'Elle est disponible pendant 48 heures, puis supprimée.'
        ),
        'missing_one': (
            "1 fichier n'a pas pu être ajouté à l'archive (photo ou document)."
        ),
        'missing_other': (
            "{count} fichiers n'ont pas pu être ajoutés à l'archive "
            '(photos ou documents).'
        ),
        'failed_subject': "Votre export de données n'a pas abouti",
        'failed': (
            "L'archive de vos données Mizan n'a pas pu être préparée. Vos données "
            'ne sont pas touchées. Vous pouvez refaire la demande :\n{url}'
        ),
        'not_you': (
            "Vous n'avez pas demandé cet export ? Changez votre mot de passe et "
            'écrivez-nous à {email}.'
        ),
        'support': 'Si le problème persiste, écrivez-nous à {email}.',
    },
    'en': {
        'greeting': 'Hello,',
        'ready_subject': 'Your data export is ready',
        'ready': (
            'The archive of your Mizan data is ready. Sign in to download it:\n'
            '{url}\n\n'
            'It is available for 48 hours, then deleted.'
        ),
        'missing_one': (
            '1 file could not be added to the archive (photo or document).'
        ),
        'missing_other': (
            '{count} files could not be added to the archive (photos or documents).'
        ),
        'failed_subject': 'Your data export failed',
        'failed': (
            'The archive of your Mizan data could not be prepared. Your data is '
            'not affected. You can request it again:\n{url}'
        ),
        'not_you': (
            'Did you not request this export? Change your password and write to us '
            'at {email}.'
        ),
        'support': 'If the problem continues, write to us at {email}.',
    },
}


def export_notice(request: DataRequest, language: str) -> tuple[str, str]:
    """Objet et corps du message, selon l'issue de la demande."""
    texts = TEXTS.get(language, TEXTS[FALLBACK_LANGUAGE])
    url = settings.FRONTEND_URL.rstrip('/') + DATA_PATH
    ready = request.status == DataRequest.Status.COMPLETED
    parts = [texts['greeting'], texts['ready' if ready else 'failed'].format(url=url)]
    if ready and request.missing_files:
        key = 'missing_one' if request.missing_files == 1 else 'missing_other'
        parts.append(texts[key].format(count=request.missing_files))
    parts.append(
        texts['not_you' if ready else 'support'].format(email=settings.SUPPORT_EMAIL)
    )
    subject = texts['ready_subject' if ready else 'failed_subject']
    return subject, '\n\n'.join(parts) + '\n'


def send_export_notice(request: DataRequest, owner: User) -> bool:
    """Un échec d'envoi est journalisé (ni adresse ni contenu) sans changer la
    demande : l'écran affiche le même résultat."""
    subject, body = export_notice(request, owner.language)
    try:
        EmailMessage(
            subject=subject,
            body=body,
            to=[owner.email],
            connection=get_connection(timeout=SMTP_TIMEOUT),
        ).send()
    except Exception as exc:
        logger.warning(
            'Export %s : e-mail non envoyé (%s)', request.pk, type(exc).__name__
        )  # noqa: E501
        return False
    return True
