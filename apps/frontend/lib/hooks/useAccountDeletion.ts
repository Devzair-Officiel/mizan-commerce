import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError, apiFetch } from '@/lib/api-client';
import { qk } from '@/lib/query-keys';

/** Suppression de son propre compte, demandée et pas encore exécutée. */
export interface AccountDeletion {
  /** `scheduled` : annulable ; ensuite, la suppression a commencé. */
  status: 'scheduled' | 'running' | 'cleaning';
  created_at: string;
  due_at: string;
  /** Échue mais reportée : elle peut avoir lieu à tout moment. */
  overdue: boolean;
}

export interface AccountDeletionState {
  /** Nouvelle demande possible depuis l'application ; sinon, par le support. */
  enabled: boolean;
  /** Compte que cet écran ne supprime pas, et pourquoi. */
  blocked: 'owner_account' | 'staff_account' | 'no_shop' | null;
  deletion: AccountDeletion | null;
}

/** Toujours le compte connecté. Ouvert aussi à un membre suspendu ou retiré de l'équipe. */
export function useAccountDeletion() {
  return useQuery({
    queryKey: qk.me.deletion,
    queryFn: () => apiFetch<AccountDeletionState>('/auth/me/deletion/'),
    // Comme `useMe` : rien ne reste en cache pour un autre compte.
    gcTime: 0,
  });
}

/** Programme la suppression ; le mot de passe n'est gardé nulle part. */
export function useRequestAccountDeletion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (password: string) => apiFetch<{ deletion: AccountDeletion }>('/auth/me/deletion/', {
      method: 'POST', body: JSON.stringify({ password }),
    }),
    gcTime: 0,
    onSuccess: ({ deletion }) => qc.setQueryData<AccountDeletionState>(qk.me.deletion, (state) => ({
      enabled: state?.enabled ?? true, blocked: null, deletion,
    })),
    // Refus : l'état affiché (rôle, demande d'un autre onglet) est peut-être périmé.
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) return qc.invalidateQueries({ queryKey: qk.me.deletion });
    },
  });
}

export function useCancelAccountDeletion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<{ deletion: null }>('/auth/me/deletion/cancel/', { method: 'POST' }),
    onSettled: () => qc.invalidateQueries({ queryKey: qk.me.deletion }),
  });
}
