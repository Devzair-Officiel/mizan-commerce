'use client';

import { Controller, type UseFormReturn } from 'react-hook-form';
import { useTranslations } from 'next-intl';
import { FormField } from '@/components/form/FormField';
import { FormSelect } from '@/components/form/FormSelect';
import { FIELD_CONTROL } from '@/components/form/fieldStyles';
import { familyUnits, type ConversionValues, type PoolUnit } from './conversionForm';

interface ConversionContentFieldsProps {
  form: UseFormReturn<ConversionValues>;
  index: number;
  packagingName: string;
  unit: PoolUnit;
  error: string | undefined;
}

/**
 * Contenu d'un format vendu à la pièce et son unité, parmi celles de la famille du stock commun
 * (kg ou g, L ou mL). Pour un stock en pièces, l'unité n'a qu'un choix : pas de sélecteur, le
 * contenu est un nombre de pièces (« Nombre de pièces dans « Boîte de 6 » »).
 */
export function ConversionContentFields({ form, index, packagingName, unit, error }: ConversionContentFieldsProps) {
  const t = useTranslations('articles.convert');
  const tf = useTranslations('articles.form');
  const units = familyUnits(unit);

  return <div className={units.length > 1 ? 'grid grid-cols-[minmax(0,1fr)_7rem] items-start gap-3' : 'grid'}>
    <FormField label={t('content', { format: packagingName, unit })} required error={error}>
      {(c) => <input {...c} {...form.register(`formats.${index}.content`)} inputMode="decimal" autoComplete="off" className={`${FIELD_CONTROL} tabular-nums`} />}
    </FormField>
    {units.length > 1 && <FormField label={t('content_unit')}>
      {(c) => <Controller control={form.control} name={`formats.${index}.content_unit`} render={({ field }) => (
        <FormSelect control={c} value={field.value} onChange={field.onChange} triggerRef={field.ref}
          options={units.map((u) => ({ value: u, label: tf('unit_short', { unit: u }) }))} />
      )} />}
    </FormField>}
  </div>;
}
