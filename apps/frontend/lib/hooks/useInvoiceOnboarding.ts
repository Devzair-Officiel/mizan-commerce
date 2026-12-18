import { useQuery } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api-client';
import { qk } from '@/lib/query-keys';

/**
 * Carte de première facture : une facture déjà émise, les informations du vendeur que la
 * vérification avant émission signalerait (codes de `compliance.py`), logo et couleur disponibles.
 */
export interface InvoiceOnboarding {
  has_issued: boolean;
  missing: string[];
  branding: boolean;
}

export function useInvoiceOnboarding() {
  return useQuery({
    queryKey: qk.invoices.onboarding,
    queryFn: () => apiFetch<InvoiceOnboarding>('/invoices/onboarding/'),
  });
}
