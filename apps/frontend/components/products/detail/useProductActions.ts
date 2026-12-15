'use client';

import { useRouter } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { ArrowDownToLine, ClipboardCheck, Cylinder, PowerOff, RotateCcw, Trash2 } from 'lucide-react';
import type { DetailAction, DetailMenuActions } from '@/components/detail/types';
import { useCan } from '@/lib/hooks/useMe';
import type { ProductDetail } from '@/lib/hooks/useProducts';
import { ownStockFormats } from './productFormats';
import type { ProductDetailActions } from './useProductDetailState';

export type ProductActionKey = 'stock_in' | 'reactivate' | 'correct_stock' | 'convert_stock' | 'deactivate' | 'delete';
type ProductAction = DetailAction<ProductActionKey>;

/**
 * Action principale : « Entrée de stock » pour un article actif (entrée rapide s'il n'a qu'un stock,
 * entrée complète sinon), « Réactiver » pour un article inactif, rien pour un service actif.
 * Un stock, c'est le stock commun ou un format qui a son propre stock, jamais un format qui puise.
 * Menu « ⋯ » : « Corriger le stock », « Passer au stock commun » (article à plusieurs formats sans
 * stock commun, module stock), « Désactiver », puis « Supprimer » si l'article n'a jamais servi.
 */
export function useProductActions(product: ProductDetail, actions: ProductDetailActions) {
  const t = useTranslations('articles.sheet');
  const tConvert = useTranslations('articles.convert');
  const router = useRouter();
  const canStock = useCan('stock');
  const isArticle = product.type === 'product';
  const targets = [
    ...(product.stock_pool ? [{ id: product.stock_pool.id, openEntry: actions.openPoolEntry }] : []),
    ...ownStockFormats(product).map((v) => ({ id: v.id, openEntry: () => actions.openEntry(v) })),
  ];
  const [single] = targets.length === 1 ? targets : [];

  let primary: ProductAction | null = null;
  if (!product.is_active) {
    primary = { key: 'reactivate', icon: RotateCcw, label: t('reactivate'), disabled: actions.pending, onSelect: actions.reactivate };
  } else if (isArticle) {
    primary = {
      key: 'stock_in', icon: ArrowDownToLine, label: t('stock_in'),
      onSelect: () => (single ? single.openEntry() : router.push('/stock/entree')),
    };
  }

  const items: ProductAction[] = [];
  if (product.is_active && isArticle && targets.length > 0) {
    items.push({
      key: 'correct_stock', icon: ClipboardCheck, label: t('correct_stock'),
      onSelect: () => router.push(single ? `/stock/sortie?variant=${single.id}&motif=correction` : '/stock/sortie?motif=correction'),
    });
  }
  if (isArticle && canStock && !product.stock_pool && product.variants.length >= 2) {
    items.push({ key: 'convert_stock', icon: Cylinder, label: tConvert('menu'), onSelect: actions.openConversion });
  }
  if (product.is_active) {
    items.push({ key: 'deactivate', icon: PowerOff, label: t('deactivate'), disabled: actions.pending, onSelect: actions.confirmDeactivate });
  }
  const danger: ProductAction | null = product.can_delete
    ? { key: 'delete', icon: Trash2, label: t('delete'), destructive: true, disabled: actions.pending, onSelect: actions.confirmDelete }
    : null;
  const menu: DetailMenuActions<ProductActionKey> = { items, danger };
  return { primary, menu };
}
