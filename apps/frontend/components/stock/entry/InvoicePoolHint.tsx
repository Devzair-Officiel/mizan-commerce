'use client';

import { useWatch } from 'react-hook-form';
import { useTranslations } from 'next-intl';
import { useFormatMoney } from '@/lib/hooks/useFormat';
import { lineTotalCents, scaledInteger } from '../stockSums';
import { useStockFormat } from '../useStockFormat';
import type { StockEntryForm } from './useStockEntryForm';

interface InvoicePoolHintProps {
  form: StockEntryForm;
  index: number;
  currencyCode: string;
}

/**
 * Ligne de facture associée à un stock commun : rappel de ce qui a été lu (« 2 × 230,00 € »), à
 * convertir en kg et en prix par kg. L'écart avec le total lu n'est mentionné qu'au-delà d'un
 * centime (arrondi du prix par kg, spécification du stock commun, question 3).
 */
export function InvoicePoolHint({ form, index, currencyCode }: InvoicePoolHintProps) {
  const t = useTranslations('stock.invoice');
  const f = useStockFormat();
  const formatMoney = useFormatMoney();
  const line = useWatch({ control: form.control, name: `lines.${index}` });
  if (!line.pool || !line.variant) return null;
  const money = (value: string | number) => formatMoney(value, currencyCode);
  // En centimes, comme le total de la ligne : pas d'écart fantôme dû aux flottants.
  const readCents = scaledInteger(line.readTotal, 2);
  const entered = lineTotalCents(line.quantity, line.price);
  const gap = entered !== null && readCents !== null ? Math.abs(entered - Number(readCents)) : 0;
  const total = readCents !== null ? money(Number(readCents) / 100) : 'none';
  const read = line.readQuantity && line.readPrice
    ? t('pool_read', { quantity: f.quantity(line.readQuantity), price: money(line.readPrice), total })
    : total !== 'none' ? t('pool_read_total', { total }) : null;

  return (
    <p className="text-xs whitespace-normal text-muted-foreground">
      {read && <>{read} </>}{t('pool_hint', { unit: line.unit })}
      {gap > 1 && <span className="block font-medium text-amber-700 dark:text-amber-400">{t('pool_gap', { gap: money(gap / 100), total })}</span>}
    </p>
  );
}
