'use client';

import { useTranslations } from 'next-intl';
import type { ProductUnit } from '@/lib/hooks/useProducts';
import { parseQuantity } from './QuantityStepper';
import { useStockFormat } from './useStockFormat';

/** Quantités d'une saisie par unité : pièces (formats comptés) à part, puis chaque unité de stock commun. */
export interface QuantitiesByUnit {
  units: number;
  bulk: { unit: ProductUnit; quantity: number }[];
}

/** Somme des quantités lisibles par unité ; jamais de somme de kg et de pièces. */
export function quantitiesByUnit(lines: { quantity: string; unit: ProductUnit }[]): QuantitiesByUnit {
  const byUnit = new Map<ProductUnit, number>([['piece', 0]]);
  for (const line of lines) {
    const q = parseQuantity(line.quantity);
    byUnit.set(line.unit, (byUnit.get(line.unit) ?? 0) + (Number.isFinite(q) ? q : 0));
  }
  const bulk = [...byUnit].filter(([unit]) => unit !== 'piece').map(([unit, quantity]) => ({ unit, quantity }));
  return { units: byUnit.get('piece') ?? 0, bulk };
}

/**
 * « 26 unités » si tout est compté en pièces, sinon « 12 pièces · 25 kg » (pied, bouton et
 * notification des entrées et des sorties).
 */
export function useQuantitiesLabel() {
  const t = useTranslations('stock.common');
  const f = useStockFormat();
  return ({ units, bulk }: QuantitiesByUnit): string => {
    if (bulk.length === 0) return t('quantity_units', { units, unitsLabel: f.quantity(units) });
    const pieces = units > 0 ? [t('quantity_pieces', { count: units, label: f.quantity(units) })] : [];
    return [...pieces, ...bulk.map((b) => f.withUnit(b.quantity, b.unit))].join(' · ');
  };
}
