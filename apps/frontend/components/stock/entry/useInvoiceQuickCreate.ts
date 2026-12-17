'use client';

import { useMemo } from 'react';
import { useForm, useWatch, type Control } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useTranslations } from 'next-intl';
import { z } from 'zod';
import { contentField, UNITS } from '@/components/products/form/productFormSchema';
import { ApiError } from '@/lib/api-client';
import { useFormatNumber } from '@/lib/hooks/useFormat';
import { useCreateProduct, type ProductFormData, type ProductUnit } from '@/lib/hooks/useProducts';
import { notify } from '@/lib/notify';
import { DEFAULT_VARIANT_NAME } from '@/lib/products';
import { AMOUNT, QUANTITY, toDecimal } from '../stockSchema';
import { cleanInvoiceLabel } from './cleanInvoiceLabel';
import { readLabelFormat } from './invoiceLabelFormat';
import type { PickedVariant } from './InvoiceLinePickerSheet';

type Translate = (key: string, values?: { max: number }) => string;

function quickCreateSchema(t: Translate) {
  return z.object({
    name: z.string().trim().min(1, t('name_required')).max(200, t('too_long', { max: 200 })),
    unit: z.enum(UNITS),
    content: contentField(t),
    selling_price: z.string().trim().min(1, t('price_required')).regex(AMOUNT, t('amount_invalid')),
    purchase_price: z.string().trim().refine((v) => v === '' || AMOUNT.test(v), t('amount_invalid')),
  });
}

export type InvoiceQuickCreateValues = z.infer<ReturnType<typeof quickCreateSchema>>;

/** Article au format unique (nom technique caché), créé avec son format en un seul appel ; prix du format. */
function payloadOf(values: InvoiceQuickCreateValues): ProductFormData {
  return {
    name: values.name, type: 'product',
    variant: {
      packaging_name: DEFAULT_VARIANT_NAME, unit: values.unit, base_quantity: toDecimal(values.content),
      selling_price: toDecimal(values.selling_price),
      purchase_price: values.purchase_price ? toDecimal(values.purchase_price) : null,
    },
  };
}

/** Champ refusé par l'API (`{detail, errors: {name | variant: {...}}}`), `null` sinon. */
function serverField(err: unknown): 'name' | 'content' | 'selling_price' | 'purchase_price' | null {
  if (!(err instanceof ApiError) || err.status !== 400) return null;
  const errors = (err.data as { errors?: Record<string, unknown> } | null)?.errors;
  if (!errors || typeof errors !== 'object') return null;
  if ('name' in errors) return 'name';
  const variant = errors.variant;
  if (!variant || typeof variant !== 'object') return null;
  if ('unit' in variant || 'base_quantity' in variant) return 'content';
  return 'purchase_price' in variant ? 'purchase_price' : 'selling_price';
}

export interface QuickCreateFormat {
  unit: ProductUnit;
  single: 'yes' | 'no';
  content: string;
}

/**
 * Unité et contenu saisis, pour les messages du prix et de la marge : `single` (« yes » / « no ») dit
 * si le format contient une seule unité (prix par pièce, par kg) ; `content` est affiché à la locale.
 */
export function useQuickCreateFormat(control: Control<InvoiceQuickCreateValues>): QuickCreateFormat {
  const formatNumber = useFormatNumber();
  const [unit, content] = useWatch({ control, name: ['unit', 'content'] });
  const value = QUANTITY.test(content.trim()) ? Number(toDecimal(content)) : 0;
  const single = value === 0 || value === 1 ? 'yes' : 'no';
  return { unit, single, content: formatNumber(value, { maximumFractionDigits: 3 }) };
}

/**
 * « Créer cet article » depuis une ligne de facture : nom lu (sans codes), unité et contenu du format
 * lus dans le libellé (« Seau de miel 5 kg » → kg, 5), prix d'achat de la ligne, prix de vente à
 * saisir. L'article créé est rendu pour être associé à la ligne.
 */
export function useInvoiceQuickCreate(readLabel: string, purchasePrice: string, onCreated: (picked: PickedVariant) => void) {
  const t = useTranslations('articles.form');
  const ti = useTranslations('stock.invoice');
  const schema = useMemo(() => quickCreateSchema(t), [t]);
  const form = useForm<InvoiceQuickCreateValues>({
    resolver: zodResolver(schema),
    defaultValues: { name: cleanInvoiceLabel(readLabel), ...readLabelFormat(readLabel), selling_price: '', purchase_price: purchasePrice },
  });
  const create = useCreateProduct();

  const submit = form.handleSubmit(async (values) => {
    try {
      const product = await create.mutateAsync(payloadOf(values));
      const [variant] = product.variants;
      if (!variant) throw new Error('format manquant');
      notify.success(ti('create_success', { name: product.name }));
      onCreated({ variant: variant.id, name: product.name, packaging: variant.packaging_name, pool: false, unit: variant.unit });
    } catch (err) {
      const field = serverField(err);
      if (field === null) { notify.error(ti('create_failed')); return; }
      form.setError(field, { type: 'server', message: t(field === 'name' ? 'name_taken' : 'field_invalid') });
      form.setFocus(field);
    }
  });

  return { form, submit, pending: create.isPending };
}
