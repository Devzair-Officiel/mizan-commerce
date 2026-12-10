'use client';

import { useTranslations } from 'next-intl';
import { useFormatMoney, useFormatNumber } from '@/lib/hooks/useFormat';
import { amount } from './margin';
import type { FormatRow } from './productFormSchema';
import { formatsInStock } from './stockEstimate';

interface CommonStockHintsProps {
  rows: FormatRow[];
  /** Stock total saisi (création) ou stock actuel (modification), dans l'unité de l'article. */
  stock: number | null;
  unit: string;
  currencyCode: string;
}

/**
 * À titre indicatif, sous le prix de référence : prix par unité de chaque format (« Seau 4 kg :
 * 12,50 € / kg ») et nombre estimé avec le stock (« environ 25 »). Affichage seulement : aucun calcul
 * enregistré n'en dépend.
 */
export function CommonStockHints({ rows, stock, unit, currencyCode }: CommonStockHintsProps) {
  const t = useTranslations('articles.form');
  const formatMoney = useFormatMoney();
  const formatNumber = useFormatNumber();
  const lines = rows.flatMap((row, i) => {
    const content = amount(row.content);
    const price = amount(row.selling_price);
    if (!content || content <= 0 || price === null) return [];
    const count = formatsInStock(stock, content);
    return [{ key: i, name: row.name.trim() || t('format_number', { index: i + 1 }), price: formatMoney(price / content, currencyCode), count }];
  });
  if (lines.length === 0) return null;
  return (
    <div className="flex flex-col gap-1.5 rounded-xl bg-muted px-3.5 py-3">
      <p className="text-xs font-semibold text-muted-foreground">{t('common_hints_title')}</p>
      <ul className="flex flex-col gap-1 text-[0.8125rem]">
        {lines.map(({ key, name, price, count }) => (
          <li key={key} className="flex flex-wrap items-baseline gap-x-2">
            <span dir="auto" className="font-medium text-foreground">{name}</span>
            <span className="tabular-nums text-foreground">{t('common_hint_price', { price, unit })}</span>
            {count !== null && <span className="text-muted-foreground">{t('common_hint_estimate', { count, quantity: formatNumber(count) })}</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}
