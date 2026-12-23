'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/dialog';
import { SectionCard } from '@/components/ui/SectionCard';
import { useFormat } from '@/lib/hooks/useFormat';
import { useWithdrawZakatConsent, useZakatCalculations, useZakatConsent } from '@/lib/hooks/useZakat';
import { notify } from '@/lib/notify';

/** Date de l'accord et retrait : profil, calculs, suivi et journal zakat effacés ; l'écran d'accord revient. */
export function SettingsConsentCard() {
  const t = useTranslations('zakat');
  const f = useFormat();
  const consent = useZakatConsent();
  const list = useZakatCalculations();
  const withdraw = useWithdrawZakatConsent();
  const [open, setOpen] = useState(false);
  const since = consent.data?.consented_at;

  async function confirm() {
    try {
      await withdraw.mutateAsync();
    } catch {
      throw new Error(t('settings.withdraw_error'));
    }
    notify.success(t('settings.withdraw_done'));
  }

  return (
    <SectionCard title={t('settings.consent_title')}
      description={since ? t('settings.consent_since', { date: f.date(since, { day: 'numeric', month: 'long', year: 'numeric' }) }) : undefined}>
      <div className="p-5">
        <Button type="button" variant="destructive" onClick={() => setOpen(true)} className="h-11 rounded-full px-5" data-zakat-withdraw>
          {t('settings.withdraw')}
        </Button>
      </div>
      <ConfirmDialog open={open} onOpenChange={setOpen} variant="destructive"
        title={t('settings.withdraw_title')} description={t('settings.withdraw_body', { count: list.data?.count ?? 0 })}
        confirmLabel={t('settings.withdraw_confirm')} cancelLabel={t('common.cancel')} onConfirm={confirm} />
    </SectionCard>
  );
}
