import { useTranslations } from 'next-intl';
import { StockLevelQuantity } from '@/components/stock/levels/StockLevelQuantity';
import { useStockFormat } from '@/components/stock/useStockFormat';
import type { ProductVariant } from '@/lib/hooks/useProducts';

/**
 * Stock d'un format sur la fiche : le sien, ou « environ 21 disponibles » s'il puise dans le stock
 * commun (formats entiers que permet ce stock, indicatif). Un format qui puise n'a pas de stock à lui.
 */
export function ProductFormatStock({ variant: v }: { variant: ProductVariant }) {
  const t = useTranslations('articles.sheet');
  const f = useStockFormat();
  if (!v.stock_source) return <StockLevelQuantity quantity={v.stock_quantity} state={v.is_active ? v.stock_state : 'in'} />;
  const count = Math.max(0, Number(v.available_quantity));
  return <span className="block whitespace-nowrap text-sm">{t('drawing_available', { count, quantity: f.quantity(count) })}</span>;
}
