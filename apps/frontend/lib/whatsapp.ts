/**
 * Ouvre WhatsApp avec `text` prérempli, vers `phone` (format international, chiffres seuls retenus)
 * s'il est connu ; sans numéro, WhatsApp demande le contact. À appeler dans le gestionnaire de clic :
 * après un await, le navigateur mobile bloque la fenêtre.
 */
export function openWhatsApp(phone: string | null | undefined, text: string): void {
  const digits = (phone ?? '').replace(/\D/g, '');
  window.open(`https://wa.me/${digits}?text=${encodeURIComponent(text)}`, '_blank', 'noopener,noreferrer');
}
