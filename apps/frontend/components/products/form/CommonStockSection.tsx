'use client';

import Link from 'next/link';
import { useWatch, type Control, type FieldErrors, type UseFormRegister, type UseFormSetValue } from 'react-hook-form';
import { useTranslations } from 'next-intl';
import { ArrowDownToLine, Cylinder } from 'lucide-react';
import { FieldSuffix } from '@/components/form/FieldSuffix';
import { FormField } from '@/components/form/FormField';
import { FormSection } from '@/components/form/FormSection';
import { FIELD_CONTROL, FIELD_READONLY, FIELD_ROW } from '@/components/form/fieldStyles';
import { BasisLink } from '@/components/zakat/basis/BasisLink';
import { BasisProvider } from '@/components/zakat/basis/BasisProvider';
import { useFormatNumber } from '@/lib/hooks/useFormat';
import { CommonStockHints } from './CommonStockHints';
import { amount } from './margin';
import type { PoolField, ProductFormValues } from './productFormSchema';

interface CommonStockSectionProps {
  control: Control<ProductFormValues>;
  register: UseFormRegister<ProductFormValues>;
  setValue: UseFormSetValue<ProductFormValues>;
  errors: FieldErrors<ProductFormValues>;
  currency: string;
  currencyCode: string;
  /** En modification : stock actuel (lecture seule) et lien vers l'entrée de stock du stock commun. */
  current?: { quantity: string; stockInHref: string };
  order: string;
}

/**
 * Stock commun (obligatoire, article à plusieurs formats) : stock total à la création, stock actuel
 * ensuite, seuil, prix de vente estimé pour la zakât (jamais prérempli, « Comment l'estimer ? » ouvre
 * sa fiche) et prix d'achat, tous par unité de l'article (« kg », « € / kg »). Dessous, à titre
 * indicatif, le prix par unité de chaque format, que « Utiliser » recopie, et l'estimation.
 */
export function CommonStockSection({ control, register, setValue, errors, currency, currencyCode, current, order }: CommonStockSectionProps) {
  const t = useTranslations('articles.form');
  const formatNumber = useFormatNumber();
  const [unit, rows, initial] = useWatch({ control, name: ['unit', 'formats', 'pool.initial_stock'] });
  const short = t('unit_short', { unit });
  const stock = current ? Number(current.quantity) : amount(initial);
  const price = t('price_suffix', { currency, unit: short });
  const field = (name: PoolField, label: string, suffix: string, extra: { help?: string; required?: boolean } = {}) => (
    <FormField label={label} help={extra.help} required={extra.required} error={errors.pool?.[name]?.message}>
      {(c) => (
        <FieldSuffix suffix={suffix}>
          <input {...c} {...register(`pool.${name}`)} inputMode="decimal" autoComplete="off" className={`${FIELD_CONTROL} ${suffix === price ? 'pe-24' : 'pe-20'} tabular-nums`} />
        </FieldSuffix>
      )}
    </FormField>
  );

  const use = (value: string) => setValue('pool.selling_price', value, { shouldDirty: true, shouldValidate: true });

  return (
    <BasisProvider choices={{}}>
      <FormSection icon={Cylinder} order={order} title={t('common_section')} status="required" description={t('common_help', { unit })}>
        <div className={FIELD_ROW}>
          {current ? (
            <FormField label={t('current_stock')}>
              {(c) => (
                <div className="flex flex-col gap-1.5">
                  <output {...c} className={`${FIELD_READONLY} tabular-nums`}>{formatNumber(Number(current.quantity), { maximumFractionDigits: 3 })} {short}</output>
                  <Link href={current.stockInHref} className="inline-flex items-center gap-1.5 self-start text-[0.8125rem] font-semibold text-primary underline-offset-4 hover:underline">
                    <ArrowDownToLine size={14} aria-hidden />
                    {t('stock_in_link')}
                  </Link>
                </div>
              )}
            </FormField>
          ) : field('initial_stock', t('common_stock_total'), short, { help: t('initial_stock_help') })}
          {field('low_stock_threshold', t('threshold'), short, { help: t('threshold_help') })}
        </div>
        <div className={FIELD_ROW}>
          <div className="flex min-w-0 flex-col">
            {field('selling_price', t('common_selling_price', { unit }), price, { help: t('common_selling_help'), required: true })}
            <BasisLink view="stock_price" label={t('estimate_how')} />
          </div>
          {field('purchase_price', t('common_purchase_price', { unit }), price, { help: t('purchase_help') })}
        </div>
        <CommonStockHints rows={rows} stock={stock} unit={short} currencyCode={currencyCode} onUse={use} />
      </FormSection>
    </BasisProvider>
  );
}
