"""Textes de l'e-mail d'une facture ou d'un devis, dans la langue du document.

Le PDF n'existe qu'en français et en anglais (`presentation['language']`) :
l'e-mail suit. Texte brut seulement. L'objet et le message sont proposés au
commerçant, qui peut les modifier ; le pied est ajouté à l'envoi, non
modifiable. Aucune phrase n'affirme une conformité.

Variables : {number}, {shop}, {client}, {total}, {date}, {support}.
"""

from __future__ import annotations

TEXTS: dict[str, dict[str, str]] = {
    'fr': {
        'subject.invoice': 'Facture {number} — {shop}',
        'subject.quote': 'Devis {number} — {shop}',
        'greeting': 'Bonjour {client},',
        'greeting.anonymous': 'Bonjour,',
        'body.invoice': (
            "Veuillez trouver ci-joint la facture {number} d'un montant de {total}"
        ),
        'body.quote': (
            "Veuillez trouver ci-joint le devis {number} d'un montant de {total}"
        ),
        'due.invoice': ', à régler avant le {date}',
        'due.quote': ", valable jusqu'au {date}",
        'closing': 'Cordialement,',
        'footer': 'Envoyé via Mizan pour {shop}. Signaler un abus : {support}',
    },
    'en': {
        'subject.invoice': 'Invoice {number} — {shop}',
        'subject.quote': 'Quote {number} — {shop}',
        'greeting': 'Hello {client},',
        'greeting.anonymous': 'Hello,',
        'body.invoice': 'Please find attached invoice {number} for {total}',
        'body.quote': 'Please find attached quote {number} for {total}',
        'due.invoice': ', due by {date}',
        'due.quote': ', valid until {date}',
        'closing': 'Kind regards,',
        'footer': 'Sent via Mizan for {shop}. Report abuse: {support}',
    },
}


def text(language: str, key: str, **values: str) -> str:
    return TEXTS[language][key].format(**values)
