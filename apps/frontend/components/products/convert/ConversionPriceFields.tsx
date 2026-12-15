'use client';

import { Controller, type UseFormReturn } from 'react-hook-form';
import { useTranslations } from 'next-intl';
import { FieldSuffix } from '@/components/form/FieldSuffix';
import { FormField } from '@/components/form/FormField';
import { FIELD_CONTROL, FIELD_ROW } from '@/components/form/fieldStyles';
import { currencySymbol } from '@/components/stock/entry/stockEntryLineTypes';
import type { ConversionValues, PoolUnit } from './conversionForm';

interface ConversionPriceFieldsProps {
  form: UseFormReturn<ConversionValues>;
  unit: PoolUnit;
  /** Prix d'achat proposé par l'aperçu (moyenne pondérée), `null` sans aucun prix d'achat. */
  proposed: string | null;
  currency: string;
}

const PRICE = `${FIELD_CONTROL} pe-24 tabular-nums`;

/**
 * Prix du stock commun, par unité : prix d'achat proposé par l'aperçu tant qu'il n'est pas modifié ;
 * prix de vente de référence jamais prérempli, à saisir.
 */
export function ConversionPriceFields({ form, unit, proposed, currency }: ConversionPriceFieldsProps) {
  const t = useTranslations('articles.convert');
  const tf = useTranslations('articles.form');
  const suffix = tf('price_suffix', { currency: currencySymbol(currency), unit: tf('unit_short', { unit }) });
  const { errors } = form.formState;

  return <div className={FIELD_ROW}>
    <FormField label={tf('common_purchase_price', { unit })} help={t(proposed === null ? 'purchase_help' : 'purchase_help_proposed')}
      error={errors.purchase_price?.message}>
      {(c) => <Controller control={form.control} name="purchase_price" render={({ field }) => (
        <FieldSuffix suffix={suffix}>
          <input {...c} ref={field.ref} name={field.name} value={field.value ?? proposed ?? ''} onBlur={field.onBlur}
            onChange={(e) => field.onChange(e.target.value)} inputMode="decimal" autoComplete="off" className={PRICE} />
        </FieldSuffix>
      )} />}
    </FormField>
    <FormField label={tf('common_selling_price', { unit })} required help={t('selling_help')} error={errors.selling_price?.message}>
      {(c) => <FieldSuffix suffix={suffix}>
        <input {...c} {...form.register('selling_price')} inputMode="decimal" autoComplete="off" className={PRICE} />
      </FieldSuffix>}
    </FormField>
  </div>;
}
