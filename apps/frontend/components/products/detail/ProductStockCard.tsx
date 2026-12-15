'use client';

import { useTranslations } from 'next-intl';
import { DetailRow } from '@/components/detail/DetailRow';
import { STATE_BADGE } from '@/components/stock/levels/StockStateBadge';
import { useStockFormat } from '@/components/stock/useStockFormat';
import { SectionCard } from '@/components/ui/SectionCard';
import { useFormatMoney } from '@/lib/hooks/useFormat';
import type { ProductDetail } from '@/lib/hooks/useProducts';
import { cn } from '@/lib/utils';
import { ownStockFormats, sharedValue } from './productFormats';
import { ProductSalesRow } from './ProductSalesRow';
import { ProductStockHeadline } from './ProductStockHeadline';

/**
 * Carte « Stock » : total tous formats (ou stock commun), valeur d'achat, seuil d'alerte et ventes
 * sur 30 jours. Un format qui puise dans le stock commun n'a ni stock ni seuil à lui : il ne compte pas.
 */
export function ProductStockCard({ product, currency }: { product: ProductDetail; currency: string }) {
  const t = useTranslations('articles.sheet');
  const tc = useTranslations('stock.common');
  const f = useStockFormat();
  const formatMoney = useFormatMoney();
  const pool = product.stock_pool;
  const formats = ownStockFormats(product);
  // Un stock commun négatif compte aussi : le badge dit alors « à régulariser », pas « format ».
  const poolNegative = pool?.stock_state === 'negative';
  const negative = formats.filter((v) => v.stock_state === 'negative').length + (poolNegative ? 1 : 0);
  const thresholdLabel = () => {
    // Stock commun seul : son seuil, dans son unité ; à côté de formats comptés à part, il varie.
    if (pool) {
      if (formats.length > 0) return t('per_format');
      return pool.low_stock_threshold == null ? tc('none') : f.withUnit(pool.low_stock_threshold, pool.unit);
    }
    const thresholds = sharedValue(formats.map((v) => v.low_stock_threshold));
    if (!thresholds) return formats.length > 0 ? t('per_format') : '—';
    if (thresholds.value == null) return tc('none');
    return formats.length > 1 ? t('threshold_each', { threshold: f.quantity(thresholds.value) }) : f.quantity(thresholds.value);
  };
  const badge = negative > 0 && (
    <span className={cn('inline-flex h-6 items-center whitespace-nowrap rounded-full px-2.5 text-xs font-semibold', STATE_BADGE.negative)}>
      {t('negative_formats', { count: negative, pool: poolNegative ? 'yes' : 'no' })}
    </span>
  );

  return (
    <SectionCard title={t('stock_title')} rightSlot={badge || undefined}>
      <div className="px-4 pt-4 lg:px-5">
        <ProductStockHeadline product={product} />
      </div>
      <dl className="divide-y divide-border">
        <DetailRow label={t('purchase_value')}>
          {product.purchase_value == null ? tc('none') : formatMoney(product.purchase_value, currency)}
        </DetailRow>
        <DetailRow label={t('threshold')}>{thresholdLabel()}</DetailRow>
        <ProductSalesRow product={product} currency={currency} label={t('sold_30d')} />
      </dl>
    </SectionCard>
  );
}
