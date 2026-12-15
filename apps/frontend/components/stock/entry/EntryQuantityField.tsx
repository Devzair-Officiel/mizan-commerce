'use client';

import { Controller, useFormState, useWatch } from 'react-hook-form';
import { useTranslations } from 'next-intl';
import { cn } from '@/lib/utils';
import { QuantityStepper } from '../QuantityStepper';
import type { StockEntryForm } from './useStockEntryForm';

interface EntryQuantityFieldProps {
  form: StockEntryForm;
  index: number;
  label: string;
  /** Focus à l'ouverture : stock commun prérempli (`?variant=`), sa quantité est à saisir. */
  autoFocus?: boolean;
  className?: string;
}

/**
 * Quantité d'une ligne (boutons Moins et Plus), son erreur juste dessous. Un stock commun se
 * saisit dans son unité (« kg » dans le champ) ; vide, son erreur dit laquelle.
 */
export function EntryQuantityField({ form, index, label, autoFocus, className }: EntryQuantityFieldProps) {
  const t = useTranslations('stock.entry');
  const tf = useTranslations('articles.form');
  const { errors } = useFormState({ control: form.control, name: `lines.${index}.quantity` });
  const [pool, unit, quantity] = useWatch({ control: form.control, name: [`lines.${index}.pool`, `lines.${index}.unit`, `lines.${index}.quantity`] });
  const message = errors.lines?.[index]?.quantity?.message;
  const error = message && pool && quantity.trim() === '' ? t('pool_quantity_required', { unit }) : message;

  return (
    <div className={cn('flex flex-col gap-1', className)}>
      <Controller control={form.control} name={`lines.${index}.quantity`} render={({ field }) => (
        <QuantityStepper ref={field.ref} value={field.value} onChange={field.onChange} onBlur={field.onBlur} size="sm"
          unit={pool ? tf('unit_short', { unit }) : undefined} autoFocus={autoFocus}
          aria-label={t('line_quantity', { label, unit: pool ? unit : 'piece' })} aria-invalid={error ? true : undefined} />
      )} />
      {error && <p className="text-xs text-red-700 dark:text-red-400">{error}</p>}
    </div>
  );
}
