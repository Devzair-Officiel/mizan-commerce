'use client';

import { useTranslations } from 'next-intl';
import type { ProductUnit } from '@/lib/hooks/useProducts';
import { cn } from '@/lib/utils';
import { useStockFormat } from '../useStockFormat';

/** Écart d'une correction : « +3 » (« +1,5 kg ») en vert, « −2 » en rouge, « 0 » discret ; « — » si la quantité est illisible. */
export function ExitGap({ gap, unit }: { gap: number; unit?: ProductUnit }) {
  const t = useTranslations('stock.exit');
  const tc = useTranslations('stock.common');
  const f = useStockFormat();
  if (!Number.isFinite(gap)) return <span aria-label={tc('none')}>—</span>;
  return (
    <span aria-label={t('gap_aria', { gap: f.withUnit(gap, unit, true) })} className={cn('text-sm font-semibold whitespace-nowrap tabular-nums',
      gap > 0 ? 'text-green-700 dark:text-green-400' : gap < 0 ? 'text-red-700 dark:text-red-400' : 'text-muted-foreground')}>
      {f.withUnit(gap, unit, true)}
    </span>
  );
}
