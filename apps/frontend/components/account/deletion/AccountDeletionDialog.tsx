'use client';

import { useRef } from 'react';
import { useTranslations } from 'next-intl';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useRequestAccountDeletion } from '@/lib/hooks/useAccountDeletion';
import { AccountDeletionForm } from './AccountDeletionForm';

const EFFECTS = ['access', 'zakat', 'kept', 'owner'] as const;

/** Conséquences, puis mot de passe. Le focus va au titre : rien de destructif, ni clavier déplié sur mobile. */
export function AccountDeletionDialog({ onClose }: { onClose: () => void }) {
  const t = useTranslations('profile.deletion');
  const titleRef = useRef<HTMLSpanElement>(null);
  const request = useRequestAccountDeletion();

  function handleOpenChange(next: boolean) {
    if (!next && !request.isPending) onClose();
  }

  async function submit(password: string) {
    await request.mutateAsync(password);
    onClose();
  }

  return (
    <Dialog open onOpenChange={handleOpenChange} disablePointerDismissal={request.isPending}>
      <DialogContent initialFocus={titleRef} className="max-h-[calc(100dvh-2rem)] max-w-lg overflow-y-auto">
        <DialogHeader>
          <DialogTitle><span ref={titleRef} tabIndex={-1} className="outline-none">{t('dialog_title')}</span></DialogTitle>
          <DialogDescription>{t('dialog_description')}</DialogDescription>
        </DialogHeader>
        <ul data-account-deletion-effects className="flex list-disc flex-col gap-1.5 ps-5 text-sm text-foreground">
          {EFFECTS.map((effect) => <li key={effect}>{t(`effects.${effect}`)}</li>)}
        </ul>
        <AccountDeletionForm onCancel={() => handleOpenChange(false)} onSubmit={submit} />
      </DialogContent>
    </Dialog>
  );
}
