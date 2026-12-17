'use client';

import { useTranslations } from 'next-intl';
import { centsToDecimal, unitPrice } from '@/components/stock/stockSums';
import { useFormatMoney, useFormatNumber } from '@/lib/hooks/useFormat';
import { amount } from './margin';
import type { FormatRow } from './productFormSchema';
import { formatsInStock } from './stockEstimate';
import { UsePriceButton } from './UsePriceButton';

interface CommonStockHintsProps {
  rows: FormatRow[];
  /** Stock total saisi (création) ou stock actuel (modification), dans l'unité de l'article. */
  stock: number | null;
  /** Unité de l'article (« kg », « piece ») : « 22,50 € par kg », « 2,00 € la pièce ». */
  unit: string;
  currencyCode: string;
  /** « Utiliser » : recopie ce prix par unité (« 22.50 ») dans le prix de vente estimé. */
  onUse: (price: string) => void;
}

/**
 * À titre indicatif, sous le prix de vente estimé : prix par unité de chaque format (« Seau 4 kg :
 * 12,50 € par kg »), arrondi au centime comme le serveur, avec « Utiliser », et nombre estimé avec le
 * stock (« environ 25 »). Aucun calcul enregistré n'en dépend, sauf le prix recopié par « Utiliser ».
 */
export function CommonStockHints({ rows, stock, unit, currencyCode, onUse }: CommonStockHintsProps) {
  const t = useTranslations('articles.form');
  const formatMoney = useFormatMoney();
  const formatNumber = useFormatNumber();
  const lines = rows.flatMap((row, i) => {
    const content = amount(row.content);
    const cents = unitPrice(row.selling_price, row.content);
    if (!content || cents === null) return [];
    const value = centsToDecimal(cents);
    const count = formatsInStock(stock, content);
    const price = t('common_hint_price', { price: formatMoney(value, currencyCode), unit });
    return [{ key: i, name: row.name.trim() || t('format_number', { index: i + 1 }), value, price, count }];
  });
  if (lines.length === 0) return null;
  return (
    <div className="flex flex-col gap-1.5 rounded-xl bg-muted px-3.5 py-3">
      <p className="text-xs font-semibold text-muted-foreground">{t('common_hints_title')}</p>
      <ul className="flex flex-col text-[0.8125rem]">
        {lines.map(({ key, name, value, price, count }) => (
          <li key={key} className="flex flex-wrap items-center gap-x-2">
            <span dir="auto" className="font-medium text-foreground">{name}</span>
            <span className="tabular-nums text-foreground">{price}</span>
            {count !== null && <span className="text-muted-foreground">{t('common_hint_estimate', { count, quantity: formatNumber(count) })}</span>}
            <UsePriceButton price={price} format={name} onUse={() => onUse(value)} className="ms-auto" />
          </li>
        ))}
      </ul>
    </div>
  );
}
