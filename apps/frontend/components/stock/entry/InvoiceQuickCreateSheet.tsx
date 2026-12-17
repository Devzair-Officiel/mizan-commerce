'use client';

import { useId } from 'react';
import { useTranslations } from 'next-intl';
import { FieldSuffix } from '@/components/form/FieldSuffix';
import { FormField } from '@/components/form/FormField';
import { FIELD_CONTROL, FIELD_ROW } from '@/components/form/fieldStyles';
import { BottomSheet } from '@/components/ui/BottomSheet';
import { Button } from '@/components/ui/button';
import type { PickedVariant } from './InvoiceLinePickerSheet';
import { QuickCreateFormatFields } from './QuickCreateFormatFields';
import { QuickCreateMargin } from './QuickCreateMargin';
import { currencySymbol } from './stockEntryLineTypes';
import { useInvoiceQuickCreate, useQuickCreateFormat } from './useInvoiceQuickCreate';

interface InvoiceQuickCreateSheetProps {
  readLabel: string;
  /** Prix d'achat de la ligne lue (« 4.50 »), vide s'il n'a pas été lu. */
  purchasePrice: string;
  currencyCode: string;
  onCreated: (picked: PickedVariant) => void;
  onClose: () => void;
}

/**
 * « Créer cet article » : création rapide préremplie depuis la ligne lue (fenêtre du bas sur mobile).
 * L'article et son format sont créés ensemble ; la ligne lui est ensuite associée. Les prix sont ceux
 * du format (« € / 5 kg ») : unité et contenu choisis.
 */
export function InvoiceQuickCreateSheet({ readLabel, purchasePrice, currencyCode, onCreated, onClose }: InvoiceQuickCreateSheetProps) {
  const t = useTranslations('articles.form');
  const ti = useTranslations('stock.invoice');
  const tc = useTranslations('stock.common');
  const formId = useId();
  const { form, submit, pending } = useInvoiceQuickCreate(readLabel, purchasePrice, onCreated);
  const { errors } = form.formState;
  const format = useQuickCreateFormat(form.control);
  const currency = currencySymbol(currencyCode);
  const suffix = t('price_suffix', { currency, unit: ti('create_format_unit', { ...format }) });
  const priceClass = `${FIELD_CONTROL} pe-24 tabular-nums`;

  return (
    <BottomSheet open onClose={onClose} title={ti('create_title')} description={ti('picker_read', { label: readLabel })} footer={
      <div className="flex flex-wrap items-center justify-end gap-2">
        <Button type="button" variant="ghost" onClick={onClose} className="h-11 rounded-full px-4">{tc('cancel')}</Button>
        <Button type="submit" form={formId} disabled={pending} className="h-11 flex-1 rounded-full px-5 font-semibold lg:flex-none">
          {ti('create_submit')}
        </Button>
      </div>
    }>
      <form id={formId} noValidate onSubmit={submit} className="flex flex-col gap-4 pb-2">
        <FormField label={t('name')} required error={errors.name?.message}>
          {(c) => <input {...c} {...form.register('name')} autoComplete="off" dir="auto" className={FIELD_CONTROL} />}
        </FormField>
        <QuickCreateFormatFields form={form} unit={format.unit} currency={currency} />
        <div className={FIELD_ROW}>
          <FormField label={t('selling_price')} required error={errors.selling_price?.message}>
            {(c) => <FieldSuffix suffix={suffix}><input {...c} {...form.register('selling_price')} inputMode="decimal" autoComplete="off" autoFocus className={priceClass} /></FieldSuffix>}
          </FormField>
          <FormField label={t('purchase_price')} help={ti('create_purchase_help')} error={errors.purchase_price?.message}>
            {(c) => <FieldSuffix suffix={suffix}><input {...c} {...form.register('purchase_price')} inputMode="decimal" autoComplete="off" className={priceClass} /></FieldSuffix>}
          </FormField>
        </div>
        <QuickCreateMargin control={form.control} currencyCode={currencyCode} format={format} />
        <p className="text-xs text-muted-foreground">{ti('create_note')}</p>
      </form>
    </BottomSheet>
  );
}
