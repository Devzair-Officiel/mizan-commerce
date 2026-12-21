/**
 * Boutons de l'écran « Facture émise » / « Devis envoyé » (lot 11b) : E-mail, WhatsApp, Partager le PDF
 * (téléphone seulement, si le navigateur partage des fichiers), puis Télécharger et Copier le lien.
 */

/** Boutons visibles, dans l'ordre du DOM (`data-issued-copy-link` → `copy-link`) ; `ok` si l'ordre est le bon. */
export async function issuedActions(page) {
  const order = await page.locator('[data-issued-actions]').filter({ visible: true }).first().evaluate(el => [...el.querySelectorAll('*')]
    .map(node => Object.keys(node.dataset).find(k => k.startsWith('issued')))
    .filter(Boolean).map(k => k.slice('issued'.length).replace(/[A-Z]/g, c => `-${c.toLowerCase()}`).slice(1)));
  const share = order.includes('share') && page.viewportSize().width < 1024 ? ['share'] : [];
  return { order, ok: order.join() === ['email', 'whatsapp', ...share, 'download', 'copy-link'].join() };
}
