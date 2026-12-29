'use client';

import { useTranslations } from 'next-intl';
import { Bell, Download, Receipt, Undo2, XCircle } from 'lucide-react';
import type { DetailMenuActions } from '@/components/detail/types';
import { useCan } from '@/lib/hooks/useMe';
import type { Order } from '@/lib/hooks/useOrders';
import { usePlanGating } from '@/lib/hooks/usePlanGating';
import { useShop } from '@/lib/hooks/useShop';
import { useOrderStatusLabel } from '@/lib/orderStatusLabels';
import { getRevertStatus, STATUS_ALLOWS_CANCEL, WhatsAppIcon } from './constants';
import type { OrderAction, OrderActionKey } from './useOrderPrimaryAction';
import type { OrderDetailActions } from './useOrderDetailState';

export type OrderMenuActions = DetailMenuActions<OrderActionKey>;

/**
 * Déclaration unique des actions secondaires, lue par le menu desktop et la
 * feuille mobile. Chaque action n'apparaît que si elle est possible, et jamais
 * en double de l'action principale.
 */
export function useOrderMenuActions(
  order: Order, actions: OrderDetailActions, primaryKey: OrderActionKey | undefined,
): OrderMenuActions {
  const t = useTranslations('orders.detail');
  const label = useOrderStatusLabel();
  const { data: shop } = useShop();
  const canReminders = useCan('reminders');
  const canMessages = useCan('messages');
  const invoicesAllowed = usePlanGating().can('invoices');
  const items: OrderAction[] = [];

  const revert = order.status === 'cancelled' ? null : getRevertStatus(order.status, shop?.fulfillment_mode ?? null);
  if (revert) {
    items.push({ key: 'revert', icon: Undo2, label: t('revert_to', { label: label(revert) }), disabled: actions.pending, onSelect: () => actions.transition(revert) });
  }
  if (order.invoice) {
    // Hors formule, le PDF n'est plus servi : le tap ouvre la carte de mise à niveau (via la feuille facture).
    items.push(invoicesAllowed
      ? { key: 'download_invoice', icon: Download, label: t('download_invoice'), href: `/api/proxy/invoices/${order.invoice.id}/pdf/` }
      : { key: 'download_invoice', icon: Download, label: t('download_invoice'), onSelect: actions.openInvoice });
  } else if (order.status !== 'cancelled' && order.items.length > 0 && primaryKey !== 'issue_invoice') {
    items.push({ key: 'issue_invoice', icon: Receipt, label: t('issue_invoice'), onSelect: actions.openInvoice });
  }
  if (order.customer && order.customer_phone && canMessages) {
    items.push({ key: 'whatsapp', icon: WhatsAppIcon, label: t('send_whatsapp'), onSelect: () => actions.openWhatsApp() });
  }
  if (order.customer && !order.customer_is_erased && canReminders) {
    items.push({ key: 'reminder', icon: Bell, label: t('reminder_schedule'), onSelect: actions.scheduleReminder });
  }
  const danger: OrderAction | null = STATUS_ALLOWS_CANCEL.has(order.status)
    ? { key: 'cancel', icon: XCircle, label: t('cancel_cta'), destructive: true, disabled: actions.pending, onSelect: () => actions.confirm('cancel') }
    : null;
  return { items, danger };
}
