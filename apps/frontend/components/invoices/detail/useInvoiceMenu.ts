'use client';

import { useRouter } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { CheckCircle2, FileMinus, Mail, ShoppingBag } from 'lucide-react';
import type { DetailMenuActions } from '@/components/detail/types';
import type { Invoice } from '@/lib/hooks/useInvoices';
import { useShareMenuItems } from '../share/useShareMenuItems';
import { getPaymentDisplay } from './payment';
import type { InvoiceDetailState } from './useInvoiceDetailState';

/** Facture qui s'envoie par e-mail (même règle que le serveur) : émise ou payée, pas un avoir. */
export const isEmailable = (invoice: Invoice) => invoice.kind === 'invoice' && (invoice.status === 'issued' || invoice.status === 'paid');

/**
 * Menu « ⋯ » d'une facture : marquer payée (rien à encaisser une fois créditée), envoyer par e-mail, par
 * WhatsApp ou copier le lien (facture émise ou payée), créer un avoir (pas encore entièrement créditée), commande liée ;
 * après le séparateur, désactiver les liens partagés. Une facture émise ne s'annule pas : l'avoir la corrige.
 */
export function useInvoiceMenu(invoice: Invoice, state: InvoiceDetailState): DetailMenuActions {
  const router = useRouter();
  const t = useTranslations('invoices.detail');
  const tCredit = useTranslations('invoices.credit');
  const tEmail = useTranslations('invoices.email');
  const share = useShareMenuItems(state.share, state.revoke);
  const menu: DetailMenuActions = { items: [], danger: null };
  if (invoice.status === 'issued' && !invoice.order && getPaymentDisplay(invoice).state !== 'credited') menu.items.push({
    key: 'paid', label: t('mark_paid'), icon: CheckCircle2, onSelect: () => state.setConfirm('paid'), disabled: state.pending,
  });
  if (isEmailable(invoice)) {
    menu.items.push({ key: 'email', label: tEmail('title'), icon: Mail, onSelect: () => state.email.open() }, ...share.items);
    menu.danger = share.revoke;
  }
  if (isEmailable(invoice) && !invoice.fully_credited) menu.items.push({
    key: 'credit', label: tCredit('open'), icon: FileMinus, onSelect: () => state.setCrediting(true), disabled: state.pending,
  });
  if (invoice.order) menu.items.push({
    key: 'order', label: t('linked_order'), icon: ShoppingBag, onSelect: () => router.push(`/orders/${invoice.order}`),
  });
  return menu;
}
