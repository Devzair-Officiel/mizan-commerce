'use client';

import { Controller, type UseFormReturn } from 'react-hook-form';
import { useTranslations } from 'next-intl';
import { FieldSuffix } from '@/components/form/FieldSuffix';
import { FormField } from '@/components/form/FormField';
import { FormSelect } from '@/components/form/FormSelect';
import { FIELD_CONTROL, FIELD_ROW } from '@/components/form/fieldStyles';
import { useUnitOptions } from '@/components/products/form/useUnitOptions';
import type { ProductUnit } from '@/lib/hooks/useProducts';
import type { InvoiceQuickCreateValues } from './useInvoiceQuickCreate';

interface QuickCreateFormatFieldsProps {
  form: UseFormReturn<InvoiceQuickCreateValues>;
  unit: ProductUnit;
  /** Symbole de la devise de la boutique, pour l'exemple de l'aide. */
  currency: string;
}

/** Unité de vente et contenu du format unique, préremplis depuis le libellé lu ; prix et quantité sont ceux du format. */
export function QuickCreateFormatFields({ form, unit, currency }: QuickCreateFormatFieldsProps) {
  const t = useTranslations('articles.form');
  const ti = useTranslations('stock.invoice');
  const options = useUnitOptions();
  const { errors } = form.formState;
  return (
    <div className="flex flex-col gap-2">
      <div className={FIELD_ROW}>
        <FormField label={t('unit')} required>
          {(c) => <Controller control={form.control} name="unit" render={({ field }) => (
            <FormSelect control={c} value={field.value} onChange={field.onChange} options={options} triggerRef={field.ref} />
          )} />}
        </FormField>
        <FormField label={ti('create_content')} required error={errors.content?.message}>
          {(c) => (
            <FieldSuffix suffix={t('unit_short', { unit })}>
              <input {...c} {...form.register('content')} inputMode="decimal" autoComplete="off" className={`${FIELD_CONTROL} pe-16 tabular-nums`} />
            </FieldSuffix>
          )}
        </FormField>
      </div>
      <p className="text-xs text-muted-foreground">{ti('create_format_help', { currency })}</p>
    </div>
  );
}
