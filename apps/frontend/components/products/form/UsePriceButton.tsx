'use client';

import { useTranslations } from 'next-intl';
import { cn } from '@/lib/utils';

interface UsePriceButtonProps {
  /** Prix par unité tel qu'affiché à côté (« 22,50 € / kg »), repris dans le nom accessible. */
  price: string;
  format: string;
  onUse: () => void;
  className?: string;
}

/**
 * « Utiliser » à côté du prix par unité d'un format : recopie ce prix dans le prix de vente estimé du
 * stock commun. Geste explicite seulement, jamais de préremplissage.
 */
export function UsePriceButton({ price, format, onUse, className }: UsePriceButtonProps) {
  const t = useTranslations('articles.form');
  return (
    <button
      type="button"
      onClick={onUse}
      aria-label={t('use_price_label', { price, format })}
      className={cn('inline-flex min-h-11 items-center whitespace-nowrap rounded-md px-2 text-[0.8125rem] font-semibold text-primary outline-none transition-transform focus-visible:ring-3 focus-visible:ring-primary/30 active:scale-95', className)}
    >
      {t('use_price')}
    </button>
  );
}
