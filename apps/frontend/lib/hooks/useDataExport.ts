import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api-client';
import { qk } from '@/lib/query-keys';

export type DataExportStatus = 'pending' | 'running' | 'completed' | 'failed' | 'expired';

/** Dernière demande d'export du propriétaire connecté, jamais celle d'un autre. */
export interface DataExport {
  id: string;
  status: DataExportStatus;
  error_code: string;
  created_at: string;
  finished_at: string | null;
  /** Échéance de l'archive (48 h), une fois prête. */
  expires_at: string | null;
  size_bytes: number;
  file_count: number;
  /** Fichiers introuvables ou illisibles, absents de l'archive. */
  missing_files: number;
}

interface DataExportResponse { request: DataExport | null }

/** Délai entre deux relectures tant que l'archive se prépare. */
const POLL_MS = 5000;

export const isPreparing = (request: DataExport | null | undefined) =>
  request?.status === 'pending' || request?.status === 'running';

/** Relu toutes les 5 s pendant la préparation, puis plus du tout. */
export function useDataExport() {
  return useQuery({
    queryKey: qk.shop.dataExport,
    queryFn: async () => (await apiFetch<DataExportResponse>('/shop/data-exports/')).request,
    refetchInterval: (query) => (isPreparing(query.state.data) ? POLL_MS : false),
  });
}

/** Demande une nouvelle archive ; le mot de passe n'est gardé nulle part. */
export function useRequestDataExport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (password: string) => apiFetch<DataExportResponse>('/shop/data-exports/', {
      method: 'POST', body: JSON.stringify({ password }),
    }),
    gcTime: 0,
    onSuccess: ({ request }) => qc.setQueryData(qk.shop.dataExport, request),
    // Refus « déjà en cours » (autre onglet) : l'écran doit montrer cette demande.
    onError: () => qc.invalidateQueries({ queryKey: qk.shop.dataExport }),
  });
}

/** Lien signé de quelques minutes, créé au clic et jamais mis en cache. */
export function useDownloadDataExport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => apiFetch<{ url: string }>(`/shop/data-exports/${id}/download/`, { method: 'POST' }),
    gcTime: 0,
    // Archive expirée entre-temps : relire son état.
    onError: () => qc.invalidateQueries({ queryKey: qk.shop.dataExport }),
  });
}
