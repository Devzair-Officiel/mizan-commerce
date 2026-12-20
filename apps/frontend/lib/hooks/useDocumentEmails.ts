import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch, ApiError } from '@/lib/api-client';
import type { DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { qk } from '@/lib/query-keys';

/** `sent` = remis au serveur d'envoi : ni reçu ni lu. */
export type DocumentEmailStatus = 'queued' | 'sending' | 'sent' | 'failed';

export interface DocumentEmail {
  id: string;
  document_kind: DraftKind;
  document_id: string;
  document_number: string;
  to: string;
  reply_to: string;
  copy_to_self: boolean;
  subject: string;
  status: DocumentEmailStatus;
  attempts: number;
  /** `interrupted` : envoi resté en cours trop longtemps, le message a pu partir. */
  error_code: string;
  created_at: string;
  sent_at: string | null;
}

export interface QuotaWindow { limit: number; used: number; resets_at: string }

/** Valeurs proposées par le serveur (langue du document) et quotas de la boutique. */
export interface DocumentEmailPrepare {
  to: string;
  reply_to: string;
  subject: string;
  message: string;
  language: 'fr' | 'en';
  footer: string;
  quota: { daily: QuotaWindow; monthly: QuotaWindow };
}

export interface DocumentEmailInput { to: string; reply_to: string; subject: string; message: string; copy_to_self: boolean }

/** Délai entre deux relectures de l'historique tant qu'un envoi est en file ou en cours. */
const POLL_MS = 5000;

const ref = (kind: DraftKind, id: string) => `document_kind=${kind}&document_id=${encodeURIComponent(id)}`;

/** Refus du serveur : `code` métier (quota, `not_issued`…), `resets_at` d'un quota, erreurs de champ (400). */
export function emailError(err: unknown) {
  const data = err instanceof ApiError && typeof err.data === 'object' && err.data !== null ? err.data as Record<string, unknown> : {};
  return {
    status: err instanceof ApiError ? err.status : 0,
    code: typeof data.code === 'string' ? data.code : null,
    limit: typeof data.limit === 'number' ? data.limit : null,
    resetsAt: typeof data.resets_at === 'string' ? data.resets_at : null,
    fields: Object.keys(data).filter((key) => Array.isArray(data[key])),
  };
}

/** Relu à chaque ouverture de la feuille : les quotas changent à chaque envoi. */
export function useDocumentEmailPrepare(kind: DraftKind, id: string) {
  return useQuery({
    queryKey: qk.documentEmails.prepare(kind, id),
    queryFn: () => apiFetch<DocumentEmailPrepare>(`/document-emails/prepare/?${ref(kind, id)}`),
    staleTime: 0,
    refetchOnWindowFocus: false,
    retry: false,
  });
}

/** Historique (50 derniers) : relu toutes les 5 s tant qu'un envoi est en file ou en cours, puis plus du tout. */
export function useDocumentEmails(kind: DraftKind, id: string, enabled = true) {
  return useQuery({
    queryKey: qk.documentEmails.history(kind, id),
    queryFn: () => apiFetch<DocumentEmail[]>(`/document-emails/?${ref(kind, id)}`),
    enabled,
    refetchInterval: (query) => query.state.data?.some((e) => e.status === 'queued' || e.status === 'sending') ? POLL_MS : false,
  });
}

/** Mise en file d'un envoi ; la clé d'idempotence vient de la feuille (une par ouverture). */
export function useSendDocumentEmail(kind: DraftKind, id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ input, key }: { input: DocumentEmailInput; key: string }) => apiFetch<DocumentEmail>('/document-emails/', {
      method: 'POST', headers: { 'Idempotency-Key': key }, body: JSON.stringify({ document_kind: kind, document_id: id, ...input }),
    }),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: qk.documentEmails.history(kind, id) });
      qc.invalidateQueries({ queryKey: qk.documentEmails.prepare(kind, id) });
    },
  });
}
