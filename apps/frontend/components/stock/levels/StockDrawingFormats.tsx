import { useTranslations } from 'next-intl';
import type { DrawingFormat } from '@/lib/hooks/useStock';
import { useStockFormat } from '../useStockFormat';

/**
 * Sous la ligne d'un stock commun, ce que permet son stock dans chaque format qui y puise :
 * « Pot 250 g : environ 349 · Seau 4 kg : environ 21 ». Indicatif : ces formats n'ont pas de ligne à eux.
 */
export function StockDrawingFormats({ formats }: { formats: DrawingFormat[] }) {
  const t = useTranslations('stock.levels');
  const f = useStockFormat();
  if (formats.length === 0) return null;
  return (
    <span className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-muted-foreground">
      {formats.map((d) => {
        const count = Math.max(0, Number(d.available_quantity));
        return <span key={d.packaging_name} dir="auto">{t('drawing_format', { count, format: d.packaging_name, quantity: f.quantity(count) })}</span>;
      })}
    </span>
  );
}
