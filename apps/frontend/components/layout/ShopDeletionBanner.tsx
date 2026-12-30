'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { Loader2, Trash2 } from 'lucide-react';
import { DeletionCancelledDialog } from '@/components/layout/DeletionCancelledDialog';
import { Button } from '@/components/ui/button';
import { billingErrorCode } from '@/lib/hooks/useBilling';
import { useFormatShopDate } from '@/lib/hooks/useFormat';
import { useMe } from '@/lib/hooks/useMe';
import { useCancelShopDeletion, type ShopDeletion } from '@/lib/hooks/useShopDeletion';
import { notify } from '@/lib/notify';

/** Annulation : confirmée par un message, ou par une fenêtre si l'abonnement était déjà arrêté. */
function useCancellation() {
  const t = useTranslations('layout.deletion');
  const cancel = useCancelShopDeletion();
  const [failed, setFailed] = useState(false);
  const [stopped, setStopped] = useState(false);

  async function run() {
    setFailed(false);
    try {
      const result = await cancel.mutateAsync();
      if (result.subscription_stopped) setStopped(true);
      else notify.success(t('cancelled'));
    } catch (error) {
      // Déjà annulée, ou suppression commencée : l'état vient d'être relu.
      if (billingErrorCode(error) !== 'nothing_to_cancel') setFailed(true);
      else notify.error(t('nothing_to_cancel'));
    }
  }
  return { run, busy: cancel.isPending, failed, stopped, close: () => setStopped(false) };
}

/**
 * Suppression programmée, annoncée à tous les membres sur toutes les pages ; seul le propriétaire
 * l'annule. Le composant reste monté sans demande : il porte la fenêtre qui suit l'annulation.
 */
export function ShopDeletionBanner({ deletion }: { deletion: ShopDeletion | null }) {
  const t = useTranslations('layout.deletion');
  const formatDate = useFormatShopDate();
  const { data: me } = useMe();
  const { run, busy, failed, stopped, close } = useCancellation();
  const owner = me?.membership?.role === 'owner';
  const scheduled = deletion?.status === 'scheduled';
  const text = !scheduled ? 'running' : deletion.overdue ? 'overdue' : 'scheduled';

  return (
    <>
      {deletion && (
        <div role="status" data-deletion-banner={text}
          className="border-b border-red-500/30 bg-red-500/10 px-4 py-2 text-red-700 dark:text-red-400 lg:px-8">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <div className="flex min-w-0 flex-1 basis-64 items-start gap-2.5 py-2">
              <Trash2 size={18} className="mt-0.5 shrink-0" aria-hidden />
              <div className="flex min-w-0 flex-col gap-0.5 text-sm">
                <p className="font-medium">{t(text, { date: formatDate(deletion.due_at, { dateStyle: 'long', timeStyle: 'short' }) })}</p>
                {scheduled && !owner && <p>{t('owner_cancels')}</p>}
                {scheduled && owner && deletion.subscription_stopped && <p>{t('subscription_stopped')}</p>}
                {failed && <p role="alert">{t('cancel_failed')}</p>}
              </div>
            </div>
            {scheduled && owner && (
              <Button type="button" onClick={run} disabled={busy} aria-busy={busy}
                className="h-11 rounded-full px-5 active:scale-[0.98] max-sm:w-full">
                {busy && <Loader2 size={16} className="animate-spin" aria-hidden />}
                {t('cancel_cta')}
              </Button>
            )}
          </div>
        </div>
      )}
      {stopped && <DeletionCancelledDialog onClose={close} />}
    </>
  );
}
