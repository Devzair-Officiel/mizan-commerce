'use client';

import type { ReactNode } from 'react';
import { useTranslations } from 'next-intl';
import { TopBar } from '@/components/layout/TopBar';
import { Button } from '@/components/ui/button';
import { SectionsSkeleton } from '@/components/ui/SectionsSkeleton';
import { useZakatConsent } from '@/lib/hooks/useZakat';
import { ZakatConsentForm } from './ZakatConsentForm';

/** Rien de la zakat ne se lit ni ne s'écrit sans accord (RGPD art. 9.2.a) : l'écran d'accord remplace chaque page. */
export function ZakatConsentGate({ children }: { children: ReactNode }) {
  const t = useTranslations('zakat');
  const consent = useZakatConsent();
  if (consent.data?.consented_at) return <>{children}</>;

  return (
    <div className="mx-auto w-full max-w-280">
      <TopBar title={t('home.title')} hideSearch />
      <div className="px-4 pt-2 pb-8 lg:pt-0">
        {consent.isError ? (
          <div role="alert" className="flex flex-col items-start gap-3 rounded-2xl border border-border bg-card p-5 text-sm">
            <p>{t('home.load_error')}</p>
            <Button type="button" variant="outline" onClick={() => void consent.refetch()} className="h-11 rounded-full px-5">{t('common.retry')}</Button>
          </div>
        ) : consent.data ? (
          <ZakatConsentForm pending={consent.data.pending} />
        ) : (
          <SectionsSkeleton sections={[4]} className="max-w-2xl" />
        )}
      </div>
    </div>
  );
}
