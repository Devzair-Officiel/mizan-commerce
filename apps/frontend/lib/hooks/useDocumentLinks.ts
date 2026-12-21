import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch, ApiError } from '@/lib/api-client';
import type { DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { qk } from '@/lib/query-keys';

/** Lien créé : l'adresse (jeton compris) n'est rendue qu'ici, une fois. `phone` : E.164, vide s'il est inconnu. */
export interface DocumentLink {
  url: string;
  expires_at: string;
  /** Texte proposé pour WhatsApp, dans la langue du document, lien compris. */
  message: string;
  phone: string;
}

/** Refus traduits un par un ; `other` pour le reste (réseau, 5xx, 404). */
export type DocumentLinkErrorCode = 'not_issued' | 'share_link_limit' | 'throttled' | 'forbidden' | 'other';

const ref = (kind: DraftKind, id: string) => `document_kind=${kind}&document_id=${encodeURIComponent(id)}`;

export function documentLinkError(err: unknown): DocumentLinkErrorCode {
  if (!(err instanceof ApiError)) return 'other';
  const data = typeof err.data === 'object' && err.data !== null ? err.data as Record<string, unknown> : {};
  if (data.code === 'not_issued' || data.code === 'share_link_limit') return data.code;
  if (err.status === 429) return 'throttled';
  return err.status === 403 ? 'forbidden' : 'other';
}

/** Nombre de liens encore valides : le menu ne propose de les désactiver que s'il y en a. */
export function useDocumentLinkCount(kind: DraftKind, id: string, enabled = true) {
  return useQuery({
    queryKey: qk.documentLinks.count(kind, id),
    queryFn: () => apiFetch<{ active_count: number }>(`/document-links/?${ref(kind, id)}`),
    enabled,
    select: (data) => data.active_count,
  });
}

/** Nouveau lien de 90 jours à chaque geste : un jeton émis ne se relit pas. */
export function useCreateDocumentLink(kind: DraftKind, id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<DocumentLink>('/document-links/', {
      method: 'POST', body: JSON.stringify({ document_kind: kind, document_id: id }),
    }),
    onSettled: () => qc.invalidateQueries({ queryKey: qk.documentLinks.count(kind, id) }),
  });
}

/** Désactive tous les liens actifs du document ; renvoie leur nombre. */
export function useRevokeDocumentLinks(kind: DraftKind, id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<{ revoked: number }>('/document-links/revoke/', {
      method: 'POST', body: JSON.stringify({ document_kind: kind, document_id: id }),
    }),
    onSettled: () => qc.invalidateQueries({ queryKey: qk.documentLinks.count(kind, id) }),
  });
}
