'use client';

import { useMemo } from 'react';
import { useForm, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useTranslations } from 'next-intl';
import type { ProductDetail } from '@/lib/hooks/useProducts';
import { sortedFormats } from '../detail/productFormats';
import {
  conversionInput, conversionSchema, defaultValues, familyUnits, isConvertible, type ConversionValues, type PoolUnit,
} from './conversionForm';

/**
 * Saisie de l'étape 1 : unité du stock commun, formats cochés et leurs contenus, prix. `input` : ce
 * que l'aperçu reçoit, `null` tant qu'elle est incomplète.
 */
export function useConversionForm(product: ProductDetail) {
  const t = useTranslations('articles.convert');
  const formats = useMemo(() => sortedFormats(product), [product]);
  const schema = useMemo(() => conversionSchema(t, product), [t, product]);
  const form = useForm<ConversionValues>({ resolver: zodResolver(schema), defaultValues: defaultValues(product, formats) });
  const [unit, rows] = useWatch({ control: form.control, name: ['unit', 'formats'] });
  const input = conversionInput({ unit, formats: rows }, formats);

  /** Autre unité (geste) : contenus ramenés dans sa famille, formats devenus incompatibles décochés. */
  const changeUnit = (next: PoolUnit) => {
    form.setValue('unit', next, { shouldDirty: true });
    form.getValues('formats').forEach((row, index) => {
      if (!familyUnits(next).includes(row.content_unit)) form.setValue(`formats.${index}.content_unit`, next);
      const variant = formats[index];
      if (row.checked && variant && !isConvertible(variant, next)) form.setValue(`formats.${index}.checked`, false);
    });
  };

  return { form, formats, unit, input, changeUnit };
}

export type ConversionForm = ReturnType<typeof useConversionForm>;
