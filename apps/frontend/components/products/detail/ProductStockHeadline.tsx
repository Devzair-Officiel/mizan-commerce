'use client';

import { useTranslations } from 'next-intl';
import { useStockFormat } from '@/components/stock/useStockFormat';
import type { ProductDetail, StockState } from '@/lib/hooks/useProducts';
import { cn } from '@/lib/utils';
import { activeFormats, ownStockFormats } from './productFormats';

const TOTAL_TONE: Record<StockState, string> = {
  negative: 'text-red-700 dark:text-red-400',
  out: 'text-red-700 dark:text-red-400',
  low: 'text-amber-700 dark:text-amber-400',
  in: 'text-foreground',
};

/**
 * Grand chiffre de la carte « Stock ». Avec un stock commun : ce stock dans son unité (« 100 kg »), et
 * à part les formats comptés à part ; jamais une somme des deux, qui mêlerait des kg et des formats.
 */
export function ProductStockHeadline({ product }: { product: ProductDetail }) {
  const t = useTranslations('articles.sheet');
  const f = useStockFormat();
  const pool = product.stock_pool;
  const own = ownStockFormats(product);
  const ownTotal = own.reduce((sum, v) => sum + Number(v.stock_quantity), 0);
  const big = cn('text-[28px] font-bold leading-tight tabular-nums', TOTAL_TONE[(pool ?? product).stock_state ?? 'in']);

  if (!pool) {
    return (
      <>
        <p className={big}>{f.quantity(product.stock_total ?? '0')}</p>
        <p className="text-sm text-muted-foreground">{t('stock_total_hint', { count: activeFormats(product).length })}</p>
      </>
    );
  }
  return (
    <>
      <p className={big}>{f.withUnit(pool.stock_quantity, pool.unit)}</p>
      <p className="text-sm text-muted-foreground">
        {t('stock_pool_hint')}
        {own.length > 0 && <> {t('stock_own_formats', { count: own.length, quantity: f.quantity(ownTotal) })}</>}
      </p>
    </>
  );
}
