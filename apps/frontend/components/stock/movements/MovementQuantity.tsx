import type { ProductUnit } from '@/lib/hooks/useProducts';
import { cn } from '@/lib/utils';
import { useStockFormat } from '../useStockFormat';

/** Quantité signée d'un mouvement : « +6 » en vert, « −2 » en couleur de texte ; « +2,5 kg » sur un stock commun. */
export function MovementQuantity({ signed, unit }: { signed: string; unit?: ProductUnit }) {
  const f = useStockFormat();
  return (
    <span className={cn('whitespace-nowrap text-sm font-bold tabular-nums', Number(signed) > 0 ? 'text-green-700 dark:text-green-400' : 'text-foreground')}>
      {f.withUnit(signed, unit, true)}
    </span>
  );
}
