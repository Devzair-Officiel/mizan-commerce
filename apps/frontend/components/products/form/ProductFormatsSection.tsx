'use client';

import { useState } from 'react';
import { useWatch, type UseFormReturn } from 'react-hook-form';
import { useTranslations } from 'next-intl';
import { Tag } from 'lucide-react';
import { FormSection } from '@/components/form/FormSection';
import { HEADER_LINK } from '@/components/form/fieldStyles';
import { quickEntryOf } from '@/components/products/detail/productFormats';
import { QuickEntrySheet } from '@/components/stock/quick-entry/QuickEntrySheet';
import type { QuickEntryVariant } from '@/components/stock/quick-entry/QuickEntryForm';
import { useIsDesktop } from '@/lib/hooks/useMediaQuery';
import type { ProductDetail, ProductVariant } from '@/lib/hooks/useProducts';
import { FormatCard } from './formats/FormatCard';
import { FormatReferenceSheet } from './formats/FormatReferenceSheet';
import { FormatsFooter } from './formats/FormatsFooter';
import { FormatsMargin } from './formats/FormatsMargin';
import { FormatsShortcuts } from './formats/FormatsShortcuts';
import { FormatsTable } from './formats/FormatsTable';
import type { ProductFormValues } from './productFormSchema';
import { StockModeChoice } from './StockModeChoice';
import type { ProductFormats } from './useProductFormats';

interface ProductFormatsSectionProps {
  form: UseFormReturn<ProductFormValues>;
  formats: ProductFormats;
  product?: ProductDetail;
  unit: string;
  currency: string;
  currencyCode: string;
  order: string;
}

/**
 * Formats et prix (article à plusieurs formats) : remplace les cartes Prix et Stock. Tableau sur
 * desktop, cartes empilées sur mobile (jamais les deux : les champs ne s'enregistrent qu'une fois).
 * À la création, la question du stock commun vient en tête ; en stock commun, chaque ligne a un contenu.
 * Un article au stock commun enregistré ne revient pas au format unique : sa dernière ligne y puise.
 */
export function ProductFormatsSection({ form, formats, product, unit, currency, currencyCode, order }: ProductFormatsSectionProps) {
  const t = useTranslations('articles.form');
  const isDesktop = useIsDesktop();
  const [entry, setEntry] = useState<QuickEntryVariant | null>(null);
  const { register, setFocus, control, formState: { errors } } = form;
  const commonPurchase = useWatch({ control, name: 'pool.purchase_price' });
  const variantOf = (i: number) => product?.variants.find((v) => v.id === formats.rows[i]?.id);
  const labelOf = (i: number) => formats.rows[i]?.name.trim() || t('format_number', { index: i + 1 });
  const onEntry = (variant: ProductVariant) => { if (product) setEntry(quickEntryOf(product, variant)); };
  const row = { register, formats, currency, onEntry, common: formats.common, unit: t('unit_short', { unit }) };

  return (
    <FormSection icon={Tag} order={order} title={t('section_formats')} description={t(formats.common ? 'formats_help_common' : 'formats_help')}
      action={formats.rows.length === 1 && !product?.stock_pool && <button type="button" onClick={formats.toSingle} className={HEADER_LINK}>{t('formats_single')}</button>}>
      {formats.showChoice && <StockModeChoice value={formats.common ? 'pool' : 'own'} onChange={formats.setStockMode} unit={unit} />}
      {isDesktop ? (
        <div className={`-mx-5 border-border ${formats.showChoice ? 'border-y' : '-mt-5 border-b'}`}>
          <FormatsTable {...row} errors={errors} variantOf={variantOf} labelOf={labelOf} editing={Boolean(product)} />
          <FormatsFooter formats={formats} unit={unit} mode={product ? 'edit' : 'create'} className="border-t border-border px-4 py-3" />
        </div>
      ) : (
        <>
          <ul className="flex flex-col gap-3">
            {formats.keys.map((key, i) => (
              <FormatCard key={key} index={i} {...row} errors={errors.formats?.[i]} variant={variantOf(i)} label={labelOf(i)} />
            ))}
          </ul>
          <FormatsFooter formats={formats} unit={unit} mode={product ? 'edit' : 'create'} />
        </>
      )}
      {formats.offerChoice && (
        <button type="button" onClick={formats.askChoice} className={`${HEADER_LINK} self-start`}>{t('stock_mode_ask')}</button>
      )}
      <FormatsMargin rows={formats.rows} commonPurchase={formats.common ? commonPurchase : undefined} />
      <FormatsShortcuts formats={formats} />
      <FormatReferenceSheet target={formats.references} label={formats.references ? labelOf(formats.references.index) : ''}
        register={register} setFocus={setFocus} errors={errors} onClose={() => formats.setReferences(null)} />
      <QuickEntrySheet variant={entry} currencyCode={currencyCode} onClose={() => setEntry(null)} />
    </FormSection>
  );
}
