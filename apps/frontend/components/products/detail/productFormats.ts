import type { ProductDetail, ProductVariant, StockPool } from '@/lib/hooks/useProducts';
import type { QuickEntryVariant } from '@/components/stock/quick-entry/QuickEntryForm';

/** Formats dans l'ordre de la fiche : position, puis nom. */
export function sortedFormats(product: ProductDetail): ProductVariant[] {
  return [...product.variants].sort((a, b) => a.position - b.position || a.packaging_name.localeCompare(b.packaging_name));
}

export const activeFormats = (product: ProductDetail): ProductVariant[] => sortedFormats(product).filter((v) => v.is_active);

/** Formats actifs qui ont leur propre stock : un format qui puise dans le stock commun n'en a pas. */
export const ownStockFormats = (product: ProductDetail): ProductVariant[] => activeFormats(product).filter((v) => !v.stock_source);

/** Valeur commune à tous les formats, `null` s'il n'y en a aucun ou si elle diffère d'un format à l'autre. */
export function sharedValue<T>(values: T[]): { value: T } | null {
  if (values.length === 0) return null;
  const [first] = values as [T, ...T[]];
  return values.every((v) => v === first) ? { value: first } : null;
}

/** Format à réapprovisionner, tel que l'attend l'entrée rapide. */
export const quickEntryOf = (product: ProductDetail, variant: ProductVariant): QuickEntryVariant => ({
  id: variant.id,
  product_name: product.name,
  packaging_name: variant.packaging_name,
  stock_quantity: variant.stock_quantity,
  purchase_price: variant.purchase_price,
});

/** Stock commun à réapprovisionner, tel que l'attend l'entrée rapide (« Miel, Stock commun »). */
export const quickEntryOfPool = (product: ProductDetail, pool: StockPool): QuickEntryVariant => ({
  id: pool.id,
  product_name: product.name,
  packaging_name: '',
  stock_quantity: pool.stock_quantity,
  purchase_price: pool.purchase_price,
  is_stock_pool: true,
  unit: pool.unit,
});
