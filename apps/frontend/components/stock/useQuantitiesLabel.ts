'use client';

import { useTranslations } from 'next-intl';
import type { QuantitiesByUnit } from './stockSums';
import { useStockFormat } from './useStockFormat';

/**
 * « 26 unités » si tout est compté en pièces, sinon « 12 pièces · 25 kg » (pied, bouton et
 * notification des entrées et des sorties). Un stock commun en pièces est nommé, et les formats
 * comptés deviennent des unités : « 12 unités · 300 pièces (stock commun) ».
 */
export function useQuantitiesLabel() {
  const t = useTranslations('stock.common');
  const f = useStockFormat();
  return ({ units, pools }: QuantitiesByUnit): string => {
    const unitsLabel = t('quantity_units', { units, unitsLabel: f.quantity(units) });
    if (pools.length === 0) return unitsLabel;
    const piecePool = pools.some((p) => p.unit === 'piece');
    const counted = units > 0 ? [piecePool ? unitsLabel : t('quantity_pieces', { count: units, label: f.quantity(units) })] : [];
    return [...counted, ...pools.map((p) => (p.unit === 'piece'
      ? t('quantity_pool_pieces', { count: p.quantity, label: f.quantity(p.quantity) })
      : f.withUnit(p.quantity, p.unit)))].join(' · ');
  };
}
