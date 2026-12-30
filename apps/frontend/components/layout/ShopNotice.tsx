'use client';

import { BillingBanner } from '@/components/layout/BillingBanner';
import { ShopDeletionBanner } from '@/components/layout/ShopDeletionBanner';
import { useShopDeletion } from '@/lib/hooks/useShopDeletion';

/** Un seul bandeau en tête des pages : la suppression programmée passe avant l'abonnement. */
export function ShopNotice() {
  const { data, isPending } = useShopDeletion();
  return (
    <>
      <ShopDeletionBanner deletion={data?.deletion ?? null} />
      {!isPending && !data?.deletion && <BillingBanner />}
    </>
  );
}
