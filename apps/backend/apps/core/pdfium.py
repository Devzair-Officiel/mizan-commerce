"""Verrou unique de PDFium (`pypdfium2`), qui n'est pas thread-safe.

Tout accès à PDFium dans un processus passe par `PDFIUM_LOCK` : contrôle des
factures fournisseurs envoyées (`ocr.pdf`), aperçu des brouillons
(`invoices.pdf_pages`).
"""

import threading

PDFIUM_LOCK = threading.Lock()
