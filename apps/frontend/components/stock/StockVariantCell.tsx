'use client';

import { useTranslations } from 'next-intl';
import { isDefaultVariant } from '@/lib/products';

interface StockVariantCellProps {
  productName: string;
  packagingName: string;
  /** Stock commun : « Stock commun » (son nom interne ne sort jamais). */
  stockPool?: boolean;
  /** Format qui puise par lequel la recherche a trouvé ce stock commun : « via Seau 4 kg ». */
  via?: string | null;
}

/** Article et format sur deux lignes ; le format par défaut se lit « Format unique ». */
export function StockVariantCell({ productName, packagingName, stockPool = false, via }: StockVariantCellProps) {
  const t = useTranslations('stock.common');
  const format = stockPool ? t('stock_pool') : isDefaultVariant(packagingName) ? t('single_format') : packagingName;
  return (
    <span className="block min-w-0">
      <span dir="auto" className="block truncate text-sm font-semibold">{productName}</span>
      <span dir="auto" className="mt-0.5 block truncate text-[0.8125rem] text-muted-foreground">
        {format}{via && <> · {t('via', { format: via })}</>}
      </span>
    </span>
  );
}
