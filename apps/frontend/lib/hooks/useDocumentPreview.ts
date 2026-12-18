import { useQuery } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api-client';
import { DRAFT_KINDS, type DraftKind } from './useDocumentDrafts';

/** Page du PDF rendue en image (data URI WebP), avec son texte pour les lecteurs d'écran. */
export interface PreviewPage {
  image: string;
  width: number;
  height: number;
  text: string;
}

/** Pages d'aperçu ; `page_count` peut dépasser `pages` (20 pages affichées au plus). */
export interface DocumentPreview {
  page_count: number;
  pages: PreviewPage[];
}

/**
 * Aperçu d'un brouillon : le PDF d'émission (facture) ou d'envoi (devis), sans numéro, rendu par le
 * serveur. Relu à chaque ouverture (réglages ou brouillon changés entre-temps), jamais gardé en
 * mémoire après : les images pèsent une centaine de Ko par page.
 */
export function useDocumentPreview(kind: DraftKind, id: string) {
  const { api, keys } = DRAFT_KINDS[kind];
  return useQuery({
    queryKey: keys.preview(id),
    queryFn: () => apiFetch<DocumentPreview>(`${api}/${id}/preview/`),
    staleTime: 0,
    gcTime: 0,
    retry: false,
  });
}
