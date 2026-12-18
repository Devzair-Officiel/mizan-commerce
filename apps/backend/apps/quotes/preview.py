"""Aperçu d'un devis en brouillon (URS-111) : le PDF de l'envoi, sans numéro.

Le brouillon est figé en mémoire par `snapshot_draft`, comme à l'envoi
(totaux, validité, vendeur, client, présentation), puis rendu par
`build_quote_pdf` marqué « Aperçu ». Rien n'est enregistré : ni numéro
réservé, ni statut, ni instantané.
"""

from django.utils import timezone

from apps.invoices.drafts import _refresh_totals
from apps.invoices.pdf_pages import PreviewPages, pdf_pages

from .models import Quote
from .pdf import build_quote_pdf
from .services import QuoteStateError, snapshot_draft


def preview_quote_pdf(quote: Quote, language: str | None) -> bytes:
    """PDF d'aperçu d'un brouillon (`QuoteStateError` sinon) ; l'objet passé est
    modifié en mémoire et ne doit plus être enregistré."""
    if quote.status != Quote.STATUS_DRAFT:
        raise QuoteStateError()
    lines = list(quote.lines.all())
    _refresh_totals(quote, lines)
    snapshot_draft(quote, quote.shop, language, timezone.now())
    quote._prefetched_objects_cache = {'lines': lines}
    return build_quote_pdf(quote, preview=True)


def preview_quote(quote: Quote, language: str | None) -> PreviewPages:
    return pdf_pages(preview_quote_pdf(quote, language))
