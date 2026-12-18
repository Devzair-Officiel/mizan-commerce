import { useQuery } from '@tanstack/react-query';
import { apiFetchFile } from '@/lib/api-client';
import { DRAFT_KINDS, type DraftKind } from './useDocumentDrafts';

/**
 * PDF d'une facture émise ou d'un devis envoyé, lu dès l'ouverture de l'écran : le partage doit
 * partir d'un fichier déjà prêt (après un `await`, le navigateur mobile refuse la feuille de partage).
 * Le document émis ne change plus : le fichier n'est relu que sur demande.
 */
export function useDocumentPdf(kind: DraftKind, id: string) {
  const { api, keys } = DRAFT_KINDS[kind];
  return useQuery({
    queryKey: keys.pdf(id),
    queryFn: () => apiFetchFile(`${api}/${id}/pdf/`, `${kind}-${id}.pdf`),
    staleTime: Infinity,
    gcTime: 5 * 60_000,
    retry: 1,
  });
}
