const UUID = '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}';
/** Pages où ramènent les réglages de facture : listes, nouveau document, éditeur et aperçu d'un brouillon. */
const RETURN_PATH = new RegExp(`^/(invoices|quotes)(/new|/${UUID}/(edit|preview))?$`);

/**
 * Chemin de retour lu dans l'URL (`?return=`) : seulement une page interne de cette liste, jamais
 * une autre adresse (`//hôte`, `/\hôte`, `https:`, paramètres) ; sinon `null`.
 */
export function safeReturnPath(value: string | null | undefined): string | null {
  return value && RETURN_PATH.test(value) ? value : null;
}

/** Réglages de facture (« Personnaliser »), avec le retour vers `returnTo`. */
export function customizeHref(returnTo: string): string {
  const path = safeReturnPath(returnTo);
  return path ? `/settings/invoices?return=${encodeURIComponent(path)}` : '/settings/invoices';
}

/** Ce vers quoi ramène un chemin de retour valide : un document (facture, devis) ou sa liste. */
export function returnTarget(path: string): 'invoice' | 'quote' | 'invoices' | 'quotes' {
  const quotes = path.startsWith('/quotes');
  if (path === '/invoices' || path === '/quotes') return quotes ? 'quotes' : 'invoices';
  return quotes ? 'quote' : 'invoice';
}
