/** Partage et enregistrement d'un fichier produit par le serveur (PDF) : exports, factures et devis. */

/** Partage de fichiers (Web Share niveau 2) : mobiles surtout ; ailleurs, téléchargement. */
export function canShareFiles(): boolean {
  const probe = new File([''], 'probe.pdf', { type: 'application/pdf' });
  return typeof navigator.canShare === 'function' && navigator.canShare({ files: [probe] });
}

export function saveFile(href: string, name = ''): void {
  const link = document.createElement('a');
  link.href = href;
  link.download = name;
  link.click();
}

export function saveBlob(file: File): void {
  const url = URL.createObjectURL(file);
  saveFile(url, file.name);
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

/** Feuille de partage fermée par l'utilisateur : ni erreur ni téléchargement de secours. */
export const isAbort = (error: unknown): boolean => error instanceof DOMException && error.name === 'AbortError';
