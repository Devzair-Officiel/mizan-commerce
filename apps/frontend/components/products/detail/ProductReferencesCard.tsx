'use client';

import { useTranslations } from 'next-intl';
import { DetailRow } from '@/components/detail/DetailRow';
import { isolateNumber } from '@/components/orders/OrderNumber';
import { UNIT_NAMES } from '@/components/products/form/productFormSchema';
import { SectionCard } from '@/components/ui/SectionCard';
import { useFormatMoney, useFormatNumber } from '@/lib/hooks/useFormat';
import type { ProductDetail } from '@/lib/hooks/useProducts';
import { activeFormats, sharedValue } from './productFormats';

/**
 * Carte « Références » : référence, code-barres, unité, prix d'achat et marge, communs aux formats.
 * Avec un stock commun, le prix d'achat est celui du stock commun, par unité (« 12,00 € / kg »),
 * sans marge : son prix de vente par unité est une estimation pour la zakât, pas un prix de vente
 * (la marge de chaque format, sur son vrai prix, s'affiche dans le formulaire).
 */
export function ProductReferencesCard({ product, currency }: { product: ProductDetail; currency: string }) {
  const t = useTranslations('articles.sheet');
  const tc = useTranslations('stock.common');
  const tUnits = useTranslations('articles.units');
  const formatMoney = useFormatMoney();
  const formatNumber = useFormatNumber();
  const formats = activeFormats(product);
  const shared = <T,>(pick: (v: (typeof formats)[number]) => T) => sharedValue(formats.map(pick));
  const show = (value: { value: string | null } | null, render: (v: string) => string = (v) => v) => (
    !value ? (formats.length > 0 ? t('per_format') : tc('none')) : value.value ? render(value.value) : tc('none')
  );
  const unit = shared((v) => v.unit);
  const pool = product.stock_pool;
  const selling = shared((v) => v.selling_price);
  const purchase = pool ? { value: pool.purchase_price } : shared((v) => v.purchase_price);
  const purchaseLabel = (value: string) => {
    // Prix et unité lus de gauche à droite : en arabe, sans isolement, « 6,50 € / kg » devient « kg / € 6,50 ».
    const price = pool ? isolateNumber(t('price_per_unit', { price: formatMoney(value, currency), unit: pool.unit })) : formatMoney(value, currency);
    const sale = Number(selling?.value);
    if (!sale || pool) return price;
    const margin = formatNumber(((sale - Number(value)) / sale) * 100, { maximumFractionDigits: 0 });
    return t('purchase_margin', { price, margin });
  };

  return (
    <SectionCard title={t('references_title')} rightLink={{ label: t('edit'), href: `/products/${product.id}/edit` }}>
      <dl className="divide-y divide-border">
        <DetailRow label={t('sku')}>{show(shared((v) => v.sku || null))}</DetailRow>
        <DetailRow label={t('barcode')}>{show(shared((v) => v.barcode || null))}</DetailRow>
        <DetailRow label={t('unit')}>{unit ? tUnits(UNIT_NAMES[unit.value]) : show(null)}</DetailRow>
        <DetailRow label={t('purchase_price')}>{show(purchase, purchaseLabel)}</DetailRow>
      </dl>
    </SectionCard>
  );
}
