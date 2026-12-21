'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { notify } from '@/lib/notify';
import { useInvoice, useUpdateInvoiceStatus } from '@/lib/hooks/useInvoices';
import { useDocumentEmailSheet } from '../email/useDocumentEmailSheet';
import { useDocumentShare } from '../share/useDocumentShare';
import { useRevokeLinks } from '../share/useRevokeLinks';
import { isEmailable } from './useInvoiceMenu';

export function useInvoiceDetailState(id: string) {
  const query = useInvoice(id);
  const update = useUpdateInvoiceStatus(id);
  const t = useTranslations('invoices.detail');
  const [confirm, setConfirm] = useState<'paid' | null>(null);
  /** Feuille « Créer un avoir » ouverte. */
  const [crediting, setCrediting] = useState(false);
  /** Feuille « Envoyer par e-mail » (ou carte de mise à niveau). */
  const email = useDocumentEmailSheet('invoice');
  /** Partage par lien (WhatsApp, copie) et désactivation des liens, pour une facture émise ou payée. */
  const share = useDocumentShare('invoice', id);
  const revoke = useRevokeLinks('invoice', id, !!query.data && isEmailable(query.data));
  const submit = async () => {
    if (!confirm) return;
    try {
      await update.mutateAsync(confirm);
      setConfirm(null);
      notify.success(t('status_saved'));
    } catch {
      notify.error(t('status_error'));
      throw new Error(t('status_error'));
    }
  };
  return { invoice: query.data, isLoading: query.isLoading, confirm, setConfirm, crediting, setCrediting, email, share, revoke, submit, pending: update.isPending };
}
export type InvoiceDetailState = ReturnType<typeof useInvoiceDetailState>;
