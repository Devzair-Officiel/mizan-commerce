'use client';

import type { ReactNode } from 'react';
import { useWatch, type UseFormReturn } from 'react-hook-form';
import { useTranslations } from 'next-intl';
import { UsePriceButton } from '@/components/products/form/UsePriceButton';
import { useStockFormat } from '@/components/stock/useStockFormat';
import type { ConversionLine } from '@/lib/hooks/useCommonStockConversion';
import { useFormatMoney } from '@/lib/hooks/useFormat';
import type { ProductVariant } from '@/lib/hooks/useProducts';
import { ConversionContentFields } from './ConversionContentFields';
import { isConvertible, isMeasured, type ConversionValues, type PoolUnit } from './conversionForm';

interface ConversionFormatRowProps {
  form: UseFormReturn<ConversionValues>;
  index: number;
  variant: ProductVariant;
  unit: PoolUnit;
  /** Ligne de l'aperçu pour ce format, s'il est choisi et l'aperçu lu. */
  line: ConversionLine | undefined;
  /** Refus du serveur propre à ce format (contenu). */
  error: string | undefined;
  currency: string;
}

/**
 * Un format : case à cocher (un format retiré de la vente se coche aussi), contenu à saisir pour un
 * format à la pièce, imposé pour un format au poids ou au volume ; puis, d'après l'aperçu, son stock,
 * la quantité transférée et son prix de vente par unité (arrondi par le serveur), à titre indicatif,
 * que « Utiliser » recopie dans le prix de vente estimé.
 */
export function ConversionFormatRow({ form, index, variant, unit, line, error, currency }: ConversionFormatRowProps) {
  const t = useTranslations('articles.convert');
  const tf = useTranslations('articles.form');
  const { withUnit } = useStockFormat();
  const money = useFormatMoney();
  const checked = useWatch({ control: form.control, name: `formats.${index}.checked` });
  const convertible = isConvertible(variant, unit);
  const contentError = form.formState.errors.formats?.[index]?.content?.message ?? error;
  const use = (value: string) => form.setValue('selling_price', value, { shouldDirty: true, shouldValidate: true });

  return <li className="flex flex-col gap-3 rounded-2xl border border-border bg-card px-4 py-3">
    <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm font-medium has-disabled:cursor-not-allowed">
      {/* Un champ désactivé est lu `undefined` par React Hook Form : la case d'un format non convertible reste hors du formulaire.
          Deux clés : au changement d'unité, React remplace la case au lieu de la faire passer de non contrôlée à contrôlée. */}
      {convertible
        ? <input key="convertible" type="checkbox" {...form.register(`formats.${index}.checked`)} className="size-5 shrink-0 accent-primary" />
        : <input key="refused" type="checkbox" checked={false} disabled readOnly className="size-5 shrink-0 accent-primary" />}
      <span className="min-w-0 flex-1">{variant.packaging_name}</span>
      {!variant.is_active && <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">{t('inactive')}</span>}
    </label>
    {!convertible && <p className="text-xs text-muted-foreground">{t('other_family', { unit: variant.unit, pool: unit })}</p>}
    {convertible && checked && (isMeasured(variant)
      ? <p className="text-xs text-muted-foreground">{t('content_imposed', { content: withUnit(variant.base_quantity, variant.unit) })}</p>
      : <ConversionContentFields form={form} index={index} packagingName={variant.packaging_name} unit={unit} error={contentError} />)}
    {convertible && checked && isMeasured(variant) && error && <p className="text-xs font-medium text-red-700 dark:text-red-400">{error}</p>}
    {checked && line && <dl className="grid grid-cols-3 gap-2 text-xs">
      <Fact label={t('stock')} value={withUnit(line.stock_quantity, variant.unit)} />
      <Fact label={t('transferred')} value={withUnit(line.quantity, unit)} />
      <Fact label={t('unit_price', { unit })} value={money(line.unit_selling_price, currency)}>
        <UsePriceButton price={tf('common_hint_price', { price: money(line.unit_selling_price, currency), unit })}
          format={variant.packaging_name} onUse={() => use(line.unit_selling_price)} className="-ms-2" />
      </Fact>
    </dl>}
  </li>;
}

function Fact({ label, value, children }: { label: string; value: string; children?: ReactNode }) {
  return <div className="flex min-w-0 flex-col gap-0.5">
    <dt className="text-muted-foreground">{label}</dt>
    <dd className="font-medium tabular-nums">{value}</dd>
    {children && <dd>{children}</dd>}
  </div>;
}
