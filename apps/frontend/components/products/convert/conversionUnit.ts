import type { LabelFormat } from '@/components/stock/entry/invoiceLabelFormat';
import type { ProductUnit, ProductVariant } from '@/lib/hooks/useProducts';

/** Unités de stock commun au poids ou au volume. */
type Measure = 'kg' | 'g' | 'L' | 'mL';
const MEASURES: readonly ProductUnit[] = ['kg', 'g', 'L', 'mL'];
const isMeasure = (unit: ProductUnit): unit is Measure => MEASURES.includes(unit);

/**
 * Unité proposée au départ pour le stock commun, d'après les formats en vente :
 *  1. le premier nom qui se lit comme un poids ou un volume (« Seau 4 kg » → kg, « Bouteille 75 cl » → L),
 *     même pour un format vendu à la pièce ;
 *  2. sinon la pièce, si tous sont vendus à la pièce (« Boîte de 6 », « Boîte de 12 ») ;
 *  3. sinon l'unité du premier format vendu au poids ou au volume, à défaut kg.
 * `read` est `readLabelFormat`, passé par l'appelant : ce module se teste seul sous `node --test`.
 */
export function initialPoolUnit(
  formats: Pick<ProductVariant, 'packaging_name' | 'unit' | 'is_active'>[],
  read: (label: string) => LabelFormat,
): Measure | 'piece' {
  const selling = formats.filter((v) => v.is_active);
  const named = selling.map((v) => read(v.packaging_name).unit).find(isMeasure);
  if (named) return named;
  if (selling.every((v) => v.unit === 'piece')) return 'piece';
  return selling.map((v) => v.unit).find(isMeasure) ?? 'kg';
}
