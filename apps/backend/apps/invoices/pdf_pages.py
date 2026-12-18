"""Pages d'un PDF en images, pour l'aperçu d'un brouillon (facture, devis).

Le PDF reste la seule source : l'aperçu montre les pages du document que
produiraient `build_invoice_pdf` ou `build_quote_pdf`, rendues par PDFium. Les
images partent en ligne dans la réponse JSON (pas d'URL à protéger), avec le
texte de chaque page pour les lecteurs d'écran.
"""

import base64
from io import BytesIO
from typing import TypedDict

import pypdfium2 as pdfium

from apps.core.pdfium import PDFIUM_LOCK

# 144 dpi : 1191 px de large, net sur un téléphone (écran 3x) comme sur un bureau.
SCALE = 2
WEBP_QUALITY = 82
# Au-delà, le document s'arrête dans l'aperçu (le nombre total reste affiché).
MAX_PAGES = 20


class PreviewPage(TypedDict):
    image: str
    width: int
    height: int
    text: str


class PreviewPages(TypedDict):
    page_count: int
    pages: list[PreviewPage]


def _page(page: pdfium.PdfPage) -> PreviewPage:
    bitmap = page.render(scale=SCALE)
    textpage = page.get_textpage()
    try:
        image = bitmap.to_pil()
        output = BytesIO()
        image.save(output, format='WEBP', quality=WEBP_QUALITY, method=4)
        text = textpage.get_text_bounded()
    finally:
        textpage.close()
        bitmap.close()
    encoded = base64.b64encode(output.getvalue()).decode('ascii')
    return {
        'image': f'data:image/webp;base64,{encoded}',
        'width': image.width,
        'height': image.height,
        # PDFium sépare les lignes par « \r\n ».
        'text': text.replace('\r\n', '\n').strip(),
    }


def pdf_pages(content: bytes) -> PreviewPages:
    """Images WebP et texte des `MAX_PAGES` premières pages, nombre total."""
    with PDFIUM_LOCK:
        document = pdfium.PdfDocument(content)
        try:
            count = len(document)
            pages = []
            for index in range(min(count, MAX_PAGES)):
                page = document[index]
                try:
                    pages.append(_page(page))
                finally:
                    page.close()
        finally:
            document.close()
    return {'page_count': count, 'pages': pages}
