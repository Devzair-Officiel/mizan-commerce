'use client';

import { useRef } from 'react';
import { useRouter } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useCustomerErasurePlan, useEraseCustomer, type Customer } from '@/lib/hooks/useCustomers';
import { notify } from '@/lib/notify';
import { EraseCustomerForm } from './EraseCustomerForm';
import { EraseCustomerSummary } from './EraseCustomerSummary';

interface EraseCustomerDialogProps {
  customer: Customer;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/**
 * Effacement définitif d'un client (RGPD) : ce qui disparaît, ce qui reste, puis le mot de passe.
 * Focus sur « Annuler » à l'ouverture ; aucune fermeture pendant l'effacement.
 */
export function EraseCustomerDialog({ customer, open, onOpenChange }: EraseCustomerDialogProps) {
  const t = useTranslations('customers.detail.erase');
  const router = useRouter();
  const cancelRef = useRef<HTMLButtonElement>(null);
  const plan = useCustomerErasurePlan(customer.id, open);
  const erase = useEraseCustomer(customer.id);

  function handleOpenChange(next: boolean) {
    if (erase.isPending && !next) return;
    onOpenChange(next);
  }

  async function submit(password: string) {
    await erase.mutateAsync(password);
    onOpenChange(false);
    notify.success(t('done'));
    // La fiche n'existe plus : elle ne doit pas rester dans l'historique.
    router.replace('/customers');
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange} disablePointerDismissal={erase.isPending}>
      <DialogContent initialFocus={cancelRef} className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t('title', { name: customer.display_name })}</DialogTitle>
          <DialogDescription>{t('description')}</DialogDescription>
        </DialogHeader>
        <EraseCustomerSummary plan={plan.data} failed={plan.isError} />
        <EraseCustomerForm cancelRef={cancelRef} ready={!!plan.data} onCancel={() => handleOpenChange(false)} onSubmit={submit} />
      </DialogContent>
    </Dialog>
  );
}
