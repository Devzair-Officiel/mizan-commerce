'use client';

import { useTranslations } from 'next-intl';
import { MovementQuantity } from '@/components/stock/movements/MovementQuantity';
import { useStockFormat } from '@/components/stock/useStockFormat';
import { useProductMovements } from '@/lib/hooks/useStock';
import { isDefaultVariant } from '@/lib/products';
import { SectionCard } from '@/components/ui/SectionCard';
import { ShowMoreList } from '@/components/ui/ShowMoreList';
import { ProductMovementLabel } from './ProductMovementLabel';
import { SkeletonRows } from '@/components/ui/SkeletonRows';
import type { StockMovement } from '@/lib/hooks/useStock';

/** Carte « Derniers mouvements » : les 5 plus récents, tous formats, « Voir plus » et « Voir tout » vers le stock. */
export function ProductMovementsCard({ productId }: { productId: string }) {
  const t = useTranslations('articles.sheet');
  const tc = useTranslations('stock.common');
  const f = useStockFormat();
  // Le stock commun se nomme ; le format par défaut se tait.
  const formatOf = (m: StockMovement) => (m.is_stock_pool ? tc('stock_pool') : isDefaultVariant(m.variant_name) ? null : m.variant_name);
  const list = useProductMovements(productId);
  const movements = list.items;
  const seeAll = list.count > 0 ? { label: t('see_all'), href: `/stock?tab=mouvements&product=${productId}` } : undefined;
  const empty = list.isError ? t('movements_error') : t('movements_empty');

  return (
    <SectionCard title={t('movements_title')} rightLink={seeAll}>
      {list.isLoading ? (
        <SkeletonRows />
      ) : movements.length === 0 ? (
        <p className="px-4 py-4 text-sm text-muted-foreground lg:px-5">{empty}</p>
      ) : (
        <ShowMoreList list={list} kind="movements">
          <ul className="divide-y divide-border">
            {movements.map((m) => (
              <li key={m.id} className="flex items-center gap-3 px-4 py-3 lg:px-5">
                <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <p className="text-sm"><ProductMovementLabel movement={m} /></p>
                  <p className="text-xs text-muted-foreground">
                    {formatOf(m) && <><span dir="auto">{formatOf(m)}</span>, </>}
                    {f.dateTime(m.created_at)}
                    {m.author_name && <>, <span dir="auto">{m.author_name}</span></>}
                  </p>
                </div>
                <MovementQuantity signed={m.signed_quantity} unit={m.is_stock_pool ? m.unit : undefined} />
              </li>
            ))}
          </ul>
        </ShowMoreList>
      )}
    </SectionCard>
  );
}
