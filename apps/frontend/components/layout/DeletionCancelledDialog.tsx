'use client';

import { useRef } from 'react';
import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { Button, buttonVariants } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { SupportLink } from '@/components/ui/SupportLink';
import { cn } from '@/lib/utils';

/** Boutique gardée, abonnement déjà arrêté : à lire et à fermer, un message fugace ne suffit pas. */
export function DeletionCancelledDialog({ onClose }: { onClose: () => void }) {
  const t = useTranslations('layout.deletion.stopped');
  const closeRef = useRef<HTMLButtonElement>(null);
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogContent initialFocus={closeRef} className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t('title')}</DialogTitle>
          <DialogDescription>{t('kept')}</DialogDescription>
        </DialogHeader>
        <div data-deletion-stopped className="flex flex-col gap-3 text-sm text-foreground">
          <p>{t('subscription')}</p>
          <p>{t.rich('paid_time', { mail: () => <SupportLink /> })}</p>
        </div>
        <DialogFooter>
          <Link href="/settings/subscription" onClick={onClose} className={cn(buttonVariants({ variant: 'outline' }), 'h-11 px-4')}>{t('plans')}</Link>
          <Button ref={closeRef} type="button" onClick={onClose} className="h-11 px-4">{t('close')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
