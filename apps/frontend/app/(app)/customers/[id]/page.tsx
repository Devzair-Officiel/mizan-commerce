'use client';

import { useParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { DetailPageSkeleton } from '@/components/detail/DetailPageSkeleton';
import { TopBar } from '@/components/layout/TopBar';
import { CustomerDetailView } from '@/components/customers/detail/CustomerDetailView';
import { ApiError } from '@/lib/api-client';
import { useCustomer } from '@/lib/hooks/useCustomers';

export default function CustomerDetailPage() {
  const t = useTranslations('customers.detail');
  const { id } = useParams<{ id: string }>();
  const { data: customer, isLoading, error } = useCustomer(id);

  // Client effacé entre-temps : la fiche gardée en cache ne s'affiche plus.
  const gone = error instanceof ApiError && error.status === 404;

  if (isLoading) return <DetailPageSkeleton title={t('topbar_short')} left={[4, 4]} right={[3, 3]} />;
  if (!customer || gone) return <><TopBar title={t('topbar_short')} back hideSearch /><p className="p-4 text-sm text-destructive">{t('not_found')}</p></>;
  // `key` : l'état de la fiche (fenêtres, rappel du jour) repart à zéro d'un client à l'autre.
  return <CustomerDetailView key={customer.id} customer={customer} />;
}
