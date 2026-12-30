'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { TopBar } from '@/components/layout/TopBar';
import { DataExportCard } from '@/components/settings/data/DataExportCard';
import { ShopDeletionCard } from '@/components/settings/data/ShopDeletionCard';
import { useBackOr } from '@/lib/hooks/useBackOr';
import { useMe } from '@/lib/hooks/useMe';

/** Droits RGPD du propriétaire. Un administrateur arrivé par l'adresse n'appelle pas l'API. */
export default function DataSettingsPage() {
  const t = useTranslations('settings.data');
  const tNav = useTranslations('layout.nav');
  const back = useBackOr('/settings');
  const { data: me } = useMe();
  const [exporting, setExporting] = useState(false);
  const isOwner = me?.membership?.role === 'owner';

  return (
    <div className="mx-auto w-full max-w-280">
      <TopBar title={t('title')} subtitle={t('subtitle')} back backLabel={tNav('settings')} onBack={back} hideSearch />
      <div className="px-4 pb-8 lg:px-0">
        {isOwner ? (
          <div className="flex flex-col gap-4">
            <DataExportCard open={exporting} onOpenChange={setExporting} />
            <ShopDeletionCard onExport={() => setExporting(true)} />
          </div>
        ) : me && (
          <p className="py-12 text-center text-sm text-muted-foreground">{t('owner_only')}</p>
        )}
      </div>
    </div>
  );
}
