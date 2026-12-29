import { useFormatter, useTranslations } from 'next-intl';
import { OrderNumber } from '@/components/orders/OrderNumber';

/** Au-delà, « et N autres » : la fenêtre reste lisible pour un client qui a beaucoup d'impayés. */
const SHOWN = 5;

/** Factures et commandes encore dues : l'effacement retire de quoi relancer le client. */
export function EraseUnpaidNotice({ invoices, orders }: { invoices: string[]; orders: string[] }) {
  const t = useTranslations('customers.detail.erase');
  const format = useFormatter();
  if (invoices.length === 0 && orders.length === 0) return null;

  const list = (numbers: string[]) => {
    const shown = numbers.slice(0, SHOWN).map((n) => <OrderNumber key={n}>{n}</OrderNumber>);
    const rest = numbers.length - shown.length;
    return format.list(rest > 0 ? [...shown, <span key="rest">{t('unpaid_others', { count: rest })}</span>] : shown);
  };

  return (
    <div data-erase-unpaid className="rounded-xl border border-amber-500/30 bg-amber-500/5 px-3.5 py-3">
      <p className="font-semibold text-amber-700 dark:text-amber-400">{t('unpaid_title')}</p>
      {invoices.length > 0 && <p className="mt-1">{t('unpaid_invoices', { count: invoices.length })} {list(invoices)}</p>}
      {orders.length > 0 && <p className="mt-1">{t('unpaid_orders', { count: orders.length })} {list(orders)}</p>}
      <p className="mt-1 text-muted-foreground">{t('unpaid_hint')}</p>
    </div>
  );
}
