'use client';

import { useWatch, type Control } from 'react-hook-form';
import { useTranslations } from 'next-intl';
import { amount, margin, marginBox } from '@/components/products/form/margin';
import { useFormatMoney, useFormatNumber } from '@/lib/hooks/useFormat';
import type { InvoiceQuickCreateValues, QuickCreateFormat } from './useInvoiceQuickCreate';

interface QuickCreateMarginProps {
  control: Control<InvoiceQuickCreateValues>;
  currencyCode: string;
  format: QuickCreateFormat;
}

/** Marge par format vendu (pièce, lot, kg, seau de 5 kg…), mise à jour pendant la saisie des prix. */
export function QuickCreateMargin({ control, currencyCode, format }: QuickCreateMarginProps) {
  const t = useTranslations('articles.form');
  const ti = useTranslations('stock.invoice');
  const formatMoney = useFormatMoney();
  const formatNumber = useFormatNumber();
  const [selling, purchase] = useWatch({ control, name: ['selling_price', 'purchase_price'] });
  const result = margin(amount(selling), amount(purchase));
  if (!result) return null;
  const style = marginBox(result.amount < 0);
  return (
    <p role="status" className={style.box}>
      <span className={style.rate}>{t('margin_rate', { margin: formatNumber(result.rate, { maximumFractionDigits: 0 }) })}</span>
      <span className="text-foreground">{ti('create_margin_amount', { amount: formatMoney(result.amount, currencyCode), ...format })}</span>
    </p>
  );
}
