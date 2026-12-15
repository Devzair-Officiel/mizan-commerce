'use client';

import { useTranslations } from 'next-intl';
import { useStockFormat } from '@/components/stock/useStockFormat';
import type { ProductVariant } from '@/lib/hooks/useProducts';

/**
 * Stock d'un format dans le sélecteur de commande : « Stock : 12 », « Stock : 12,5 kg » (vrac),
 * « Environ 21 disponibles » pour un format qui puise dans un stock commun (estimation indicative).
 */
export function useVariantStockLabel() {
  const t = useTranslations('orders.picker');
  const f = useStockFormat();
  return (v: ProductVariant): string => {
    if (v.stock_source) return t('stock_label', { estimated: 'yes', count: Number(v.stock_quantity), qty: f.quantity(v.stock_quantity) });
    const bulk = v.unit !== 'piece' && Number(v.base_quantity) === 1;
    return t('stock_label', { estimated: 'no', count: Number(v.stock_quantity), qty: f.withUnit(v.stock_quantity, bulk ? v.unit : undefined) });
  };
}
