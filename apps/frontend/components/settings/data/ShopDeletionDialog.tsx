'use client';

import { useRef } from 'react';
import { useTranslations } from 'next-intl';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useDataExport } from '@/lib/hooks/useDataExport';
import { useMe } from '@/lib/hooks/useMe';
import { useRequestShopDeletion, type ShopDeletionRequest } from '@/lib/hooks/useShopDeletion';
import { notify } from '@/lib/notify';
import { ShopDeletionForm } from './ShopDeletionForm';

interface ShopDeletionDialogProps {
  /** Fin de l'abonnement déjà payé, à laquelle le propriétaire doit renoncer. */
  paidUntil: string | null;
  onClose: () => void;
  /** Ferme cette fenêtre et ouvre la demande d'archive. */
  onExport: () => void;
}

/** Demande de suppression. Le focus va au titre : rien de destructif, ni clavier déplié sur mobile. */
export function ShopDeletionDialog({ paidUntil, onClose, onExport }: ShopDeletionDialogProps) {
  const t = useTranslations('settings.data.deletion');
  const titleRef = useRef<HTMLSpanElement>(null);
  const { data: me } = useMe();
  const { data: archive } = useDataExport();
  const request = useRequestShopDeletion();
  const ready = archive?.status === 'completed';

  function handleOpenChange(next: boolean) {
    if (!next && !request.isPending) onClose();
  }

  async function submit(body: ShopDeletionRequest) {
    await request.mutateAsync(body);
    notify.success(t('requested'));
    onClose();
  }

  return (
    <Dialog open onOpenChange={handleOpenChange} disablePointerDismissal={request.isPending}>
      <DialogContent initialFocus={titleRef} className="max-h-[calc(100dvh-2rem)] max-w-lg overflow-y-auto">
        <DialogHeader>
          <DialogTitle><span ref={titleRef} tabIndex={-1} className="outline-none">{t('dialog_title')}</span></DialogTitle>
          <DialogDescription>{t('dialog_description')}</DialogDescription>
        </DialogHeader>
        <div data-deletion-export={ready ? 'ready' : 'missing'} className="flex flex-col gap-3 rounded-xl bg-muted px-4 py-3 text-sm text-foreground">
          <p>{t(ready ? 'export_ready' : 'export_first')}</p>
          {!ready && (
            <Button type="button" variant="outline" onClick={onExport} disabled={request.isPending} className="h-11 px-4 sm:self-start">
              {t('export_cta')}
            </Button>
          )}
        </div>
        <ShopDeletionForm shopName={me?.membership?.shop_name ?? ''} paidUntil={paidUntil}
          onCancel={() => handleOpenChange(false)} onSubmit={submit} />
      </DialogContent>
    </Dialog>
  );
}
