import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError, apiFetch } from '@/lib/api-client';
import { useMe } from '@/lib/hooks/useMe';
import { qk } from '@/lib/query-keys';

/** Suppression demandée et pas encore exécutée. */
export interface ShopDeletion {
  /** `scheduled` : annulable ; ensuite, la suppression a commencé. */
  status: 'scheduled' | 'running' | 'cleaning';
  created_at: string;
  due_at: string;
  /** Échue mais reportée : elle peut avoir lieu à tout moment. */
  overdue: boolean;
  /** Abonnement payant déjà arrêté : annuler ne le rétablit pas. */
  subscription_stopped: boolean;
}

export interface ShopDeletionState {
  /** Nouvelle demande possible depuis l'application ; sinon, par le support. */
  enabled: boolean;
  deletion: ShopDeletion | null;
  /** Propriétaire sans demande en cours : ce que son abonnement impose. */
  subscription: { blocked: boolean; paid_until: string | null } | null;
}

export interface ShopDeletionRequest {
  shop_name: string;
  password: string;
  /** Date de fin d'abonnement telle qu'affichée, à laquelle le propriétaire renonce. */
  waived_until: string | null;
}

/** Lu par tous les membres : le bandeau les prévient. */
export function useShopDeletion() {
  const { data: me } = useMe();
  return useQuery({
    queryKey: qk.shop.deletion,
    queryFn: () => apiFetch<ShopDeletionState>('/shop/deletion/'),
    enabled: !!me?.membership,
  });
}

/** Une suppression est en cours : paiement, changement de formule et ajout de membre suspendus. */
export function useDeletionPending(): boolean {
  return !!useShopDeletion().data?.deletion;
}

/** Programme la suppression ; le mot de passe n'est gardé nulle part. */
export function useRequestShopDeletion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ShopDeletionRequest) => apiFetch<{ deletion: ShopDeletion }>('/shop/deletion/', {
      method: 'POST', body: JSON.stringify(body),
    }),
    gcTime: 0,
    onSuccess: ({ deletion }) => {
      qc.setQueryData<ShopDeletionState>(qk.shop.deletion, (state) => ({ enabled: state?.enabled ?? true, deletion, subscription: null }));
      return qc.invalidateQueries({ queryKey: qk.subscription.all });
    },
    // Refus : l'état affiché (abonnement, demande d'un autre onglet) est peut-être périmé.
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) return qc.invalidateQueries({ queryKey: qk.shop.deletion });
    },
  });
}

/** Annule la demande ; la réponse dit si l'abonnement avait déjà été arrêté. */
export function useCancelShopDeletion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<{ subscription_stopped: boolean }>('/shop/deletion/cancel/', { method: 'POST' }),
    onSettled: () => Promise.all([
      qc.invalidateQueries({ queryKey: qk.shop.deletion }),
      qc.invalidateQueries({ queryKey: qk.subscription.all }),
    ]),
  });
}
