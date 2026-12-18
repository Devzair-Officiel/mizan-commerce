"""Aperçu d'une facture en brouillon (URS-110) : le PDF de l'émission, sans numéro.

Le brouillon est figé en mémoire par `snapshot_draft`, comme à l'émission
(totaux, vendeur, client, présentation, logo et couleur selon
`invoice_branding`), puis rendu par `build_invoice_pdf` marqué « Aperçu ».
Rien n'est enregistré : ni numéro réservé, ni statut, ni instantané.
"""

from django.utils import timezone

from .drafts import NotDraftError, _refresh_totals, snapshot_draft
from .models import Invoice
from .pdf import build_invoice_pdf
from .pdf_pages import PreviewPages, pdf_pages


def preview_invoice_pdf(invoice: Invoice, language: str | None) -> bytes:
    """PDF d'aperçu d'un brouillon (`NotDraftError` sinon) ; l'objet passé est
    modifié en mémoire et ne doit plus être enregistré."""
    if invoice.status != Invoice.STATUS_DRAFT:
        raise NotDraftError()
    lines = list(invoice.lines.all())
    _refresh_totals(invoice, lines)
    snapshot_draft(invoice, invoice.shop, language, timezone.now())
    invoice._prefetched_objects_cache = {'lines': lines}
    return build_invoice_pdf(invoice, preview=True)


def preview_invoice(invoice: Invoice, language: str | None) -> PreviewPages:
    return pdf_pages(preview_invoice_pdf(invoice, language))
