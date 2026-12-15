'use client';

import { useWatch } from 'react-hook-form';
import { useTranslations } from 'next-intl';
import { useFormatMoney } from '@/lib/hooks/useFormat';
import { parseQuantity } from '../QuantityStepper';
import { useStockFormat } from '../useStockFormat';
import { lineTotal, type StockEntryForm } from './useStockEntryForm';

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
  const readTotal = parseQuantity(line.readTotal);
  const entered = lineTotal(line.quantity, line.price);
  const gap = entered !== null && Number.isFinite(readTotal) ? Math.round(Math.abs(entered - readTotal) * 100) / 100 : 0;
  const total = Number.isFinite(readTotal) ? money(readTotal) : 'none';
  const read = line.readQuantity && line.readPrice
    ? t('pool_read', { quantity: f.quantity(line.readQuantity), price: money(line.readPrice), total })
    : total !== 'none' ? t('pool_read_total', { total }) : null;

  return (
    <p className="text-xs whitespace-normal text-muted-foreground">
      {read && <>{read} </>}{t('pool_hint', { unit: line.unit })}
      {gap > 0.01 && <span className="block font-medium text-amber-700 dark:text-amber-400">{t('pool_gap', { gap: money(gap), total })}</span>}
    </p>
  );
}
