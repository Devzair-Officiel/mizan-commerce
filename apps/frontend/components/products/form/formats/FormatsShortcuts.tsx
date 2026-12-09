'use client';

import { useTranslations } from 'next-intl';
import type { ProductFormats } from '../useProductFormats';

const SHORTCUT = 'inline-flex h-8.5 items-center rounded-full border border-border bg-card px-3 text-[0.8125rem] font-medium text-foreground outline-none transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-primary/30';

/** Raccourcis de saisie sous le tableau : même prix, même seuil (pas en stock commun, où le seuil est commun). */
export function FormatsShortcuts({ formats }: { formats: ProductFormats }) {
  const t = useTranslations('articles.form');
  if (formats.rows.length < 2) return null;
  return (
    <div className="flex flex-wrap gap-2">
      <button type="button" onClick={formats.samePrice} className={SHORTCUT}>{t('formats_same_price')}</button>
      {!formats.common && <button type="button" onClick={formats.sameThreshold} className={SHORTCUT}>{t('formats_same_threshold')}</button>}
    </div>
  );
}
