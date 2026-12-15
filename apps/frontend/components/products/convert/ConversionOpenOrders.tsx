'use client';

import { useTranslations } from 'next-intl';
import { AlertTriangle } from 'lucide-react';
import type { ConversionOpenOrders as OpenOrders } from '@/lib/hooks/useCommonStockConversion';

/**
 * Commandes à préparer ou préparées qui réservent les formats choisis : le passage au stock commun
 * attend qu'elles soient expédiées ou annulées. Cinq numéros au plus, et le nombre total.
 */
export function ConversionOpenOrders({ orders }: { orders: OpenOrders }) {
  const t = useTranslations('articles.convert');
  const more = orders.count - orders.numbers.length;

  return <section role="alert" className="flex flex-col gap-2 rounded-2xl border border-red-600/30 bg-red-600/5 px-4 py-3">
    <h3 className="flex items-center gap-2 text-sm font-semibold">
      <AlertTriangle size={16} aria-hidden className="shrink-0 text-red-700 dark:text-red-400" />
      {t('open_orders_title', { count: orders.count })}
    </h3>
    <ul className="flex flex-wrap gap-1.5">
      {orders.numbers.map((number) => <li key={number} className="rounded-full bg-card px-2.5 py-0.5 text-xs font-medium tabular-nums" dir="ltr">{number}</li>)}
      {more > 0 && <li className="px-1 py-0.5 text-xs text-muted-foreground">{t('open_orders_more', { count: more })}</li>}
    </ul>
    <p className="text-xs text-muted-foreground">{t('open_orders_text')}</p>
  </section>;
}
