import { useTranslations } from 'next-intl';

/**
 * Nom à afficher d'un client porté par une commande, un devis ou une créance : « Client supprimé »
 * traduit s'il a été effacé (RGPD), sinon son nom ; `null` sans client.
 */
export function useCustomerName() {
  const t = useTranslations('customers');
  return (name: string | null | undefined, erased?: boolean): string | null =>
    erased ? t('erased_name') : name ?? null;
}
