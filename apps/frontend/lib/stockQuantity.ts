import type { ProductUnit } from '@/lib/hooks/useProducts';

/** Forme du texte d'un stock : pièces, vrac (« 12,5 kg »), conditionnements comptés, ou nombre seul. */
export type StockQuantityKind = 'piece' | 'bulk' | 'packaging' | 'plain';

/** Valeurs du message `stock.common.stock_quantity` (type, et non interface : `t()` attend un objet indexable). */
export type StockQuantityValues = {
  kind: StockQuantityKind;
  /** Quantité brute, pour l'accord (« 1 pièce », « 13 pièces »). */
  count: number;
  /** Quantité formatée dans la langue de l'interface. */
  quantity: string;
  unit: ProductUnit;
  format: string;
};

/**
 * Stock d'un format pour le message `stock.common.stock_quantity` ; la quantité compte des formats.
 *
 * - Pièce (`unit = piece`)                   → « 13 pièces »
 * - Vrac (`base_quantity = 1`, unit ≠ piece) → « 12,5 kg » (un format = une unité de contenu)
 * - Format composé (`base_quantity > 1`)     → « 50 Bouteille 75 cL » avec le nom du format,
 *                                              « 50 en stock » sans
 */
export function stockQuantityValues(
  qty: string | number,
  unit: ProductUnit,
  formatNumber: (value: number) => string,
  options?: { baseQuantity?: string | number; packagingName?: string },
): StockQuantityValues {
  const count = Number(qty);
  const baseQuantity = options?.baseQuantity == null ? 1 : Number(options.baseQuantity);
  const format = options?.packagingName ?? '';
  const kind: StockQuantityKind = unit === 'piece' ? 'piece'
    : baseQuantity === 1 ? 'bulk'
      : format ? 'packaging' : 'plain';
  return { kind, count, quantity: formatNumber(count), unit, format };
}
