'use client';

import type { UseFormRegister } from 'react-hook-form';
import { useFormatNumber } from '@/lib/hooks/useFormat';
import type { ProductVariant } from '@/lib/hooks/useProducts';
import type { ProductFormValues } from '../productFormSchema';
import { FormatInput } from './FormatInput';

interface FormatContentProps {
  register: UseFormRegister<ProductFormValues>;
  index: number;
  /** Format enregistré : son contenu est définitif, affiché en lecture seule. */
  variant: ProductVariant | undefined;
  /** Unité de l'article (« kg », « pièce »). */
  unit: string;
  a11y: Parameters<typeof FormatInput>[0]['a11y'];
}

/** Contenu d'un format en stock commun (« 4 kg ») : saisi pour un nouveau format, en lecture seule ensuite. */
export function FormatContent({ register, index, variant, unit, a11y }: FormatContentProps) {
  const formatNumber = useFormatNumber();
  if (!variant) return <FormatInput register={register} index={index} field="content" a11y={a11y} suffix={unit} />;
  return (
    <output id={a11y.id} aria-label={a11y['aria-label']} className="flex h-10 items-center text-sm font-semibold tabular-nums text-foreground">
      {formatNumber(Number(variant.base_quantity), { maximumFractionDigits: 3 })} {unit}
    </output>
  );
}
