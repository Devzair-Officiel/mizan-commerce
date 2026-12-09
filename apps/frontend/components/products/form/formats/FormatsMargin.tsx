'use client';

import { useTranslations } from 'next-intl';
import { useFormatNumber } from '@/lib/hooks/useFormat';
import { amount, commonMargin, margin, marginBox } from '../margin';
import type { FormatRow } from '../productFormSchema';

interface FormatsMarginProps {
  rows: FormatRow[];
  /** Stock commun : prix d'achat par unité saisi sur le stock commun, appliqué au contenu de chaque format. */
  commonPurchase?: string;
}

/** Marge sur la plage des formats dont les deux prix sont saisis (« Marge de 58 à 60 % selon le format »). */
export function FormatsMargin({ rows, commonPurchase }: FormatsMarginProps) {
  const t = useTranslations('articles.form');
  const formatNumber = useFormatNumber();
  const rates = rows.flatMap((r) => (commonPurchase === undefined
    ? margin(amount(r.selling_price), amount(r.purchase_price))
    : commonMargin(amount(r.selling_price), amount(commonPurchase), amount(r.content)))?.rate ?? []);
  if (rates.length === 0) return null;
  const [min, max] = [Math.min(...rates), Math.max(...rates)].map((n) => formatNumber(n, { maximumFractionDigits: 0 })) as [string, string];
  const style = marginBox(Math.min(...rates) < 0);
  return (
    <p className={style.box}>
      <span className={style.rate}>
        {min === max ? t('margin_rate', { margin: min }) : t('formats_margin_range', { min, max })}
      </span>
      <span className="text-foreground">{t(min === max ? 'formats_margin_same' : 'formats_margin_varies')}</span>
    </p>
  );
}
