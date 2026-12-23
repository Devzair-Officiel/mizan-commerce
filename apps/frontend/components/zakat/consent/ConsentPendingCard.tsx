'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/dialog';
import { useWithdrawZakatConsent } from '@/lib/hooks/useZakat';
import { notify } from '@/lib/notify';

/** Données d'avant l'écran d'accord : bloquées jusqu'à l'accord (formulaire en dessous) ou l'effacement. */
export function ConsentPendingCard() {
  const t = useTranslations('zakat');
  const erase = useWithdrawZakatConsent();
  const [open, setOpen] = useState(false);

  async function confirm() {
    try {
      await erase.mutateAsync();
    } catch {
      throw new Error(t('settings.withdraw_error'));
    }
    notify.success(t('consent.erase_done'));
  }

  return (
    <section className="flex flex-col items-start gap-3 rounded-2xl border border-amber-500/30 bg-amber-500/5 p-5">
      <h2 className="text-base font-semibold text-foreground">{t('consent.pending_title')}</h2>
      <p className="text-sm leading-normal text-foreground">{t('consent.pending_body')}</p>
      <Button type="button" variant="destructive" onClick={() => setOpen(true)} className="h-11 rounded-full px-5">
        {t('consent.erase')}
      </Button>
      <ConfirmDialog open={open} onOpenChange={setOpen} variant="destructive"
        title={t('consent.erase_title')} description={t('consent.erase_body')}
        confirmLabel={t('consent.erase')} cancelLabel={t('common.cancel')} onConfirm={confirm} />
    </section>
  );
}
